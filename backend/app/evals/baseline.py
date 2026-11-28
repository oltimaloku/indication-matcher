"""The Pure-Claude baseline: one Claude call per scenario replaces Clairic, Clef and the rules.

Claude gets the seller's message, the facts the rep adds (qualified purchasers only, the exclusion list, today's
date), the same hard rules and routing definitions in words, and all 30 buyer records. It returns the indication's
fields and a status for every buyer. Same model as System Two, through the same Agent SDK, no tools. There are no
rep questions and no drafts, so the two stages are the same state and the draft measures do not apply.
The output is saved in the same raw-run shape, so `measures.score_run` scores it unchanged.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from app.agent.runner import model
from app.evals.common import config_hash, git_head, tree_dirty
from app.rules.config import DEFAULT_CONFIG
from app.rules.data import load_buyers, load_scenarios

SYSTEM = """You help a rep on a trading desk for private-company shares. Given one sell indication and a list of
institutional buyers with their CRM notes, decide each buyer's status. Never recommend an investment.

Hard rules (status "excluded"):
- the total value (shares x price per share) must be at least US$25,000;
- a non-accredited buyer is excluded; when the indication is limited to qualified purchasers, every buyer who is
  not a qualified purchaser is excluded;
- a buyer on the indication's exclusion list is excluded;
- a Canadian buyer who is not a permitted client is NOT excluded: give it the flag "needs_suitability_check".

Statuses for the others:
- "suggested": the buyer fits on issuer interest, structure (direct or fund), share type (and cashless exercise
  when the seller needs it), price, ticket size (the seller's smallest piece must fit the buyer's size for this
  issuer), and is ready to buy before the indication expires (not paused, not a stale mandate over 12 months old).
  Rank suggested buyers, best first.
- "needs_look": a large buyer (ClarityPlus, or a top ticket of US$500,000 or more) with some interest in the
  issuer, where a fact the notes do not settle would decide whether it fits, or it is paused. State the doubt.
- "not_a_fit": everyone else.
A newer note overrides an older one.

Answer with one JSON object only, no prose:
{"indication": {"issuer": str, "pps": number, "quantity": number, "share_type": "common|preferred|vested_options|rsu",
  "transaction_type": "direct|fund", "needs_cashless_exercise": bool|null, "partial_fill_allowed": bool|null,
  "min_partial_usd": number|null, "expiry_date": "YYYY-MM-DD"|null},
 "buyers": [{"account_id": str, "status": "suggested|needs_look|not_a_fit|excluded", "rank": int|null,
  "flags": [str], "reason": str}]}
Every buyer appears exactly once."""


# The same prompt with today's rules (worker T, round 4): the ticket rule (worker L, round 2) and the open-doubt
# rule (worker L, round 2) were added to the system after round 1's baseline was run. Written once from the rules
# in code (app/rules/routing.py, app/rules/doubts.py) and not tuned. The old SYSTEM above is kept unchanged so
# round 1's baseline still reproduces.
TODAY_RULES = """
Two more rules, applied before the statuses above:
- Ticket size from the record: if the buyer's top ticket (ticket_max_usd) is below the smallest piece they could
  take, the buyer is "not_a_fit". The smallest piece is the seller's piece minimum when partial fills are allowed
  (at least US$25,000), and the whole indication when they are not.
- An open doubt is never suggested: a buyer who would be "suggested" but where a fact the notes do not settle
  (interest, structure, share type or price) would change whether it fits goes to "needs_look", with the doubt as
  its reason. This applies to every buyer, not only large ones."""
SYSTEM_TODAY = SYSTEM.replace("A newer note overrides an older one.", "A newer note overrides an older one."
                              + TODAY_RULES, 1)
assert SYSTEM_TODAY != SYSTEM


def _prompt(scenario) -> str:
    ind = scenario.indication
    buyers = [b.model_dump(mode="json") for b in load_buyers()]
    extra = [f"Today is {scenario.as_of}."]
    if ind.requires_qualified_purchaser:
        extra.append("This indication is limited to qualified purchasers.")
    if ind.excluded_account_ids:
        extra.append("Exclusion list: " + ", ".join(ind.excluded_account_ids) + ".")
    return (f"Seller's message:\n<message>\n{scenario.raw_message}\n</message>\n\n" + " ".join(extra)
            + "\n\nBuyers:\n" + json.dumps(buyers, indent=0))


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    return json.loads(m.group(0))


async def run_scenario(scenario_id: str, rules: str = "round1") -> dict:
    """`rules="round1"` is H's baseline as run in round 1; `rules="today"` adds today's ticket and open-doubt rules."""
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, query  # noqa: PLC0415

    scenario = load_scenarios()[scenario_id]
    names = {b.account_id: b for b in load_buyers()}
    options = ClaudeAgentOptions(system_prompt=SYSTEM_TODAY if rules == "today" else SYSTEM, model=model(), tools=[], setting_sources=[], skills=[],
                                 strict_mcp_config=True, max_turns=2, max_budget_usd=1.0,
                                 env={"ENABLE_TOOL_SEARCH": "false"})
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    began = time.monotonic()
    text, result = "", None
    async for item in query(prompt=_prompt(scenario), options=options):
        if isinstance(item, AssistantMessage):
            text += "".join(b.text for b in item.content if isinstance(b, TextBlock))
        elif isinstance(item, ResultMessage):
            result = item
    seconds = time.monotonic() - began
    error = None
    try:
        out = _parse(text)
    except (ValueError, json.JSONDecodeError) as exc:
        out, error = {"indication": {}, "buyers": []}, f"unparseable reply: {exc}"
    buyers = []
    for b in out.get("buyers") or []:
        acc = names.get(b.get("account_id"))
        if acc is None:
            continue
        buyers.append({"account_id": acc.account_id, "account_name": acc.account_name, "status": b.get("status"),
                       "rank": b.get("rank"), "score": None, "flags": b.get("flags") or [],
                       "reasons": [b.get("reason") or ""], "answers": {}})
    used = (result.usage or {}) if result else {}
    usage = {"system_one": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "seconds": 0.0, "turns": 0},
             "system_two": {"calls": 1, "turns": int(result.num_turns or 0) if result else 0,
                            "input_tokens": int(used.get("input_tokens") or 0) + int(used.get("cache_read_input_tokens") or 0)
                            + int(used.get("cache_creation_input_tokens") or 0),
                            "output_tokens": int(used.get("output_tokens") or 0),
                            "cost_usd": round(float(result.total_cost_usd or 0), 4) if result else 0.0,
                            "seconds": round(seconds, 1)}}
    indication = {k: {"value": v, "confidence": None, "span": None} for k, v in (out.get("indication") or {}).items()}
    state = {"status": "failed" if error else "done", "error": error, "indication": indication, "buyers": buyers,
             "questions": [], "drafts": {}, "usage": usage}
    return {
        "meta": {"scenario_id": scenario_id, "split": scenario.split,
                 "system": "baseline" if rules == "round1" else "baseline_today", "rules": rules,
                 **({"round": 4} if rules == "today" else {}),
                 "modes": {"system_one": "none", "system_two": "one Claude call"}, "git_head": git_head(),
                 "tree_dirty": tree_dirty(), "config_hash": config_hash(),
                 "config": DEFAULT_CONFIG.model_dump(mode="json"), "started_at": started_at,
                 "wall_seconds": round(seconds, 2), "working_seconds": round(seconds, 2),
                 "working_seconds_before": round(seconds, 2), "rounds": 0, "raw_reply": text},
        "before": state, "after": state, "rep": [], "audit": [], "system_one_calls": [],
    }
