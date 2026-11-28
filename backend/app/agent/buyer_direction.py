"""Start from a buyer: one buyer judged against each open sell indication, with the same six questions and the
same rules (the hard rules apply per indication).

The open sell indications are `backend/data/open_indications.json` (SYNTHETIC: the eight scenario indications,
as if all were open at once). The run reuses the seller direction's machinery with one change of key: in a buyer
run, `run.model_answers`, `run.overrides`, questions and drafts are keyed by `indication_id` instead of
`account_id`. So a rep answer still goes in as a certain answer through `apply_answer`, and the agent's reading
of a note is still checked word for word, exactly as for a sell indication.
"""

from __future__ import annotations

import json
from datetime import date
from functools import cache
from pathlib import Path

from app import crm_overlay, db
from app.agent import operations as ops
from app.models import AnswerEffect, RepQuestion, SellIndication
from app.rules import hard_rules, split
from app.rules.config import DEFAULT_CONFIG
from app.rules.data import load_buyers, load_scenarios
from app.rules.questions import STATUS_WORDS, open_doubts, propose_questions
from app.rules.routing import STATUS_ORDER, evaluate_buyer
from app.rules.score import LABELS, answer_confidence
from app.runs.providers import Provider
from app.runs.state import Draft, Run

PATH = Path(__file__).resolve().parents[2] / "data" / "open_indications.json"
FIELDS = tuple(SellIndication.model_fields)


@cache
def _file() -> dict:
    return json.loads(PATH.read_text())


def open_indications() -> list[dict]:
    return list(_file()["indications"])


def indication(item: dict) -> SellIndication:
    return SellIndication(**{k: v for k, v in item.items() if k in FIELDS})


def listing() -> dict:
    """`GET /api/indications`."""
    out = []
    for i in open_indications():
        ind = indication(i)
        out.append({"indication_id": i["indication_id"], "issuer": ind.issuer, "total_value_usd": ind.total_value_usd,
                    "pps": ind.pps, "quantity": ind.quantity, "share_type": ind.share_type,
                    "transaction_type": ind.transaction_type,
                    "expiry_date": ind.expiry_date.isoformat() if ind.expiry_date else None,
                    "client_id": i.get("client_id")})
    return {"synthetic": True, "indications": out}


def _item(indication_id: str) -> dict | None:
    return next((i for i in open_indications() if i["indication_id"] == indication_id), None)


def _client(item: dict) -> dict | None:
    from app.agent.crm import load_crm  # noqa: PLC0415

    return next((c for c in load_crm()["clients"] if c["id"] == item.get("client_id")), None)


# ---------------------------------------------------------------------------
# finding the buyer
# ---------------------------------------------------------------------------

GENERIC = {"capital", "partners", "fund", "family", "office", "ventures", "holdings", "trust", "growth", "equity",
           "secondary", "secondaries", "opportunities", "endowment", "lp", "the", "and", "&"}


def find_buyer(text: str):
    """A buyer whose firm name appears in `text`: the full name, its first two words, or a distinctive first word."""
    t = " ".join((text or "").lower().replace("’", "'").split())
    words = set(t.replace(",", " ").replace(".", " ").split())
    buyers = crm_overlay.merged_buyers()
    for test in (lambda n: n in t,
                 lambda n: len(n.split()) >= 2 and " ".join(n.split()[:2]) in t,
                 lambda n: n.split()[0] not in GENERIC and len(n.split()[0]) >= 5 and n.split()[0] in words):
        hit = next((b for b in buyers if test(b.account_name.lower())), None)
        if hit:
            return hit
    return None


def buyer_record(buyer) -> dict:
    d = buyer.model_dump(mode="json")
    d["rep_notes"] = crm_overlay.notes_for(buyer.account_id)
    d["synthetic"] = True
    return d


def start(run: Run, buyer, query: str) -> dict:
    run.direction = "buyer"
    run.buyers_all = [buyer]
    run.buyer_record = buyer_record(buyer)
    db.append(run.run_id, "crm_found", {"query": query, "account_id": buyer.account_id, "direction": "buyer"},
              actor="system_two", account_id=buyer.account_id)
    run.event("read", f"Searched the CRM: found the buyer {buyer.account_name} ({buyer.account_id})", buyer.account_id)
    return {"ok": True, "direction": "buyer", "buyer": run.buyer_record,
            "open_sell_indications": len(open_indications()),
            "next": "This run starts from a buyer. If the rep stated a fact about the buyer (a budget, a theme), record "
                    "it with record_rep_fact in the rep's words. Then call evaluate_indications."}


