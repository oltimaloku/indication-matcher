"""What each agent tool does, as plain async functions on a run.

The Agent SDK tools in `tools.py` are thin wrappers over these, and the scripted driver (`scripted.py`) calls
the same functions in a fixed order. Nothing here lets a caller change a score, a status, a hard rule or an
approval: scores and statuses come only from `app.rules.route`, and the only inputs a caller can change are the
rep's own answers, applied as `AnswerEffect`s or as a corrected indication field the rep stated.

Each function returns a dict that becomes the tool's result. A refusal is `{"ok": False, "why": ...}`.
"""

from __future__ import annotations

import re
import time
from datetime import date
from typing import Any

from pydantic import ValidationError

from app import db
from app.models import AnswerEffect, ClefAnswer, RepQuestion, SellIndication
from app.rules import hard_rules
from app.rules.config import DEFAULT_CONFIG
from app.rules.data import load_buyers
from app.rules.doubts import settle_open_doubts
from app.rules.questions import OPTIONS, STATUS_WORDS, apply_answer, best_quote, open_doubts, propose_questions
from app.rules.routing import evaluate_buyer, route
from app.rules.score import LABELS, answer_confidence
from app.runs.providers import Provider, ReadFailed
from app.runs.state import Draft, Run

REQUIRED = ("issuer", "pps", "quantity", "share_type", "transaction_type")
LOW_READ_CONFIDENCE = 0.8
MAX_QUESTIONS = DEFAULT_CONFIG.max_rep_questions
MAX_REASKS = 1
MAX_DRAFT_ATTEMPTS = 2

# Questions the agent may add about a buyer: the rules' four, plus readiness and ticket size.
AGENT_OPTIONS: dict[str, dict[str, bool | str | int]] = {
    **OPTIONS,
    "readiness": {"Ready to buy now": 3, "Still paused": 0},
    "ticket_fit": {"Ticket size fits": True, "Ticket size does not fit": False},
}
QUESTION_WORDS = {**LABELS}

# Indication fields the rep may state when the message is unclear, with their types.
INDICATION_FIELDS = {
    "pps": float, "quantity": int, "share_type": str, "transaction_type": str,
    "partial_fill_allowed": bool, "min_partial_usd": float, "needs_cashless_exercise": bool,
    "expiry_date": date,
}


TERMS_ID = "Q-TERMS"
# What the agent may settle from a buyer's notes: the rules' questions and readiness. Ticket size is a rule now.
READABLE = {q: o for q, o in AGENT_OPTIONS.items() if q != "ticket_fit"}
MIN_READING_QUOTE = 8


def refuse(why: str, **extra: Any) -> dict:
    return {"ok": False, "why": why, **extra}


def _waiting(run: Run) -> dict | None:
    if run.open_questions():
        ids = ", ".join(q.id for q in run.open_questions())
        return refuse(f"Waiting for the rep to answer {ids}. End your turn now; you are woken when they answer.")
    return None


# ---------------------------------------------------------------------------
# read
# ---------------------------------------------------------------------------


async def read_sell_indication(run: Run, provider: Provider) -> dict:
    if run.opening and run.client is None:
        return refuse("There is no seller message yet. Find the client with search_crm first; their last email "
                      "is the seller's message.")
    if run.reading is None:
        run.set_status("reading")
        if run.structured is not None:
            ind = run.structured
            run.reading = {
                name: {"value": v.isoformat() if hasattr(v, "isoformat") else v, "confidence": 1.0, "span": None}
                for name, v in ind.model_dump().items() if name not in ("total_value_usd",)
            }
            run.indication = ind
            run.event("read", "The rep entered the sell indication in the form; nothing to read")
        else:
            run.event("read", "Reading the seller's message")
            try:
                reading = await provider.read(run.message or "", run.scenario,
                                              reference_date=run.scenario.as_of if run.scenario else None)
            except ReadFailed as error:
                return refuse(str(error), fatal=True)
            run.usage_one.add(reading.usage)
            run.reading = reading.fields
            _build_indication(run, reading.extracted)
            low = sorted((n for n, f in run.reading.items() if f["value"] is not None
                          and f["confidence"] < LOW_READ_CONFIDENCE), key=lambda n: run.reading[n]["confidence"])
            least = min(run.reading, key=lambda n: run.reading[n]["confidence"])
            run.event("read", f"Read {len(run.reading)} fields ({reading.source}). Least sure of "
                      f"{least.replace('_', ' ')} ({run.reading[least]['confidence']:.2f})"
                      + (f"; below {LOW_READ_CONFIDENCE}: {', '.join(low)}" if low else ""))
            if run.missing_fields:
                run.event("read", "Missing from the message: " + ", ".join(run.missing_fields))
        db.append(run.run_id, "indication_read", {"fields": run.reading, "missing": run.missing_fields,
                                                  "extras": run.extras}, actor="system_one")
    return _reading_result(run)


def _build_indication(run: Run, extracted: Any) -> None:
    values = {n: f["value"] for n, f in run.reading.items()}
    run.missing_fields = [n for n in REQUIRED if values.get(n) is None]
    if run.missing_fields:
        run.indication = None
        return
    try:
        run.indication = extracted.to_indication(**run.extras)
    except ValidationError as error:
        bad = sorted({str(e["loc"][0]) for e in error.errors() if e.get("loc")})
        run.missing_fields = bad or ["unreadable"]
        run.indication = None


