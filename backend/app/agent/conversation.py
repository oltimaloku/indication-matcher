"""What the agent can do when the rep writes to it after the first stop (docs/conversation-contract.md).

- `explain_buyer`: the trail for one buyer (answers, score parts, rule reasons, the note's words). No model call.
- `record_rep_fact`: a fact the rep stated about a buyer, in the rep's words. Code records it as the rep's
  statement, appends it to what the judge reads for that buyer, judges that one buyer again, and re-runs the rules.
- `record_call_outcome`: passed, interested, or wants an amount. Code updates the split and writes the note to
  the CRM overlay (`app/crm_overlay.py`), never to `buyers.json`.
- `what_if`: a changed term, judged and ruled on a copy of the sell indication. The real one is untouched.

As everywhere, nothing here sets a score or a status: statuses come only from `route()` on new inputs.
"""

from __future__ import annotations

import logging

import re
from datetime import date
from typing import Any

from app import crm_overlay, db
from app.agent import operations as ops
from app.models import BuyerAccount
from app.rules import hard_rules
from app.rules.config import DEFAULT_CONFIG
from app.rules.questions import STATUS_WORDS, best_quote
from app.rules.score import LABELS
from app.runs.providers import Provider
from app.runs.state import Run

MIN_FACT = 8
OUTCOMES = ("passed", "interested", "wants_amount")


def _norm(text: str) -> str:
    return ops._norm(text or "").lower().strip().strip('"').strip()


def rep_said(run: Run, words: str) -> dict | None:
    """The rep message (or the opening) that holds these words, or None. A rep fact must be the rep's own words."""
    w = _norm(words)
    if len(w) < MIN_FACT:
        return None
    for m in reversed(run.messages):
        if m["from"] == "rep" and w in _norm(m["text"]):
            return m
    if run.opening and w in _norm(run.opening):
        return {"id": "opening", "text": run.opening, "rep": None}
    return None


def _rep_name(run: Run, msg: dict | None) -> str | None:
    if msg and msg.get("rep"):
        return msg["rep"]
    last = next((m for m in reversed(run.messages) if m["from"] == "rep" and m.get("rep")), None)
    return last["rep"] if last else None


def _short(e) -> dict:
    return {"status": e.status, "score": round(e.score, 1) if e.score is not None else None,
            "reasons": e.reasons, "flags": e.flags, "allocation_usd": e.allocation_usd}


def snapshot(run: Run) -> dict[str, dict]:
    return {e.account_id: _short(e) for e in run.evaluations}


def changes(run: Run, before: dict[str, dict]) -> list[dict]:
    out = []
    for e in run.evaluations:
        b = before.get(e.account_id)
        now = _short(e)
        if b and (b["status"] != now["status"] or (b["allocation_usd"] or 0) != (now["allocation_usd"] or 0)):
            out.append({"account_id": e.account_id, "account_name": e.account_name,
                        "from": b["status"], "to": now["status"],
                        "allocation_from": b["allocation_usd"], "allocation_to": now["allocation_usd"],
                        "reason": now["reasons"][0] if now["reasons"] else None})
    return out


def split_of(evaluations) -> list[dict]:
    return [{"account_id": e.account_id, "account_name": e.account_name, "usd": e.allocation_usd,
             "shares": e.allocation_shares} for e in evaluations if e.status == "suggested" and e.allocation_usd]


# ---------------------------------------------------------------------------
# explain
# ---------------------------------------------------------------------------