# ---------------------------------------------------------------------------
# judging and ruling, per indication
# ---------------------------------------------------------------------------


async def evaluate_indications(run: Run, provider: Provider) -> dict:
    if run.direction != "buyer" or not run.buyers_all:
        return ops.refuse("This tool is for a run that starts from a buyer. Find the buyer with search_crm first.")
    waiting = ops._waiting(run)
    if waiting:
        return waiting
    buyer = run.buyers_all[0]
    scenarios = load_scenarios()
    todo = [i for i in open_indications() if i["indication_id"] not in run.model_answers]
    if todo:
        run.set_status("judging")
        run.event("judge", f"Judging {buyer.account_name} against {len(todo)} open sell indications, 6 questions each")
    for item in todo:
        ind = indication(item)
        if hard_rules.hard_rule_reasons(ind, buyer, DEFAULT_CONFIG):
            run.model_answers[item["indication_id"]] = {}
            continue
        judging = await provider.judge(ind, [buyer], scenarios.get(item["scenario_id"]))
        run.usage_one.add(judging.usage)
        run.model_answers[item["indication_id"]] = judging.answers.get(buyer.account_id, {})
        if judging.failures:
            run.judge_failures[item["indication_id"]] = "; ".join(judging.failures.values())
    if todo:
        db.append(run.run_id, "model_answers", {
            "direction": "buyer", "account_id": buyer.account_id,
            "answers": {iid: {q: a.model_dump() for q, a in qs.items()} for iid, qs in run.model_answers.items()},
            "failures": run.judge_failures}, actor="system_one", account_id=buyer.account_id)
        await _read(run, buyer, [i for i in todo if run.model_answers.get(i["indication_id"])], scenarios,
                    where="buyer run")
    rerun(run, why="evaluate_indications")
    return result(run)


async def _read(run: Run, buyer, items: list[dict], scenarios: dict, where: str) -> None:
    """The second-stage reader (JUDGE_READER=claude) on this buyer against the open indications it judged."""
    from app.runs import reader  # noqa: PLC0415

    if not reader.enabled() or not items or run.system_two_mode != "agent":
        return
    keyed = {i["indication_id"]: (indication(i), buyer) for i in items}
    as_of = {i["indication_id"]: (s.as_of if (s := scenarios.get(i["scenario_id"])) else date.today()) for i in items}
    merged = await reader.second_stage(run, keyed, {k: run.model_answers[k] for k in keyed}, as_of=as_of, where=where)
    run.model_answers.update(merged)


def _piece(ind: SellIndication, buyer) -> tuple[float | None, str | None]:
    shares, why = split.plan(ind, [buyer], DEFAULT_CONFIG)
    n = shares.get(buyer.account_id)
    return (round(n * ind.pps, 2), None) if n else (None, why.get(buyer.account_id))