def _reading_result(run: Run) -> dict:
    out = {
        "ok": True,
        "fields": run.reading,
        "not_from_the_message": {k: v for k, v in run.extras.items()},
        "missing": run.missing_fields,
        "low_confidence": [n for n, f in (run.reading or {}).items()
                           if f["value"] is not None and f["confidence"] < LOW_READ_CONFIDENCE],
    }
    if run.indication is not None:
        out["total_value_usd"] = run.indication.total_value_usd
    else:
        out["next"] = ("The sell indication is incomplete, so no buyer can be evaluated. Ask the rep for the "
                       "missing field with ask_rep (kind 'indication').")
    return out


# ---------------------------------------------------------------------------
# evaluate: judge, then the rules in code
# ---------------------------------------------------------------------------


def _indication_key(ind: SellIndication) -> str:
    return ind.model_dump_json()


async def evaluate_buyers(run: Run, provider: Provider, judge_model: str | None = None) -> dict:
    waiting = _waiting(run)
    if waiting:
        return waiting
    if run.reading is None:
        return refuse("Read the sell indication first with read_sell_indication.")
    if run.indication is None:
        return refuse("The sell indication is missing " + ", ".join(run.missing_fields)
                      + ". Ask the rep with ask_rep (kind 'indication').")
    ind = run.indication
    if not run.buyers_all:
        from app import crm_overlay  # noqa: PLC0415

        run.buyers_all = list(crm_overlay.merged_buyers())

    key = _indication_key(ind)
    if run.judged_for != key:
        run.set_status("judging")
        passing = [b for b in run.buyers_all if not hard_rules.hard_rule_reasons(ind, b, DEFAULT_CONFIG)]
        run.event("rule", f"Hard rules removed {len(run.buyers_all) - len(passing)} of {len(run.buyers_all)} "
                  "buyers before any model call")
        run.event("judge", f"Judging {len(passing)} buyers on 6 questions each")
        judging = await provider.judge(ind, passing, run.scenario, model=judge_model)
        run.usage_one.add(judging.usage)
        run.model_answers = judging.answers
        run.judge_failures = judging.failures
        for b in sorted(passing, key=lambda b: b.account_id):
            a = judging.answers.get(b.account_id)
            if not a:
                run.event("judge", f"{b.account_name}: no answers ({judging.failures.get(b.account_id, 'none')})",
                          b.account_id)
                continue
            run.event("judge", f"{b.account_name}: issuer interest {a['issuer_interest'].p('yes'):.2f}, "
                      f"structure {a['structure_fit'].value}, price {a['price_fit'].value}", b.account_id)
        db.append(run.run_id, "model_answers",
                  {"source": judging.source, "answers": {aid: {q: x.model_dump() for q, x in qs.items()}
                                                         for aid, qs in judging.answers.items()},
                   "failures": judging.failures}, actor="system_one")
        from app.runs import reader  # noqa: PLC0415

        run.model_answers = await reader.second_stage(
            run, {b.account_id: (ind, b) for b in passing if b.account_id in judging.answers}, run.model_answers,
            as_of=run.scenario.as_of if run.scenario else date.today(), where="evaluate")
        run.judged_for = key

    rerun(run, why="evaluate")
    return evaluation_result(run)


def answers_with_overrides(run: Run) -> dict:
    answers = {k: dict(v) for k, v in run.model_answers.items()}
    for account_id, effect, _qid in run.overrides:
        if account_id in answers:
            answers = apply_answer(answers, account_id, effect)
    return answers


def rerun(run: Run, why: str) -> None:
    """Route every buyer through the rules with the current answers. Code only."""
    if run.direction == "buyer":
        from app.agent import buyer_direction  # noqa: PLC0415

        buyer_direction.rerun(run, why)
        return
    run.set_status("ruling")
    before = {e.account_id: e.status for e in run.evaluations}
    answers = answers_with_overrides(run)
    passed, amounts = run.passed(), run.stated_amounts()
    routed = route(run.indication, run.buyers_all, answers, DEFAULT_CONFIG, passed, amounts)
    asked = {q.id for q in run.questions}
    # Questions come from the rules' own routing, never from the settled statuses below.
    run.open_doubts = open_doubts(run.indication, run.buyers_all, routed, DEFAULT_CONFIG)
    run.proposed = [q for q in propose_questions(run.indication, run.buyers_all, routed, DEFAULT_CONFIG)
                    if q.id not in asked]
    if run.doubts_settled:
        routed = settle_open_doubts(run.indication, run.buyers_all, routed, DEFAULT_CONFIG, passed, amounts)
        run.proposed = []
    run.evaluations = routed
    _mark_stale(run)
    counts = {s: sum(1 for e in run.evaluations if e.status == s) for s in STATUS_WORDS}
    run.event("rule", f"Scored and routed: {counts['suggested']} suggested, {counts['needs_look']} need a human "
              f"look, {counts['not_a_fit']} not a fit, {counts['excluded']} excluded")
    for e in run.evaluations:
        if e.account_id in before and before[e.account_id] != e.status:
            run.event("rule", f"{e.account_name} moved from {STATUS_WORDS[before[e.account_id]]} to "
                      f"{STATUS_WORDS[e.status]}", e.account_id)
    alloc = [e for e in run.evaluations if e.allocation_usd]
    if run.indication.partial_fill_allowed and alloc:
        total = sum(e.allocation_usd for e in alloc)
        run.event("rule", f"Split US${total:,.0f} of US${run.indication.total_value_usd:,.0f} across {len(alloc)} buyers")
    db.append(run.run_id, "rule_outcome", {
        "why": why,
        "overrides": [{"account_id": a, "question": e.question, "value": e.value, "question_id": q}
                      for a, e, q in run.overrides],
        "buyers": [{"account_id": e.account_id, "status": e.status, "score": e.score, "score_parts": e.score_parts,
                    "reasons": e.reasons, "flags": e.flags, "allocation_usd": e.allocation_usd,
                    "allocation_shares": e.allocation_shares} for e in run.evaluations],
    })