def explain_buyer(run: Run, account_id: str) -> dict:
    """Why a buyer stands where it does, from the trail only."""
    buyer = run.buyer(account_id) or next((b for b in crm_overlay.merged_buyers() if b.account_id == account_id), None)
    if buyer is None:
        return ops.refuse(f"No buyer {account_id}. Buyer ids look like SF-ACC-001.")
    out: dict[str, Any] = {"ok": True, "account_id": account_id, "account_name": buyer.account_name,
                           "ticket_range_usd": [buyer.ticket_min_usd, buyer.ticket_max_usd],
                           "eligibility": buyer.eligibility, "watchlist": buyer.watchlist,
                           "crm_notes": buyer.crm_notes,
                           "rep_facts": [f for f in run.rep_facts if f["account_id"] == account_id],
                           "outcome": run.outcome_of(account_id)}
    e = run.evaluation(account_id)
    if e is None or run.indication is None:
        out["evaluation"] = None
        out["next"] = "This buyer has not been evaluated in this run yet."
        return out
    ind = run.indication
    out["evaluation"] = {
        "status": e.status, "status_words": STATUS_WORDS[e.status], "score": e.score, "score_parts": e.score_parts,
        "reasons": e.reasons, "flags": e.flags, "rank": e.rank, "allocation_usd": e.allocation_usd,
        "hard_rules": hard_rules.hard_rule_reasons(ind, buyer, DEFAULT_CONFIG),
        "answers": {q: {"value": a.value, "top_probability": round(max(a.probabilities.values()), 2),
                        "words": LABELS.get(q, q)} for q, a in e.answers.items()},
        "notes_that_bear": {q: best_quote(buyer.crm_notes, q if q in ("issuer_interest", "structure_fit",
                                                                     "share_type_fit", "price_fit") else "issuer_interest",
                                          ind.issuer)
                            for q in ("issuer_interest", "price_fit", "structure_fit", "share_type_fit")},
        "rep_answers": [{"question_id": qid, "question": eff.question, "value": eff.value}
                        for aid, eff, qid in run.overrides if aid == account_id and not qid.startswith("R-")],
        "agent_readings": [r for r in run.agent_readings if r["account_id"] == account_id],
    }
    out["next"] = ("Answer the rep from this trail: the status, the main reason, the score parts that matter and the "
                   "note's own words. No new judgement unless the rep adds a fact (record_rep_fact).")
    return out


# ---------------------------------------------------------------------------
# rep facts and re-judging one buyer
# ---------------------------------------------------------------------------


def fact_line(text: str, rep: str | None, when: date | None = None) -> str:
    d = (when or date.today()).strftime("%m/%d/%y")
    return f"{d} REP FACT (stated by {('rep ' + rep) if rep else 'the rep'}, not the buyer's own words): \"{text}\""


def with_note(buyer: BuyerAccount, line: str) -> BuyerAccount:
    """A copy of the record with one more note line. Never mutates the cached record."""
    return buyer.model_copy(update={"crm_notes": f"{buyer.crm_notes}\n{line}"})


async def rejudge(run: Run, provider: Provider, account_id: str, why: str) -> dict:
    """Judge one buyer again on the current indication with its current notes, then re-run the rules."""
    buyer = run.buyer(account_id)
    ind = run.indication
    if hard_rules.hard_rule_reasons(ind, buyer, DEFAULT_CONFIG):
        ops.rerun(run, why=why)
        return {"judged": False, "why": "a hard rule excludes this buyer; no model call"}
    judging = await provider.judge(ind, [buyer], run.scenario)
    run.usage_one.add(judging.usage)
    answers = judging.answers.get(account_id)
    if not answers:
        return {"judged": False, "why": "the judge gave no answers for this buyer; nothing changed"}
    from app.runs import reader  # noqa: PLC0415

    answers = (await reader.second_stage(run, {account_id: (ind, buyer)}, {account_id: answers},
                                         as_of=run.scenario.as_of if run.scenario else date.today(),
                                         where="rep fact"))[account_id]
    old = run.model_answers.get(account_id)
    run.model_answers[account_id] = answers
    # The agent's earlier readings of the notes were made before the new fact; the rep's own answers stand.
    dropped = [r for r in run.agent_readings if r["account_id"] == account_id]
    run.agent_readings = [r for r in run.agent_readings if r["account_id"] != account_id]
    run.overrides = [o for o in run.overrides if not (o[0] == account_id and o[2].startswith("R-"))]
    run.rejudged[account_id] = db.now()
    db.append(run.run_id, "rejudge", {
        "why": why, "source": judging.source, "dropped_agent_readings": [r["id"] for r in dropped],
        "before": {q: a.model_dump() for q, a in (old or {}).items()},
        "after": {q: a.model_dump() for q, a in answers.items()}}, actor="system_one", account_id=account_id)
    run.event("judge", f"Judged {buyer.account_name} again: issuer interest {answers['issuer_interest'].p('yes'):.2f}, "
              f"price {answers['price_fit'].value}", account_id)
    ops.rerun(run, why=why)
    return {"judged": True, "answers": {q: {"value": a.value, "top_probability": round(max(a.probabilities.values()), 2)}
                                        for q, a in answers.items()},
            "dropped_agent_readings": [r["id"] for r in dropped]}