def rerun(run: Run, why: str) -> None:
    """Rule on the buyer against every open indication with the current answers. Code only."""
    run.set_status("ruling")
    buyer = run.buyers_all[0]
    answers_all = ops.answers_with_overrides(run)
    before = {i["indication_id"]: i["status"] for i in run.open_indications}
    rows, proposed, doubts = [], [], []
    asked = {q.id for q in run.questions}
    for item in open_indications():
        iid = item["indication_id"]
        ind = indication(item)
        answers = answers_all.get(iid) or None
        e = evaluate_buyer(ind, buyer, answers, DEFAULT_CONFIG)
        for q in open_doubts(ind, [buyer], [e], DEFAULT_CONFIG):
            doubts.append(_rekey(q, iid, ind))
        for q in propose_questions(ind, [buyer], [e], DEFAULT_CONFIG):
            q = _rekey(q, iid, ind)
            if q.id not in asked:
                proposed.append(q)
        flags = list(e.flags)
        reasons = list(e.reasons)
        status = e.status
        if run.doubts_settled and status == "suggested" and any(d.account_id == iid for d in doubts):
            d = next(d for d in doubts if d.account_id == iid)
            status, reasons, flags = "needs_look", [f"Open doubt, not answered: {d.text} ({d.changes})"], flags + ["open_doubt"]
        piece, no_piece = _piece(ind, buyer) if status == "suggested" else (None, None)
        if status == "suggested" and piece is None:
            flags.append("no_piece")
            reasons.append("No piece: " + (no_piece or "no valid piece for this buyer"))
        rows.append({
            "indication_id": iid, "issuer": ind.issuer, "share_type": ind.share_type,
            "transaction_type": ind.transaction_type, "pps": ind.pps, "quantity": ind.quantity,
            "total_value_usd": ind.total_value_usd, "partial_fill_allowed": ind.partial_fill_allowed,
            "min_partial_usd": ind.min_partial_usd,
            "expiry_date": ind.expiry_date.isoformat() if ind.expiry_date else None,
            "answers": {q: {**a.model_dump(mode="json"), "top_probability": round(max(a.probabilities.values()), 4)}
                        for q, a in e.answers.items()},
            "score": round(e.score, 2) if e.score is not None else None, "score_parts": e.score_parts,
            "status": status, "reasons": reasons, "flags": flags, "piece_usd": piece,
            "rejudged_at": run.rejudged.get(iid)})
    rows.sort(key=lambda r: (STATUS_ORDER[r["status"]], -(r["score"] or 0), r["indication_id"]))
    for rank, r in enumerate([r for r in rows if r["status"] == "suggested"], start=1):
        r["rank"] = rank
    run.open_indications = rows
    run.proposed = [] if run.doubts_settled else proposed
    run.open_doubts = doubts
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUS_WORDS}
    run.event("rule", f"Ruled {buyer.account_name} against {len(rows)} sell indications: {counts['suggested']} "
              f"suggested, {counts['needs_look']} need a human look, {counts['not_a_fit']} not a fit, "
              f"{counts['excluded']} excluded")
    for r in rows:
        if r["indication_id"] in before and before[r["indication_id"]] != r["status"]:
            run.event("rule", f"{r['issuer']} moved from {STATUS_WORDS[before[r['indication_id']]]} to "
                      f"{STATUS_WORDS[r['status']]}")
    if run.summary:
        for iid, d in run.drafts.items():
            r = next((x for x in rows if x["indication_id"] == iid), None)
            if r and not d.stale and r["status"] != d.for_status and r["status"] in ("suggested", "needs_look"):
                d.stale = f"now {STATUS_WORDS[r['status']]}, not {STATUS_WORDS[d.for_status]}"
    db.append(run.run_id, "rule_outcome", {
        "why": why, "direction": "buyer", "account_id": buyer.account_id,
        "overrides": [{"indication_id": a, "question": e.question, "value": e.value, "question_id": q}
                      for a, e, q in run.overrides],
        "indications": [{k: r[k] for k in ("indication_id", "status", "score", "score_parts", "reasons", "flags",
                                           "piece_usd")} for r in rows]})


def _rekey(q: RepQuestion, iid: str, ind: SellIndication) -> RepQuestion:
    """The rules' question about this buyer, keyed by the sell indication it is about."""
    question = next(iter(q.effects.values())).question if q.effects else "x"
    return q.model_copy(update={"id": f"Q-{iid}-{question}", "account_id": iid,
                                "text": f"{ind.issuer} (US${ind.pps:,.2f}, {ind.share_type}, {ind.transaction_type}): {q.text}"})


def result(run: Run) -> dict:
    buyer = run.buyers_all[0]
    show = [{k: r[k] for k in ("indication_id", "issuer", "status", "score", "reasons", "flags", "piece_usd", "pps",
                               "share_type", "transaction_type", "total_value_usd")}
            | {"answers": {q: {"value": a["value"], "top_probability": a["top_probability"]}
                           for q, a in r["answers"].items()}}
            for r in run.open_indications]
    return {"ok": True, "buyer": {"account_id": buyer.account_id, "account_name": buyer.account_name,
                                  "ticket_range_usd": [buyer.ticket_min_usd, buyer.ticket_max_usd],
                                  "watchlist": buyer.watchlist, "crm_notes": buyer.crm_notes},
            "indications": show,
            "proposed_questions": [ops._question_public(q) for q in run.proposed],
            "open_doubts": [{"indication_id": q.account_id, "text": q.text, "options": q.options, "note": q.quote}
                            for q in run.open_doubts
                            if next((r for r in run.open_indications if r["indication_id"] == q.account_id),
                                    {}).get("status") == "suggested"],
            "about_doubts": ("A suggested sell indication with an open doubt goes to needs a human look when drafting "
                             "starts, unless it is settled first: read_from_notes (account_id = the indication_id) "
                             "when the buyer's note states the fact outright, otherwise ask the rep."),
            "drafts_needed": [n.account_id for n in run.needs_drafts()],
            "drafts_missing": run.missing_drafts()}


def settle(run: Run) -> list[str]:
    if run.doubts_settled or not run.open_indications:
        return []
    before = {r["indication_id"]: r["status"] for r in run.open_indications}
    run.doubts_settled = True
    rerun(run, why="questions over: open doubts settled")
    moved = [r for r in run.open_indications if before.get(r["indication_id"]) == "suggested"
             and r["status"] == "needs_look"]
    db.append(run.run_id, "doubts_settled", {"moved_to_needs_look": [r["indication_id"] for r in moved],
                                             "direction": "buyer"}, actor="system")
    return [r["issuer"] for r in moved]