def _mark_stale(run: Run) -> None:
    """After the report, a draft whose buyer changed status or piece no longer fits and must be redrafted."""
    if not run.summary:
        return
    passed = run.passed()
    for aid, d in run.drafts.items():
        e = run.evaluation(aid)
        if e is None or d.stale or aid in passed:
            continue
        if e.status != d.for_status and e.status in ("suggested", "needs_look"):
            d.stale = f"the buyer is now {STATUS_WORDS[e.status]}, not {STATUS_WORDS[d.for_status]}"
        elif (e.allocation_usd or 0) != (d.for_allocation_usd or 0) and e.status == "suggested":
            d.stale = (f"the piece changed from US${d.for_allocation_usd or 0:,.0f} to US${e.allocation_usd or 0:,.0f}")
        if d.stale:
            run.event("draft", f"The draft for {e.account_name} is out of date: {d.stale}", aid)


def evaluation_result(run: Run) -> dict:
    ind = run.indication
    shown, excluded, quiet = [], [], []
    for e in run.evaluations:
        if e.status == "excluded":
            excluded.append({"account_id": e.account_id, "account_name": e.account_name, "reasons": e.reasons})
            continue
        if e.status == "not_a_fit" and "no_answers" in e.flags:
            quiet.append(e.account_id)
            continue
        item = {"account_id": e.account_id, "account_name": e.account_name, "status": e.status,
                "score": round(e.score, 1) if e.score is not None else None,
                "min_confidence": e.min_confidence, "reasons": e.reasons, "flags": e.flags}
        if e.status in ("suggested", "needs_look"):
            b = run.buyer(e.account_id)
            item.update({"rank": e.rank, "allocation_usd": e.allocation_usd, "allocation_shares": e.allocation_shares,
                         "contact": b.contact.model_dump(), "ticket_range_usd": [b.ticket_min_usd, b.ticket_max_usd],
                         "crm_notes": b.crm_notes,
                         "answers": {q: {"value": a.value, "confidence": round(a.confidence, 2),
                                         "top_probability": round(max(a.probabilities.values()), 2)}
                                     for q, a in e.answers.items()}})
        shown.append(item)
    return {
        "ok": True,
        "indication": {**ind.model_dump(mode="json")},
        "buyers": shown,
        "excluded": excluded,
        "no_model_answers": quiet,
        "proposed_questions": [_question_public(q) for q in run.proposed],
        "open_doubts": [_doubt_public(run, q) for q in run.open_doubts
                        if (e := run.evaluation(q.account_id)) is not None and e.status == "suggested"],
        "doubts_settled": run.doubts_settled,
        "readings_from_notes": list(run.agent_readings),
        "about_doubts": ("Every suggested buyer listed in open_doubts goes to needs a human look when drafting starts, "
                         "unless the doubt is settled first: read_from_notes when that buyer's note states the fact "
                         "outright, otherwise ask the rep (interactive only)."),
        "asked": [_question_public(q) for q in run.questions],
        "drafts_needed": [e.account_id for e in run.needs_drafts()],
        "drafts_missing": run.missing_drafts(),
    }


def _doubt_key(q: RepQuestion) -> str | None:
    return next(iter(q.effects.values())).question if q.effects else None


def _doubt_public(run: Run, q: RepQuestion) -> dict:
    question = _doubt_key(q)
    answers = answers_with_overrides(run).get(q.account_id, {})
    a = answers.get(question)
    return {"account_id": q.account_id, "account_name": run.buyer(q.account_id).account_name, "question": question,
            "options": q.options, "text": q.text, "changes": q.changes, "note": q.quote,
            "model_answer": a.value if a else None,
            "top_probability": round(answer_confidence(a, DEFAULT_CONFIG), 2) if a else None}


def settle_doubts(run: Run) -> list[str]:
    """The questions are over: every suggested buyer with an open doubt goes to needs a human look. Idempotent.
    Returns the names of the buyers that moved."""
    if run.direction == "buyer":
        from app.agent import buyer_direction  # noqa: PLC0415

        return buyer_direction.settle(run)
    if run.doubts_settled or run.indication is None or not run.evaluations:
        return []
    before = {e.account_id: e.status for e in run.evaluations}
    run.doubts_settled = True
    rerun(run, why="questions over: open doubts settled")
    moved = [e for e in run.evaluations if before.get(e.account_id) == "suggested" and e.status == "needs_look"]
    for a in run.assumptions:  # a buyer assumption shows the buyer's final status, not the one at the time
        e = run.evaluation(a.get("account_id")) if a.get("account_id") else None
        if e is not None:
            a.update(status=e.status, score=e.score)
    db.append(run.run_id, "doubts_settled", {
        "moved_to_needs_look": [{"account_id": e.account_id, "reason": e.reasons[0]} for e in moved],
        "mode": run.mode}, actor="system")
    run.event("rule", "Questions are over. " + (
        f"{len(moved)} suggested buyer(s) still had an open doubt and now need a human look: "
        + ", ".join(e.account_name for e in moved) if moved else "No suggested buyer has an open doubt."))
    return [e.account_name for e in moved]