async def record_rep_fact(run: Run, provider: Provider, account_id: str, text: str) -> dict:
    if run.direction == "buyer":
        from app.agent import buyer_direction  # noqa: PLC0415

        return await buyer_direction.record_buyer_fact(run, provider, text)
    msg = rep_said(run, text)
    if msg is None:
        return ops.refuse("Give the rep's own words, copied exactly from their message (at least "
                          f"{MIN_FACT} characters). A rep fact is the rep's statement, never your paraphrase.")
    buyer = run.buyer(account_id)
    if buyer is None or run.indication is None or not run.evaluations:
        return ops.refuse(f"{account_id} is not an evaluated buyer in this run. Evaluate the buyers first, or check "
                          "the id with explain_buyer.")
    rep = _rep_name(run, msg)
    fact = {"id": f"F-{len(run.rep_facts) + 1}", "account_id": account_id, "account_name": buyer.account_name,
            "text": text.strip(), "rep": rep, "at": db.now(), "message_id": msg["id"]}
    run.rep_facts.append(fact)
    line = fact_line(fact["text"], rep)
    run.buyers_all = [with_note(b, line) if b.account_id == account_id else b for b in run.buyers_all]
    db.append(run.run_id, "rep_fact", {**fact, "note_line": line,
                                      "note": "the rep's statement, appended to what the judge reads for this buyer"},
              actor=f"rep:{rep}" if rep else "rep", account_id=account_id)
    run.event("record", f"Recorded the rep's fact about {buyer.account_name}: “{fact['text']}”", account_id)
    before = snapshot(run)
    judged = await rejudge(run, provider, account_id, why=f"rep fact {fact['id']}")
    now = run.evaluation(account_id)
    b = before.get(account_id)
    fact["before"] = {"status": b["status"], "score": b["score"]} if b else None
    fact["after"] = {"status": now.status, "score": round(now.score, 1) if now.score is not None else None}
    out = {"ok": True, "fact": fact, "rejudge": judged, "before": before.get(account_id), "after": _short(now),
           "moved": changes(run, before), "split": split_of(run.evaluations)}
    nxt = []
    if now.status == "needs_look":
        nxt.append("The buyer needs a human look because of a doubt. If the rep's fact states that answer outright "
                   "(for example a price limit against this price), settle it with read_from_notes, quoting the rep's "
                   "words from the REP FACT line in the notes; it is recorded as your reading of the rep's fact.")
    if run.missing_drafts():
        nxt.append("Draft and check for: " + ", ".join(run.missing_drafts()) + ".")
    nxt.append("Then tell the rep what changed and why, in one to three sentences.")
    out["next"] = " ".join(nxt)
    return out


def money(text: str) -> float | None:
    """US$ from the rep's words: "$400k", "400,000", "$1.2M"."""
    m = re.search(r"\$?\s*([\d][\d,]*(?:\.\d+)?)\s*(k|m|mm|million|thousand)?\b", (text or "").lower())
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    unit = m.group(2) or ""
    return n * (1_000_000 if unit in ("m", "mm", "million") else 1_000 if unit in ("k", "thousand") else 1)


# ---------------------------------------------------------------------------
# call outcomes and the CRM write-back
# ---------------------------------------------------------------------------