def read_from_notes(run: Run, indication_id: str, question: str, option: str, quote: str) -> dict:
    waiting = ops._waiting(run)
    if waiting:
        return waiting
    row = next((r for r in run.open_indications if r["indication_id"] == indication_id), None)
    if row is None:
        return ops.refuse(f"{indication_id} is not an evaluated sell indication. Ids look like SI-SC-01.")
    if run.doubts_settled and indication_id not in run.rejudged:
        return ops.refuse("Drafting has started and the doubts are settled; no more readings.")
    if row["status"] == "excluded":
        return ops.refuse("A hard rule excludes this buyer from that sell indication; no reading changes that.")
    if question not in ops.READABLE or option not in ops.READABLE[question]:
        return ops.refuse("question and option must be one of: " + "; ".join(f"{q}: {', '.join(o)}"
                                                                              for q, o in ops.READABLE.items()))
    model = run.model_answers.get(indication_id, {}).get(question)
    if model is not None and answer_confidence(model, DEFAULT_CONFIG) >= DEFAULT_CONFIG.low_confidence:
        return ops.refuse(f"The model is already sure of {question}; there is no doubt to settle.")
    buyer = run.buyers_all[0]
    q = ops._norm(quote or "").strip().strip('"').strip()
    if len(q) < ops.MIN_READING_QUOTE or q not in ops._norm(buyer.crm_notes):
        return ops.refuse("That quote is not in the buyer's notes word for word. Copy it exactly, or ask the rep.")
    effect = AnswerEffect(question=question, value=ops.READABLE[question][option])
    rid = f"R-{indication_id}-{question}"
    run.overrides = [o for o in run.overrides if not (o[0] == indication_id and o[1].question == question)]
    run.overrides.append((indication_id, effect, rid))
    reading = {"id": rid, "account_id": buyer.account_id, "indication_id": indication_id,
               "account_name": buyer.account_name, "question": question, "option": option, "quote": q, "by": "agent",
               "at": db.now(), "t": round(ops._t(run), 3)}
    run.agent_readings = [r for r in run.agent_readings if r["id"] != rid] + [reading]
    db.append(run.run_id, "agent_reading", {**reading, "effect": effect.model_dump(),
                                            "note": "the agent's reading of the buyer's note, not the rep's answer"},
              actor="system_two", account_id=buyer.account_id)
    run.event("rule", f"Read from {buyer.account_name}'s notes for {row['issuer']}: {LABELS.get(question, question)} "
              f"→ {option} (“{q}”)")
    rerun(run, why=f"agent reading {rid}")
    now = next(r for r in run.open_indications if r["indication_id"] == indication_id)
    return {"ok": True, "applied": option, "status": now["status"], "score": now["score"]}


async def record_buyer_fact(run: Run, provider: Provider, text: str) -> dict:
    """A fact the rep stated about this buyer (a budget, a theme): logged as the rep's, appended to what the judge
    reads, and the buyer judged again against every open sell indication."""
    from app.agent.conversation import _rep_name, fact_line, rep_said, with_note  # noqa: PLC0415

    msg = rep_said(run, text)
    if msg is None:
        return ops.refuse("Give the rep's own words, copied exactly from their message.")
    buyer = run.buyers_all[0]
    rep = _rep_name(run, msg)
    fact = {"id": f"F-{len(run.rep_facts) + 1}", "account_id": buyer.account_id, "account_name": buyer.account_name,
            "text": text.strip(), "rep": rep, "at": db.now(), "message_id": msg["id"]}
    run.rep_facts.append(fact)
    line = fact_line(fact["text"], rep)
    run.buyers_all = [with_note(buyer, line)]
    db.append(run.run_id, "rep_fact", {**fact, "note_line": line}, actor=f"rep:{rep}" if rep else "rep",
              account_id=buyer.account_id)
    run.event("record", f"Recorded the rep's fact about {buyer.account_name}: “{fact['text']}”", buyer.account_id)
    if not run.open_indications:
        return {"ok": True, "fact": fact, "next": "Call evaluate_indications; the judge reads the fact."}
    before = {r["indication_id"]: r["status"] for r in run.open_indications}
    run.model_answers = {}  # judge again against every open indication, with the fact
    run.agent_readings = []
    run.overrides = [o for o in run.overrides if not o[2].startswith("R-")]
    for iid in before:
        run.rejudged[iid] = db.now()
    out = await evaluate_indications(run, provider)
    out["fact"] = fact
    out["moved"] = [{"indication_id": r["indication_id"], "issuer": r["issuer"], "from": before[r["indication_id"]],
                     "to": r["status"]} for r in run.open_indications if before.get(r["indication_id"]) != r["status"]]
    return out