def read_from_notes(run: Run, account_id: str, question: str, option: str, quote: str) -> dict:
    """The agent settles a doubt itself because the buyer's note states the fact outright. The quote must be in
    the notes word for word. Logged as the agent's reading, never as the rep's answer."""
    waiting = _waiting(run)
    if waiting:
        return waiting
    if run.doubts_settled and account_id not in run.rejudged:
        return refuse("Drafting has started and the doubts are settled; no more readings.")
    e = run.evaluation(account_id)
    buyer = run.buyer(account_id)
    if e is None or buyer is None:
        return refuse(f"{account_id} is not a buyer in this run")
    if e.status == "excluded" or "ticket_below_piece" in e.flags:
        return refuse(f"{account_id} is ruled out from its record; no reading changes that")
    if question not in READABLE:
        return refuse(f"question must be one of {', '.join(READABLE)}")
    if option not in READABLE[question]:
        return refuse(f"option must be one of: {', '.join(READABLE[question])}")
    if any(a == account_id and eff.question == question and not qid.startswith("R-") for a, eff, qid in run.overrides):
        return refuse("The rep already answered this; the rep's answer stands.")
    model = run.model_answers.get(account_id, {}).get(question)
    if model is not None and answer_confidence(model, DEFAULT_CONFIG) >= DEFAULT_CONFIG.low_confidence:
        return refuse(f"The model is already sure of {question} ({answer_confidence(model, DEFAULT_CONFIG):.2f}); "
                      "there is no doubt to settle.")
    q = _norm(quote or "").strip().strip('"').strip()
    if len(q) < MIN_READING_QUOTE:
        return refuse(f"Quote at least {MIN_READING_QUOTE} characters of the note that states the fact.")
    if q not in _norm(buyer.crm_notes):
        return refuse("That quote is not in this buyer's notes word for word. Copy it exactly, or ask the rep.")
    effect = AnswerEffect(question=question, value=READABLE[question][option])
    rid = f"R-{account_id}-{question}"
    run.overrides = [o for o in run.overrides if not (o[0] == account_id and o[1].question == question)]
    run.overrides.append((account_id, effect, rid))
    reading = {"id": rid, "account_id": account_id, "account_name": buyer.account_name, "question": question,
               "option": option, "quote": q, "by": "agent", "at": db.now(), "t": round(_t(run), 3)}
    run.agent_readings = [r for r in run.agent_readings if r["id"] != rid] + [reading]
    db.append(run.run_id, "agent_reading", {**reading, "effect": effect.model_dump(),
                                            "model_answer": model.model_dump() if model else None,
                                            "note": "the agent's reading of the buyer's note, not the rep's answer"},
              actor="system_two", account_id=account_id)
    run.event("rule", f"Read from {buyer.account_name}'s notes: {LABELS.get(question, question)} → {option} "
              f"(“{q}”)", account_id)
    rerun(run, why=f"agent reading {rid}")
    now = run.evaluation(account_id)
    return {"ok": True, "applied": option, "status": now.status, "score": now.score,
            "next": "Recorded as your reading of the note. Settle the next open doubt, or carry on."}


def _t(run: Run) -> float:
    return time.monotonic() - run.started


def _question_public(q: RepQuestion) -> dict:
    d = q.model_dump(mode="json")
    d.pop("effects", None)
    return d


# ---------------------------------------------------------------------------
# ask the rep
# ---------------------------------------------------------------------------


def option_outcomes(run: Run, q: RepQuestion) -> list[dict] | None:
    """What each option would do to the buyer (status, score, first reason), by running the rules on each."""
    buyer = run.buyer(q.account_id) if q.account_id else None
    answers = answers_with_overrides(run).get(q.account_id) if buyer else None
    if not answers or not q.effects or run.indication is None:
        return None
    out = []
    for label, effect in q.effects.items():
        trial = dict(answers)
        trial[effect.question] = ClefAnswer.certain(effect.question, effect.value)
        o = evaluate_buyer(run.indication, buyer, trial, DEFAULT_CONFIG)
        out.append({"label": label, "status": o.status, "score": o.score,
                    "reason": o.reasons[0] if o.reasons else None})
    return out


def _outcome_text(run: Run, account_id: str, question: str, options: dict) -> tuple[str, bool]:
    """What each answer would do to the buyer, by running the rules on each. True if the statuses differ."""
    buyer = run.buyer(account_id)
    current = run.evaluation(account_id)
    answers = answers_with_overrides(run).get(account_id)
    if not answers or buyer is None or current is None:
        return "", False
    outcomes = {}
    for label, value in options.items():
        trial = dict(answers)
        trial[question] = ClefAnswer.certain(question, value)
        outcomes[label] = evaluate_buyer(run.indication, buyer, trial, DEFAULT_CONFIG)
    differ = len({o.status for o in outcomes.values()}) > 1
    conf = answers[question].confidence
    from app.rules.score import confidence_words  # noqa: PLC0415

    text = (f"Now {STATUS_WORDS[current.status]}, {QUESTION_WORDS[question]} {confidence_words(answers[question], conf)}. "
            + "; ".join(f"{label}: {STATUS_WORDS[o.status]}" + (f" (score {o.score:.0f})" if o.score is not None else "")
                        for label, o in outcomes.items()))
    return text, differ


