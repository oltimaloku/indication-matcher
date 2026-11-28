"""The second-stage reader: one Claude call reads the notes of the buyers that passed the filter.

Behind `JUDGE_READER` (`off` or `claude`; the default is `DEFAULT_MODE`). With `off` nothing here runs and no
event, audit row or field is added. With `claude`, after stage one (hard rules, Clef-flash, the rules):

1. `rules.reader.shortlist` picks the buyers worth a careful read from stage one's routing, and records why or why
   not for every buyer.
2. One Claude call, through the same Agent SDK and authentication as the agent, with no tools, gets the sell
   indication, each shortlisted buyer's record and full notes (rep notes included) and the same six questions with
   the same fixed options Clef-flash gets. It returns, per buyer and question, an option, a stated confidence
   (high, medium, low) and a quote from the notes, or "not stated".
3. `rules.reader.merge` checks every quote word for word and keeps stage one's answer where a quote is not found.
   The rules, the score and the split then run as before. The reader cannot set a status or a score.

If the call fails or times out, the run goes on with stage one's answers and says so in one event.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from datetime import date
from typing import Any

from app import db
from app.models import BuyerAccount, BuyerAnswers, SellIndication
from app.rules import reader as rr
from app.rules.config import DEFAULT_CONFIG, READER_CONFIG
from app.rules.routing import evaluate_buyer

logger = logging.getLogger(__name__)

# On by default since round 4 met the decision rule written before it ran (docs/handovers/t-filter-then-read.md):
# freeze b9c1ecb, results 9fb7167. Set JUDGE_READER=off for the demo-v2 behaviour.
DEFAULT_MODE = "claude"
QUESTION_WORDS = {"issuer_interest": "issuer interest", "structure_fit": "structure", "share_type_fit": "share type",
                  "price_fit": "price", "ticket_fit": "ticket", "readiness": "readiness"}

SYSTEM = """You help a rep on a trading desk for private-company shares. You read buyers' CRM notes carefully and
answer six fixed questions about each buyer for one sell indication. You never recommend an investment, and you do
not decide whether a buyer is suggested: code does that from your answers.

For every buyer and every question:
- pick exactly one of the question's options, spelled as given;
- state your confidence as one word: "high" (the notes state it outright), "medium" (the notes point to it but do
  not state it), or "low" (a guess);
- give the shortest quote, copied character for character from that buyer's notes (one note line or part of
  one, at least a few words), that supports your option. If the notes say nothing that bears on it, write
  "not stated". Never paraphrase inside a quote, and never quote the sell indication or the questions.
A newer note overrides an older one. A line marked REP FACT or REP CALL NOTE is the rep's own statement.

Answer with one JSON object only, no prose:
{"cases": [{"case_id": str, "answers": {"<question>": {"option": str, "confidence": "high|medium|low",
  "quote": str}}}]}
Every case appears once, with all six questions."""


def mode() -> str:
    value = (os.environ.get("JUDGE_READER") or DEFAULT_MODE).strip().lower()
    return value if value in ("off", "claude") else "off"


def enabled() -> bool:
    return mode() == "claude"


# ---------------------------------------------------------------------------
# the prompt and the call
# ---------------------------------------------------------------------------


def _buyer_record(buyer: BuyerAccount) -> dict:
    return {"segment": buyer.segment, "is_clarity_plus": buyer.is_clarity_plus,
            "ticket_min_usd": buyer.ticket_min_usd, "ticket_max_usd": buyer.ticket_max_usd,
            "watchlist": buyer.watchlist, "crm_notes": buyer.crm_notes}


def _questions(ind: SellIndication) -> dict:
    """Clef-flash's own six questions for this indication, with the same options (imported, not retyped)."""
    from app.system_one.clef import fit_questions  # noqa: PLC0415

    out = {}
    for q, spec in fit_questions(ind).items():
        item = {"question": spec["instructions"], "options": rr.OPTIONS[q]}
        if isinstance(spec.get("criteria"), dict):
            item["what_each_option_means"] = spec["criteria"]
        out[q] = item
    return out