def record_call_outcome(run: Run, account_id: str, outcome: str, note: str, amount_usd: Any = None) -> dict:
    """The rep says what happened on a call. Code records it, re-plans the split and writes the note to the CRM."""
    if outcome not in OUTCOMES:
        return ops.refuse(f"outcome is one of {', '.join(OUTCOMES)}")
    if run.direction == "buyer":
        return ops.refuse("Call outcomes are recorded on a sell indication's run (the seller direction).")
    e = run.evaluation(account_id)
    if e is None:
        return ops.refuse(f"{account_id} is not a buyer in this run.")
    msg = rep_said(run, note)
    if msg is None:
        return ops.refuse("Give the rep's own words about this buyer as the note, copied exactly from their message "
                          f"(at least {MIN_FACT} characters).")
    amount = None
    if outcome == "wants_amount":
        try:
            amount = float(str(amount_usd).replace(",", "").replace("$", "")) if amount_usd not in (None, "") else None
        except ValueError:
            amount = None
        amount = amount or money(note)
        if not amount or amount <= 0:
            return ops.refuse("wants_amount needs the amount in US$ the rep stated (amount_usd).")
        if run.indication is not None and amount > run.indication.total_value_usd:
            amount = run.indication.total_value_usd
    rep = _rep_name(run, msg)
    record = {"id": f"O-{len(run.outcomes) + 1}", "account_id": account_id, "account_name": e.account_name,
              "outcome": outcome, "amount_usd": amount, "note": note.strip(), "rep": rep, "at": db.now(),
              "written_to_crm": False, "message_id": msg["id"]}
    issuer = run.indication.issuer if run.indication else ""
    words = {"passed": "passed", "interested": "is interested", "wants_amount": f"wants US${amount or 0:,.0f}"}[outcome]
    line = (f"{date.today().strftime('%m/%d/%y')} REP CALL NOTE ({('rep ' + rep) if rep else 'rep'}): {issuer} - {words}. "
            f"Rep's words: \"{note.strip()}\"")
    from app.crm_source import source  # noqa: PLC0415

    try:
        source().append_note(account_id, line, run_id=run.run_id, rep=rep, kind="call_outcome")
        record["written_to_crm"] = True
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("CRM write-back failed for %s", account_id)
    run.outcomes.append(record)
    actor = f"rep:{rep}" if rep else "rep"
    db.append(run.run_id, "call_outcome", record, actor=actor, account_id=account_id)
    if record["written_to_crm"]:
        db.append(run.run_id, "crm_write", {"account_id": account_id, "line": line,
                                           "where": "CRM overlay (runtime), not buyers.json"}, actor=actor,
                  account_id=account_id)
    else:
        db.append(run.run_id, "crm_write_failed", {"account_id": account_id, "line": line}, actor="system",
                  account_id=account_id)
    run.event("record", f"Recorded the call with {e.account_name}: {words}. Note written to the CRM record.", account_id)
    before = snapshot(run)
    before_split = split_of(run.evaluations)
    ops.rerun(run, why=f"call outcome {record['id']}")
    b, now = before.get(account_id), run.evaluation(account_id)
    record["before"] = {"status": b["status"], "score": b["score"], "allocation_usd": b["allocation_usd"]} if b else None
    record["after"] = {"status": now.status, "score": round(now.score, 1) if now.score is not None else None,
                       "allocation_usd": now.allocation_usd}
    out = {"ok": True, "outcome": record, "moved": changes(run, before), "split_before": before_split,
           "split_after": split_of(run.evaluations),
           "unplaced": [{"account_id": x.account_id, "account_name": x.account_name, "reason": x.reasons[-1]}
                        for x in run.evaluations if "no_piece" in x.flags]}
    stale = [aid for aid in run.missing_drafts()]
    out["next"] = (("Redraft and check (the old draft is out of date or missing): " + ", ".join(stale) + ". ")
                   if stale else "") + "Then tell the rep how the split changed, in one to three sentences."
    return out


# ---------------------------------------------------------------------------
# what-if on the terms
# ---------------------------------------------------------------------------

# The fields a what-if may change, and the buyer answers a rep gave that no longer hold once the field changes.
WHAT_IF_FIELDS = {"pps": ("price_fit",), "quantity": ("ticket_fit",), "min_partial_usd": ("ticket_fit",),
                  "partial_fill_allowed": ("ticket_fit",), "share_type": ("share_type_fit",),
                  "transaction_type": ("structure_fit",), "expiry_date": ()}


def _still_holds(effect, field: str, old: Any, new: Any) -> bool:
    """A price answer given at the real price still holds when the price moves in its favour: in range stays in
    range at a lower price, out of range stays out at a higher one. Anything else is judged again."""
    if field != "pps" or effect.question != "price_fit" or old == new:
        return old == new
    return (new < old and effect.value == "in_range") or (new > old and effect.value == "out_of_range")


async def _outcome(run: Run, provider: Provider, ind, overrides, buyers) -> tuple[list, dict]:
    """Judge (or reuse the run's answers on these exact terms) and rule, on any indication. Changes no run state."""
    from app.rules.doubts import settle_open_doubts  # noqa: PLC0415
    from app.rules.questions import apply_answer  # noqa: PLC0415
    from app.rules.routing import route  # noqa: PLC0415

    usage: dict = {}
    if run.model_answers and run.judged_for == ops._indication_key(ind):
        answers = {k: dict(v) for k, v in run.model_answers.items()}
    else:
        passing = [b for b in buyers if not hard_rules.hard_rule_reasons(ind, b, DEFAULT_CONFIG)]
        judging = await provider.judge(ind, passing, run.scenario)
        usage = judging.usage if isinstance(judging.usage, dict) else {}
        run.usage_one.add(judging.usage)
        answers = {k: dict(v) for k, v in judging.answers.items()}
        from app.runs import reader  # noqa: PLC0415

        reads = len(run.reader_reads)
        answers = await reader.second_stage(
            run, {b.account_id: (ind, b) for b in passing if b.account_id in answers}, answers,
            as_of=run.scenario.as_of if run.scenario else date.today(), where="what-if", record=False)
        if len(run.reader_reads) > reads:
            usage = {**usage, "reader": run.reader_reads[-1]}
    for aid, effect, _qid in overrides:
        if aid in answers:
            answers = apply_answer(answers, aid, effect)
    passed, amounts = run.passed(), run.stated_amounts()
    routed = route(ind, buyers, answers, DEFAULT_CONFIG, passed, amounts)
    if run.doubts_settled:
        routed = settle_open_doubts(ind, buyers, routed, DEFAULT_CONFIG, passed, amounts)
    return routed, usage