async def ask_rep(run: Run, questions: list[dict]) -> dict:
    """Record up to three questions for the rep. The run goes to `asking` and the agent's turn ends."""
    if run.mode == "auto":
        return refuse("Full auto never stops to ask. Record what you would have asked with record_assumption, "
                      "take the safe default, and carry on.")
    if run.doubts_settled:
        return refuse("Drafting has started, so the questions are over. Open doubts went to needs a human look.")
    waiting = _waiting(run)
    if waiting:
        return waiting
    if not questions:
        return refuse("Give at least one question.")
    # The chat's terms confirmation is not one of the rules' questions, so it does not use up the cap.
    asked_new = [q for q in run.questions if not run.question_meta.get(q.id, {}).get("follow_up_of")
                 and run.question_meta.get(q.id, {}).get("kind") != "terms"]
    room = MAX_QUESTIONS - len(asked_new)
    made: list[RepQuestion] = []
    errors: list[str] = []
    for item in questions:
        follow_up = item.get("follow_up_of")
        if not follow_up and item.get("kind") != "terms" and len([m for m in made if m.id != TERMS_ID]) >= room:
            errors.append(f"At most {MAX_QUESTIONS} questions per run; dropped: {item.get('text') or item.get('use')}")
            continue
        try:
            q, meta = _make_question(run, item)
        except ValueError as error:
            errors.append(str(error))
            continue
        if q.effects and q.account_id:
            meta["outcomes"] = option_outcomes(run, q)
        run.questions.append(q)
        run.question_meta[q.id] = meta
        made.append(q)
        db.append(run.run_id, "question", {**q.model_dump(mode="json"), **meta},
                  actor="system_two" if meta["asked_by"] == "agent" else "system", account_id=q.account_id)
        who = run.buyer(q.account_id) if q.account_id else None
        name = who.account_name if who else (f"the {q.account_id} sell indication" if q.account_id
                                              else "the sell indication")
        run.event("ask", f"Question for the rep about {name}: {q.text}", q.account_id)
    if not made:
        return refuse("No question was recorded. " + " ".join(errors))
    # The engine sets `asking` once this segment has closed, so the rep can never answer mid-segment.
    return {"ok": True, "recorded": [q.id for q in made], "problems": errors,
            "next": "Questions recorded. End your turn now with one short sentence; you are woken with the answers."}


def _make_question(run: Run, item: dict) -> tuple[RepQuestion, dict]:
    text = (item.get("text") or "").strip()
    follow_up = item.get("follow_up_of")
    if follow_up:
        original = next((q for q in run.questions if q.id == follow_up), None)
        if original is None or original.answer is None:
            raise ValueError(f"{follow_up} is not an answered question")
        meta0 = run.question_meta[follow_up]
        if meta0.get("mapped_to"):
            raise ValueError(f"{follow_up} was already mapped to a change")
        if meta0.get("reasks", 0) >= MAX_REASKS:
            raise ValueError(f"{follow_up} has been asked again once already; take no change")
        if not text:
            raise ValueError("A follow-up needs its text")
        meta0["reasks"] = meta0.get("reasks", 0) + 1
        q = original.model_copy(update={"id": f"{follow_up}-again", "text": text, "answer": None})
        return q, {**{k: v for k, v in meta0.items() if k not in ("free_text", "mapped_to", "reasks")},
                   "asked_by": "agent", "follow_up_of": follow_up}

    use = item.get("use")
    if use:  # one of the rules' own proposals, maybe reworded
        q = next((p for p in run.proposed if p.id == use), None)
        if q is None:
            raise ValueError(f"{use} is not a proposed question")
        q = q.model_copy(deep=True)
        if text:
            q.text = text
        run.proposed = [p for p in run.proposed if p.id != use]
        return q, {"kind": "buyer", "asked_by": "rules" if not text else "agent", "reworded": bool(text)}

    kind = item.get("kind") or ("buyer" if item.get("account_id") else "indication")
    if kind == "terms":
        if not run.opening or run.client is None or run.reading is None:
            raise ValueError("A terms question is for a run started from the rep's words, after "
                             "read_sell_indication")
        if any(q.id == TERMS_ID for q in run.questions):
            raise ValueError("The terms were already confirmed once")
        first = run.client["first_name"]
        options = [str(o) for o in (item.get("options") or [])][:2] or ["Yes, use them", f"{first} has changed something"]
        if len(options) < 2:
            raise ValueError("A terms question has two options: confirm, or something changed")
        return RepQuestion(
            id=TERMS_ID, account_id=None,
            text=text or f"Use the terms from {first}'s {run.client['last_email_date']} email?",
            quote=run.message or "",
            changes=f"{options[0]}: I go on with these terms. {options[1]}: tell me what changed and I set it on "
            "the sell indication before I look for buyers.",
            options=options, effects={},
        ), {"kind": "terms", "asked_by": "agent"}
    if kind == "indication":
        field = item.get("field")
        if field not in INDICATION_FIELDS:
            raise ValueError(f"field must be one of {', '.join(INDICATION_FIELDS)}")
        options = [str(o) for o in (item.get("options") or [])][:3]
        if len(options) < 2 or not text:
            raise ValueError("An indication question needs its text and two or three options")
        if any(q.id == f"Q-IND-{field}" for q in run.questions):
            raise ValueError(f"The {field} question was already asked; use follow_up_of to ask it again")
        span = (run.reading or {}).get(field, {}).get("span")
        quote = (run.message or "")[span[0]:span[1]] if span and run.message else (run.message or "")[:200]
        return RepQuestion(
            id=f"Q-IND-{field}", account_id=None, text=text, quote=quote,
            changes=item.get("changes") or f"The answer sets the sell indication's {field.replace('_', ' ')}; "
            "every buyer is judged again on the new terms.",
            options=options, effects={},
        ), {"kind": "indication", "field": field, "asked_by": "agent"}

    account_id, question = item.get("account_id"), item.get("question")
    if run.evaluation(account_id) is None:
        raise ValueError(f"{account_id} is not a buyer in this run")
    if question not in AGENT_OPTIONS:
        raise ValueError(f"question must be one of {', '.join(AGENT_OPTIONS)}")
    qid = f"Q-{account_id}-{question}"
    if any(q.id == qid for q in run.questions):
        raise ValueError(f"{qid} was already asked")
    if run.evaluation(account_id).status == "excluded":
        raise ValueError(f"{account_id} is excluded by a hard rule; no answer changes that")
    options = AGENT_OPTIONS[question]
    changes, differ = _outcome_text(run, account_id, question, options)
    if not differ:
        raise ValueError(f"No answer to {question} changes {account_id}'s status, so it is not worth the rep's time")
    buyer = run.buyer(account_id)
    return RepQuestion(
        id=qid, account_id=account_id, text=text or f"{QUESTION_WORDS[question].capitalize()} for {buyer.account_name}?",
        quote=best_quote(buyer.crm_notes, question if question in OPTIONS else "issuer_interest", run.indication.issuer),
        changes=changes, options=list(options),
        effects={label: AnswerEffect(question=question, value=v) for label, v in options.items()},
    ), {"kind": "buyer", "asked_by": "agent"}