def prompt(cases: list[tuple[str, SellIndication, BuyerAccount, date | None]]) -> str:
    """Cases grouped by sell indication; each indication carries the date Clef-flash measured it from."""
    from app.system_one.clef import indication_state  # noqa: PLC0415

    groups: dict[str, dict] = {}
    for case_id, ind, buyer, as_of in cases:
        g = groups.setdefault(ind.model_dump_json() + str(as_of), {"indication": indication_state(ind, as_of),
                                                      "questions": _questions(ind), "cases": []})
        g["cases"].append({"case_id": case_id, "buyer": _buyer_record(buyer)})
    parts = []
    for i, g in enumerate(groups.values(), start=1):
        parts.append(f"Sell indication {i}:\n" + json.dumps(g["indication"], indent=1)
                     + "\n\nThe six questions for this sell indication:\n" + json.dumps(g["questions"], indent=1)
                     + "\n\nBuyers to read for it:\n" + json.dumps(g["cases"], indent=1))
    return "\n\n".join(parts)


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    return json.loads(m.group(0))


async def _query(text: str) -> tuple[str, Any]:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, query  # noqa: PLC0415

    from app.agent.runner import model  # noqa: PLC0415

    options = ClaudeAgentOptions(system_prompt=SYSTEM, model=model(), tools=[], setting_sources=[], skills=[],
                                 strict_mcp_config=True, max_turns=2, max_budget_usd=READER_CONFIG.budget_usd,
                                 env={"ENABLE_TOOL_SEARCH": "false"})
    reply, result = "", None
    async for item in query(prompt=text, options=options):
        if isinstance(item, AssistantMessage):
            reply += "".join(b.text for b in item.content if isinstance(b, TextBlock))
        elif isinstance(item, ResultMessage):
            result = item
    return reply, result


async def call(cases: list[tuple[str, SellIndication, BuyerAccount, date | None]]
               ) -> tuple[dict[str, dict], dict, str | None, str]:
    """One reader call. Returns (replies by case id, usage, error or None, raw reply)."""
    began = time.monotonic()
    reply, result, error = "", None, None
    try:
        reply, result = await asyncio.wait_for(_query(prompt(cases)), READER_CONFIG.timeout_seconds)
    except asyncio.TimeoutError:
        error = f"the read took longer than {READER_CONFIG.timeout_seconds:.0f} seconds"
    except Exception as exc:  # noqa: BLE001 - any failure falls back to stage one
        logger.warning("reader call failed: %s: %s", type(exc).__name__, exc)
        error = "the read failed"
    replies: dict[str, dict] = {}
    if error is None:
        try:
            for c in _parse(reply).get("cases") or []:
                if isinstance(c, dict) and c.get("case_id"):
                    replies[str(c["case_id"])] = c.get("answers") or {}
        except (ValueError, json.JSONDecodeError, AttributeError):
            error = "the reply could not be read as JSON"
    used = (getattr(result, "usage", None) or {}) if result is not None else {}
    usage = {"calls": 1, "turns": int(getattr(result, "num_turns", 0) or 0) if result is not None else 0,
             "input_tokens": int(used.get("input_tokens") or 0) + int(used.get("cache_read_input_tokens") or 0)
             + int(used.get("cache_creation_input_tokens") or 0),
             "output_tokens": int(used.get("output_tokens") or 0),
             "cost_usd": round(float(getattr(result, "total_cost_usd", 0) or 0), 4) if result is not None else 0.0,
             "seconds": round(time.monotonic() - began, 2)}
    return replies, usage, error, reply


# ---------------------------------------------------------------------------
# the second stage on a run
# ---------------------------------------------------------------------------