# ---------------------------------------------------------------------------
# drafts: one per suggested (or needs-look) sell indication, anonymous as always
# ---------------------------------------------------------------------------


async def draft(run: Run, indication_id: str, brief: list[dict], subject: str, body: str) -> dict:
    waiting = ops._waiting(run)
    if waiting:
        return waiting
    moved = settle(run)
    if moved:
        return ops.refuse("Before the first draft, code settled the open doubts: " + ", ".join(moved)
                          + " moved to needs a human look. Call evaluate_indications to see the final statuses.")
    row = next((r for r in run.open_indications if r["indication_id"] == indication_id), None)
    if row is None or row["status"] not in ("suggested", "needs_look"):
        return ops.refuse(f"{indication_id} is not a suggested or needs-a-look sell indication; no draft.")
    old = run.drafts.get(indication_id)
    if old is not None and not old.stale:
        if not old.checks:
            return ops.refuse("Check the existing draft with check_draft before revising it.")
        if old.attempts >= ops.MAX_DRAFT_ATTEMPTS or all(c.get("pass") for c in old.checks.values()):
            return ops.refuse("This draft stays as it is, with its checks shown.")
    else:
        old = None
    if len(brief) != 3 or not subject.strip() or not body.strip():
        return ops.refuse("A draft needs exactly three brief lines, a subject and a body.")
    run.set_status("drafting")
    buyer = run.buyers_all[0]
    lines, body, flags = ops.verify_quotes(run, buyer.account_id, brief, body)
    d = Draft(account_id=indication_id, for_status=row["status"], brief=lines, subject=subject.strip(),
              body=body.strip(), flags=flags, attempts=(old.attempts + 1) if old else 1,
              for_allocation_usd=row["piece_usd"])
    run.drafts[indication_id] = d
    db.append(run.run_id, "draft", {**d.public(), "indication_id": indication_id}, actor="system_two",
              account_id=buyer.account_id)
    run.event("draft", f"Drafted the introduction to {buyer.account_name} for the {row['issuer']} sell indication")
    return {"ok": True, "brief": lines, "flags": flags, "next": "Call check_draft with this indication_id."}


async def check(run: Run, provider: Provider, indication_id: str) -> dict:
    d = run.drafts.get(indication_id)
    item = _item(indication_id)
    if d is None or item is None:
        return ops.refuse(f"No draft for {indication_id} yet.")
    res = await provider.check(d.subject, d.body)
    run.usage_one.add(res.usage)
    buyer = run.buyers_all[0]
    checks = {**res.checks, **ops.code_checks(run, indication_id, d.subject, d.body, ind=indication(item),
                                              buyer_id=buyer.account_id, client=_client(item),
                                              pool=list(load_buyers()))}
    if not _client(item):
        checks["seller_not_named"] = {"pass": True, "probability": None, "source": "code",
                                      "why": "no CRM client is tied to this sell indication"}
    d.checks = checks
    failing = [n for n, c in checks.items() if not c.get("pass")]
    db.append(run.run_id, "draft_checks", {"attempt": d.attempts, "checks": checks, "source": res.source,
                                           "indication_id": indication_id}, actor="system_one",
              account_id=buyer.account_id)
    run.event("draft", f"Checked the draft for {item['issuer']}: {len(checks) - len(failing)} of {len(checks)} pass"
              + (f" (failing: {', '.join(failing)})" if failing else ""))
    out = {"ok": True, "checks": checks, "failing": failing}
    if failing and d.attempts < ops.MAX_DRAFT_ATTEMPTS:
        out["next"] = "Revise this draft once with draft_introduction, fixing only what failed, then check it again."
    return out


def explain(run: Run, indication_id: str) -> dict:
    row = next((r for r in run.open_indications if r["indication_id"] == indication_id), None)
    if row is None:
        return ops.refuse(f"{indication_id} is not an evaluated sell indication.")
    item = _item(indication_id)
    ind = indication(item)
    return {"ok": True, **row, "hard_rules": hard_rules.hard_rule_reasons(ind, run.buyers_all[0], DEFAULT_CONFIG),
            "crm_notes": run.buyers_all[0].crm_notes, "today": date.today().isoformat()}