# ---------------------------------------------------------------------------
# the rep's answers
# ---------------------------------------------------------------------------


def apply_option(run: Run, q: RepQuestion, label: str, actor: str) -> None:
    """A rep answer that is one of the options: the effect goes in as a certain answer and the rules re-run."""
    effect = q.effects[label]
    run.overrides = [o for o in run.overrides if not (o[0] == q.account_id and o[1].question == effect.question)]
    run.overrides.append((q.account_id, effect, q.id))
    meta = run.question_meta.setdefault(q.id, {})
    meta["mapped_to"] = label
    root = meta.get("follow_up_of")
    if root:
        run.question_meta[root]["mapped_to"] = label
    db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": label,
                                     "effect": effect.model_dump(), "mapped_by": actor}, actor=actor,
              account_id=q.account_id)
    run.event("ask", f"Answer applied: {q.text} → {label}", q.account_id)
    rerun(run, why=f"answer {q.id}")


def confirm_terms(run: Run, q: RepQuestion, actor: str) -> None:
    """The rep picked "Yes, use them" on the terms question: nothing changes and nothing needs mapping."""
    run.question_meta.setdefault(q.id, {})["mapped_to"] = "terms confirmed"
    db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": "terms confirmed"},
              actor=actor)
    run.event("ask", f"The rep confirmed the terms in {run.client['first_name'] if run.client else 'the'}'s email")


async def record_rep_answer(run: Run, question_id: str, option: str | None = None, value: Any = None,
                            no_change: str | None = None, field: str | None = None) -> dict:
    """Map a free-text rep answer to a typed change: one of the question's options, or an indication field."""
    q = next((x for x in run.questions if x.id == question_id), None)
    if q is not None and q.answer is None and run.replying_to:
        _answer_from_message(run, q)
    if q is None or q.answer is None:
        return refuse(f"{question_id} is not an answered question")
    meta = run.question_meta.get(q.id, {})
    if meta.get("kind") == "terms":
        return _map_terms(run, q, meta, value, no_change, field)
    option = option or None
    has_value = value is not None and value != ""
    if meta.get("mapped_to") and not (meta["mapped_to"] == "no change" and (option or has_value)):
        return refuse(f"{question_id} is already applied ({meta['mapped_to']})")
    if meta.get("mapped_to") == "no change":  # one correction of a "no change" is allowed
        meta.pop("mapped_to")
        run.event("ask", f"Correcting the earlier “no change” for {q.id}", q.account_id)
    if no_change and not option and not has_value:
        meta["mapped_to"] = "no change"
        db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": "no change",
                                         "why": no_change, "mapped_by": "system_two"}, actor="system_two",
                  account_id=q.account_id)
        run.event("ask", f"Rep's answer to {q.id} changes nothing: {no_change}", q.account_id)
        return {"ok": True, "applied": "no change"}
    if meta.get("kind") == "indication":
        return _set_field(run, q, meta, meta["field"], value)
    if option not in q.effects:
        return refuse(f"option must be one of: {', '.join(q.effects)}")
    apply_option(run, q, option, actor="system_two")
    return {"ok": True, "applied": option, "next": "The rules re-ran. Call evaluate_buyers to see the outcome."}


def _answer_from_message(run: Run, q: RepQuestion) -> None:
    """The rep's message answers an open question: their words become the answer, logged as the rep's."""
    msg = next((m for m in run.messages if m["id"] == run.replying_to), None)
    if msg is None:
        return
    q.answer = msg["text"]
    actor = f"rep:{msg['rep']}" if msg.get("rep") else "rep"
    run.answer_log.append({"t": round(_t(run), 3), "question_id": q.id, "answer": q.answer, "rep": msg.get("rep"),
                           "from_message": msg["id"]})
    run.question_meta.setdefault(q.id, {})["free_text"] = True
    db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": None,
                                     "from_message": msg["id"], "note": "the rep's message; System Two maps it"},
              actor=actor, account_id=q.account_id)


def _map_terms(run: Run, q: RepQuestion, meta: dict, value: Any, no_change: str | None, field: str | None) -> dict:
    """A terms answer in the rep's words can set several fields, one call per field. Each is the rep's statement."""
    has_value = value is not None and value != ""
    if meta.get("mapped_to") == "terms confirmed":
        return {"ok": True, "applied": "terms confirmed"}
    if not has_value:
        if not no_change:
            return refuse("Give field and value for each term the rep changed, or no_change with the reason.")
        if meta.get("set_fields"):
            return {"ok": True, "applied": meta["mapped_to"]}
        meta["mapped_to"] = "no change"
        db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": "no change",
                                         "why": no_change, "mapped_by": "system_two"}, actor="system_two")
        run.event("ask", f"Rep's answer to {q.id} changes no term: {no_change}")
        return {"ok": True, "applied": "no change"}
    if field not in INDICATION_FIELDS:
        return refuse(f"field must be one of {', '.join(INDICATION_FIELDS)}")
    result = _set_field(run, q, meta, field, value)
    if result.get("ok"):
        meta.setdefault("set_fields", []).append(result["applied"])
        meta["mapped_to"] = "; ".join(meta["set_fields"])
    return result