def _side(routed) -> dict:
    return {"suggested": [{"account_id": e.account_id, "account_name": e.account_name, "score": round(e.score or 0, 1)}
                          for e in routed if e.status == "suggested"],
            "needs_look": [{"account_id": e.account_id, "account_name": e.account_name,
                            "score": round(e.score or 0, 1)} for e in routed if e.status == "needs_look"],
            "split": split_of(routed)}


async def what_if(run: Run, provider: Provider, field: str, value: Any, asked: str = "") -> dict:
    if run.direction == "buyer":
        return ops.refuse("A what-if is on one sell indication's terms (the seller direction).")
    if run.indication is None:
        return ops.refuse("The sell indication is not read yet (or is incomplete), so there is nothing to vary.")
    if field not in WHAT_IF_FIELDS:
        return ops.refuse(f"field is one of {', '.join(WHAT_IF_FIELDS)}")
    real = run.indication
    try:
        typed = ops._typed(field, value)
        copy = real.model_copy(update={field: typed})
        copy = type(real).model_validate(copy.model_dump())
    except (ValueError, TypeError) as error:
        return ops.refuse(f"{value!r} is not a valid {field}: {error}")
    dropped = set(WHAT_IF_FIELDS[field])
    kept = [o for o in run.overrides if o[1].question not in dropped or _still_holds(o[1], field, getattr(real, field), typed)]
    left_out = [o for o in run.overrides if o not in kept]
    buyers = run.buyers_all or list(crm_overlay.merged_buyers())
    before, u1 = await _outcome(run, provider, real, run.overrides, buyers)  # the run as it stands
    after, u2 = await _outcome(run, provider, copy, kept, buyers)
    b_by = {e.account_id: e for e in before}
    moved = []
    for e in after:
        b = b_by.get(e.account_id)
        if b is not None and b.status != e.status:
            moved.append({"account_id": e.account_id, "account_name": e.account_name, "from": b.status,
                          "to": e.status, "reason": e.reasons[0] if e.reasons else None})
    cost = sum(float(u.get("cost_usd") or 0) for u in (u1, u2))
    calls = sum(int(u.get("calls") or 0) for u in (u1, u2))
    cached = sum(int(u.get("cached_calls") or 0) for u in (u1, u2))
    old = getattr(real, field)
    shown = lambda v: v.isoformat() if hasattr(v, "isoformat") else v  # noqa: E731
    entry = {
        "id": f"W-{len(run.what_ifs) + 1}", "asked": asked or "", "change": {"field": field, "from": shown(old),
                                                                            "to": shown(typed)},
        "before": _side(before), "after": _side(after), "moved": moved,
        "note": (f"Judged and ruled on a copy with {field.replace('_', ' ')} {shown(typed)}; the real sell indication "
                 f"is unchanged ({field.replace('_', ' ')} {shown(old)}). "
                 + (f"{len(left_out)} answer(s) given for the real terms may not hold at the new value and were left "
                    "out of the copy, so the judge's own answer stands there: "
                    + ", ".join(f"{o[0]} {o[1].question}={o[1].value}" for o in left_out) + ". " if left_out else "")
                 + f"System One: {calls} calls ({cached} cached), US${cost:.4f}."),
        "cost_usd": round(cost, 4), "calls": calls, "cached_calls": cached, "at": db.now(),
    }
    reads = [u["reader"] for u in (u1, u2) if u.get("reader")]
    if reads:  # only with JUDGE_READER=claude: the copy's buyers were read again after the filter
        entry["note"] += (" Claude read the notes of " + " and ".join(str(r["read"]) for r in reads)
                          + " buyers after the filter, on " + ("each side." if len(reads) > 1 else "the copy."))
        entry["reader"] = reads
    run.what_ifs.append(entry)
    run.event("rule", f"What-if: {field.replace('_', ' ')} {shown(old)} → {shown(typed)}: {len(moved)} buyer(s) move; "
              "the real terms are unchanged")
    db.append(run.run_id, "what_if", entry, actor="system", account_id=None)
    return {"ok": True, "what_if": entry,
            "next": "Tell the rep who moves and how the split changes, and say the real terms are unchanged."}