async def second_stage(run: Any, items: dict[str, tuple[SellIndication, BuyerAccount]],
                       stage_one: dict[str, BuyerAnswers], *, as_of: date | dict[str, date] | None, where: str,
                       record: bool = True) -> dict[str, BuyerAnswers]:
    """Shortlist, read, check and merge. Returns the answers the rules should run on (stage one's when off).

    `items`: key -> (indication, buyer) for every item stage one judged; `stage_one`: key -> stage one's answers.
    `as_of`: the date Clef-flash measured readiness from (one date, or one per key for a buyer run).
    `where` names the step in the trail ("evaluate", "rep fact", "what-if", "buyer run").
    With `record=False` (a what-if's copy) no run event is added; usage and the audit row still are.
    """
    if not enabled() or not items or getattr(run, "system_two_mode", "agent") != "agent":
        # A scripted run (System Two scripted, no Claude) stays free of model calls on the Claude side.
        return stage_one
    evals = [(key, evaluate_buyer(ind, buyer, stage_one.get(key) or None, DEFAULT_CONFIG), buyer)
             for key, (ind, buyer) in items.items()]
    decisions = rr.shortlist(evals, DEFAULT_CONFIG, READER_CONFIG)
    read = rr.to_read(decisions)
    names = {key: buyer.account_name for key, (_ind, buyer) in items.items()}
    if record:
        if where == "buyer run":
            run.event("judge", f"After the filter, {len(read)} of {len(items)} judged sell indications go to Claude "
                      "for a careful read of this buyer's notes")
        else:
            run.event("judge", f"After the filter, {len(read)} of {len(items)} judged buyers go to Claude for a "
                      "careful read of their notes" + (f" ({where})" if where != "evaluate" else ""))
    if not read:
        _log(run, where, decisions, {}, {}, None, None, [])
        return stage_one
    cases = [(key, items[key][0], items[key][1], as_of.get(key) if isinstance(as_of, dict) else as_of)
             for key in read]
    replies, usage, error, raw = await call(cases)
    run.usage_reader.add(usage)
    if error:
        if record:
            run.event("judge", f"Claude could not read the notes ({error}); going on with Clef-flash's answers")
        _log(run, where, decisions, {}, {}, error, usage, [], raw)
        return stage_one
    notes = {key: items[key][1].crm_notes for key in read}
    merged, trail = rr.merge({k: stage_one[k] for k in read if k in stage_one}, replies, notes, READER_CONFIG)
    out = {k: dict(v) for k, v in stage_one.items()}
    out.update(merged)
    changed = []
    for key, rows in trail.items():
        for q, row in rows.items():
            before, after = stage_one.get(key, {}).get(q), out[key].get(q)
            if row["used"] and before is not None and after is not None and before.value != after.value:
                changed.append({"key": key, "name": names.get(key), "question": q, "from": before.value,
                                "to": after.value, "stated_confidence": after.stated_confidence,
                                "quote": after.quote})
    used = sum(1 for rows in trail.values() for r in rows.values() if r["used"])
    dropped = sum(1 for rows in trail.values() for r in rows.values() if "not found" in r.get("why", ""))
    if record:
        what = (f"this buyer's notes against {len(read)} sell indications" if where == "buyer run"
                else f"the notes of {len(read)} buyer{'' if len(read) == 1 else 's'}")
        run.event("judge", f"Claude read {what} after the filter: {used} answers checked "
                  f"against the notes and used, {dropped} dropped (quote not in the notes), {len(changed)} changed "
                  "from Clef-flash's")
        for c in changed:
            run.event("judge", f"{c['name']}: {QUESTION_WORDS[c['question']]} {_word(c['question'], c['from'])} → "
                      f"{_word(c['question'], c['to'])} "
                      f"(the reader's stated confidence: {c['stated_confidence']}; “{c['quote']}”)",
                      c["key"] if where != "buyer run" else None)
    _log(run, where, decisions, trail, replies, None, usage, changed)
    run.reader_reads.append({
        "where": where, "at": db.now(), "read": len(read), "of": len(items),
        "answers_used": used, "answers_dropped": dropped, "changed": changed, "usage": usage,
        # Per buyer read: stage one's answer beside the reader's, and whether the reader's was used and why.
        "buyers": {key: {"name": names.get(key), "why_read": decisions[key]["why"],
                         "answers": {q: {"used": row["used"], "why": row["why"], "reader": row["reader"],
                                         "stage_one": ({"value": row["stage_one"]["value"],
                                                        "probabilities": row["stage_one"]["probabilities"]}
                                                       if row["stage_one"] else None)}
                                     for q, row in rows.items()}}
                   for key, rows in trail.items()},
    })
    return out


def _word(question: str, value: Any) -> str:
    """An answer value in words: readiness levels by name, yes and no for the yes-or-no questions."""
    if question == "readiness":
        return rr.OPTIONS["readiness"][int(value)]
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).replace("_", " ")


def _log(run: Any, where: str, decisions: dict, trail: dict, replies: dict, error: str | None,
         usage: dict | None, changed: list, raw: str | None = None) -> None:
    db.append(run.run_id, "reader", {
        "where": where,
        "note": ("Claude read the notes of the shortlisted buyers after the filter. The stated confidence is the "
                 "reader's own word, not a probability; the rules map it to a weight (ReaderConfig). Each answer "
                 "used had its quote checked word for word; stage one's answer is kept beside it."),
        "shortlist": decisions, "trail": trail, "error": error, "usage": usage, "changed": changed,
        **({"raw_reply": raw} if raw and error else {}),
    }, actor="system_two")