def _set_field(run: Run, q: RepQuestion, meta: dict, field: str, value: Any) -> dict:
    try:
        typed = _typed(field, value)
        ind = (run.indication.model_copy(update={field: typed}) if run.indication is not None else None)
        reading = dict(run.reading or {})
        reading[field] = {"value": typed.isoformat() if hasattr(typed, "isoformat") else typed,
                          "confidence": 1.0, "span": None, "from_rep": True}
        values = {n: f["value"] for n, f in reading.items()}
        missing = [n for n in REQUIRED if values.get(n) is None]
        if ind is None and not missing:
            ind = SellIndication(**{k: v for k, v in values.items() if v is not None and k in SellIndication.model_fields},
                                 **run.extras)
        if ind is not None:
            SellIndication.model_validate(ind.model_dump())
    except (ValueError, ValidationError) as error:
        return refuse(f"{value!r} is not a valid {field}: {error}")
    run.reading, run.missing_fields, run.indication = reading, missing, ind
    meta["mapped_to"] = f"{field} = {typed}"
    db.append(run.run_id, "answer", {"question_id": q.id, "answer": q.answer, "mapped_to": meta["mapped_to"],
                                     "mapped_by": "system_two"}, actor="system_two")
    run.event("ask", f"Rep's answer sets {field.replace('_', ' ')} to {typed}")
    return {"ok": True, "applied": meta["mapped_to"],
            "next": "Call evaluate_buyers: every buyer is judged again on the new terms."}


def _typed(field: str, value: Any) -> Any:
    kind = INDICATION_FIELDS[field]
    if kind is bool:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("true", "yes", "y", "1")
    if kind is date:
        return date.fromisoformat(str(value))
    if kind in (int, float):
        return kind(str(value).replace(",", "").replace("$", ""))
    return str(value)


# ---------------------------------------------------------------------------
# drafts
# ---------------------------------------------------------------------------


def _norm(text: str) -> str:
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return " ".join(text.split())


def quote_in_notes(quote: str, notes: str) -> bool:
    q = _norm(quote).strip().strip('"').strip()
    pieces = [p.strip(" .") for p in re.split(r"…|\.\.\.", q) if p.strip(" .")]
    n = _norm(notes)
    return bool(pieces) and all(p in n for p in pieces)


CURLY = re.compile(r"“([^”]{3,})”")


def verify_quotes(run: Run, account_id: str, brief: list[dict], body: str) -> tuple[list[str], str, list[str]]:
    """Every quote must be found verbatim in this buyer's notes. Unfound quotes are removed and flagged."""
    notes = run.buyer(account_id).crm_notes
    flags: list[str] = []
    lines = []
    for item in brief:
        line = str(item.get("line") or "").strip()
        quote = str(item.get("quote") or "").strip().strip('"“”')
        if quote and quote_in_notes(quote, notes):
            lines.append(f"{line} “{quote}”" if line else f"“{quote}”")
        elif quote:
            flags.append(f"quote removed from the brief, not in the CRM notes: {quote[:80]}")
            lines.append(line + " [quote removed: not found in the CRM notes]")
        else:
            lines.append(line)

    def keep(m: re.Match) -> str:
        if quote_in_notes(m.group(1), notes):
            return m.group(0)
        flags.append(f"quote removed from the email, not in the CRM notes: {m.group(1)[:80]}")
        return "[quote removed: not found in the CRM notes]"

    body = CURLY.sub(keep, body)
    return lines, body, flags


async def draft_introduction(run: Run, account_id: str, brief: list[dict], subject: str, body: str) -> dict:
    waiting = _waiting(run)
    if waiting:
        return waiting
    moved = settle_doubts(run)
    if moved:
        return refuse("Before the first draft, code settled the open doubts: " + ", ".join(moved)
                      + " moved from suggested to needs a human look (an open doubt is never shown as suggested), "
                      "and the split was recomputed. Call evaluate_buyers to see the final statuses, then draft for "
                      "every buyer in drafts_needed.", settled=moved)
    e = run.evaluation(account_id)
    if e is None or e.status not in ("suggested", "needs_look"):
        return refuse(f"{account_id} is not a suggested buyer or a buyer needing a human look; no draft.")
    old = run.drafts.get(account_id)
    if old is not None:
        if not old.checks:
            return refuse("Check the existing draft with check_draft before revising it.")
        if old.stale:
            old = None  # a re-plan: a fresh draft, with its own revision
        elif old.attempts >= MAX_DRAFT_ATTEMPTS:
            return refuse("This draft has been revised once already; it stays as it is, with its checks shown.")
        elif all(c.get("pass") for c in old.checks.values()):
            return refuse("This draft passed its checks; it stays as it is.")
    if len(brief) != 3:
        return refuse("The brief has exactly three lines.")
    if not subject.strip() or not body.strip():
        return refuse("A draft needs a subject and a body.")
    run.set_status("drafting")
    lines, body, flags = verify_quotes(run, account_id, brief, body)
    draft = Draft(account_id=account_id, for_status=e.status, brief=lines, subject=subject.strip(), body=body.strip(),
                  flags=flags, attempts=(old.attempts + 1) if old else 1, for_allocation_usd=e.allocation_usd)
    run.drafts[account_id] = draft
    db.append(run.run_id, "draft", draft.public(), actor="system_two" if run.system_two_mode == "agent" else "system",
              account_id=account_id)
    word = "Revised" if old else "Drafted"
    run.event("draft", f"{word} the introduction for {e.account_name}"
              + (f" ({len(flags)} quote(s) removed)" if flags else ""), account_id)
    return {"ok": True, "brief": lines, "flags": flags, "next": "Call check_draft for this buyer."}


def code_checks(run: Run, account_id: str, subject: str, body: str, *, ind: SellIndication | None = None,
                buyer_id: str | None = None, client: dict | None = None, pool: list | None = None) -> dict[str, dict]:
    """Checks code can make for sure, beside System One's model checks. The buyer direction passes the sell
    indication the draft is about, the buyer it goes to, that indication's CRM client and every buyer."""
    ind = ind or run.indication
    buyer_id = buyer_id or account_id
    client = client if client is not None else run.client
    text = f"{subject}\n{body}"
    low = text.lower()
    pps_forms = [f"{ind.pps:,.2f}", f"{ind.pps:,.0f}" if float(ind.pps).is_integer() else f"{ind.pps:,.2f}"]
    terms = ind.issuer.lower() in low and any(p in text for p in pps_forms) and f"{ind.quantity:,}" in text
    others = [b for b in (pool or run.buyers_all) if b.account_id != buyer_id
              and (b.account_name.lower() in low or b.contact.name.lower() in low)]
    risk_words = ("speculative", "illiquid", "total loss", "lose", "loss of", "risk")
    draft = run.drafts[account_id]
    seller = _seller_named(client, text)
    return {
        **({"seller_not_named": {"pass": not seller, "probability": None, "source": "code",
                                 **({"why": "names the seller: " + ", ".join(seller)} if seller else {})}}
           if client else {}),
        "terms_match": {"pass": terms, "probability": 1.0 if terms else 0.0, "source": "code",
                        **({} if terms else {"why": "issuer, price per share or share count missing or different"})},
        "non_binding": {"pass": "non-binding" in low or "indication of interest" in low, "probability": None,
                        "source": "code"},
        "risk_line": {"pass": any(w in low for w in risk_words), "probability": None, "source": "code"},
        "no_other_buyer": {"pass": not others, "probability": None, "source": "code",
                           **({"why": "names " + ", ".join(b.account_name for b in others)} if others else {})},
        "quotes_verified": {"pass": not draft.flags, "probability": None, "source": "code",
                            **({"why": "; ".join(draft.flags)} if draft.flags else {})},
    }


def _seller_named(client: dict | None, text: str) -> list[str]:
    """The CRM client's full name, first or last name, or id, where it appears in a draft."""
    if not client:
        return []
    words = set(re.findall(r"[a-z0-9-]+", text.lower()))
    names = [client["name"], *client["name"].split(), client["id"]]
    return [n for n in dict.fromkeys(names) if (n.lower() in text.lower() if " " in n else n.lower() in words)]


async def check_draft(run: Run, provider: Provider, account_id: str) -> dict:
    draft = run.drafts.get(account_id)
    if draft is None:
        return refuse(f"No draft for {account_id} yet.")
    result = await provider.check(draft.subject, draft.body)
    run.usage_one.add(result.usage)
    checks = {**result.checks, **code_checks(run, account_id, draft.subject, draft.body)}
    draft.checks = checks
    failing = [n for n, c in checks.items() if not c.get("pass")]
    db.append(run.run_id, "draft_checks", {"attempt": draft.attempts, "checks": checks, "source": result.source},
              actor="system_one", account_id=account_id)
    name = run.evaluation(account_id).account_name
    run.event("draft", f"Checked the draft for {name}: {len(checks) - len(failing)} of {len(checks)} checks pass"
              + (f" (failing: {', '.join(failing)})" if failing else ""), account_id)
    out = {"ok": True, "checks": checks, "failing": failing}
    if failing and draft.attempts < MAX_DRAFT_ATTEMPTS:
        out["next"] = "Revise this draft once with draft_introduction, fixing only what failed, then check it again."
    elif failing:
        out["next"] = "The one revision is used. The draft stays as it is and the rep sees the failing check."
    return out


# ---------------------------------------------------------------------------
# reads and the end
# ---------------------------------------------------------------------------


def read_buyer(run: Run, account_id: str) -> dict:
    b = run.buyer(account_id) or next((x for x in load_buyers() if x.account_id == account_id), None)
    if b is None:
        return refuse(f"No buyer {account_id}")
    e = run.evaluation(account_id)
    return {"ok": True, "buyer": b.model_dump(mode="json"),
            "evaluation": e.model_dump(mode="json") if e else None}


async def finish_run(run: Run, summary: str) -> dict:
    if run.finish_requested:
        return {"ok": True, "status": "done"}
    waiting = _waiting(run)
    if waiting:
        return waiting
    if not run.evaluated():
        return refuse("Evaluate first (evaluate_buyers, or evaluate_indications when starting from a buyer).")
    moved = settle_doubts(run)
    if moved:
        return refuse("Code settled the open doubts: " + ", ".join(moved) + " moved to needs a human look. Draft "
                      "and check for every buyer in drafts_needed (evaluate_buyers), then finish.", settled=moved)
    unanswered = [q.id for q in run.questions if q.answer is not None
                  and not run.question_meta.get(q.id, {}).get("mapped_to")
                  and not any(run.question_meta.get(x.id, {}).get("follow_up_of") == q.id for x in run.questions)]
    if unanswered:
        return refuse("Map each free-text answer with record_rep_answer (an option, a value, or no_change) or ask "
                      "once more: " + ", ".join(unanswered))
    if run.missing_drafts():
        return refuse("Draft an introduction for: " + ", ".join(run.missing_drafts()))
    if run.unchecked_drafts():
        return refuse("Check the drafts for: " + ", ".join(run.unchecked_drafts()))
    if not summary.strip():
        return refuse("Give a short summary: what you understood, what you are unsure of, what the rep should look at.")
    run.summary = summary.strip()
    run.event("record", "Summary: " + run.summary)
    run.finish_requested = True  # the engine sets `done` once the segment has closed and usage is counted
    return {"ok": True, "status": "done", "next": "Finished. End your turn with one short sentence."}
