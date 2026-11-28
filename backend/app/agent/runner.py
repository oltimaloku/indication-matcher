"""Runs Claude through the Claude Agent SDK on one segment of a run.

Each segment is a fresh `query()` whose prompt is built from the run's state, so the run never depends on the
SDK session surviving while the rep thinks. Claude sees only this module's tools: built-ins are switched off
(`tools=[]`), no settings, skills or CLAUDE.md are loaded, and the turn count and budget are capped.

Authentication is whatever the SDK finds: `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` in the environment
(loaded from `.env`), otherwise this machine's Claude Code login. No token is read or printed here.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from app import db
from app.agent import tools
from app.runs.providers import Provider
from app.runs.state import Run

PROMPT_PATH = Path(__file__).with_name("prompt.md")
# Added only for a run that starts from the rep's own words, so scenario and message runs (and H's eval) keep
# the prompt they were measured with.
CHAT_PROMPT_PATH = Path(__file__).with_name("prompt_chat.md")
# Added for a run from the rep's words, and for any run the rep has written to: messages, rep facts, call
# outcomes and what-ifs. Scenario runs with no message keep the measured prompt.
TALK_PROMPT_PATH = Path(__file__).with_name("prompt_talk.md")
MODE_WORDS = {"interactive": "interactive", "auto": "full auto"}
DEFAULT_MODEL = "claude-sonnet-5-5"


def model() -> str:
    return os.environ.get("SYSTEM_TWO_MODEL", DEFAULT_MODEL)


def max_turns() -> int:
    return int(os.environ.get("SYSTEM_TWO_MAX_TURNS", "40"))


def budget_usd() -> float:
    return float(os.environ.get("SYSTEM_TWO_BUDGET_USD", "1.50"))


def system_prompt(run: Run | None = None) -> str:
    base = PROMPT_PATH.read_text()
    if run is not None and run.opening:
        base += "\n" + CHAT_PROMPT_PATH.read_text()
    if run is not None and (run.opening or run.messages):
        base += "\n" + TALK_PROMPT_PATH.read_text()
    return base


def _digest(run: Run) -> str:
    """Where the run stands, in a few lines, so a reply to the rep can start without a tool call."""
    lines = [f"Direction: {run.direction}. Status before this message: "
             + ("report done" if run.summary and not run.open_questions() else run.status) + "."]
    if run.client:
        lines.append(f"Client: {run.client['name']} ({run.client['id']}).")
    if run.buyer_record:
        lines.append(f"Buyer: {run.buyer_record['account_name']} ({run.buyer_record['account_id']}).")
    ind = run.indication
    if ind is not None and run.direction == "seller":
        lines.append(f"Sell indication: {ind.issuer}, {ind.quantity:,} {ind.share_type} at US${ind.pps:,.2f} "
                     f"({ind.transaction_type}), partial fills {'allowed' if ind.partial_fill_allowed else 'not allowed'}"
                     + (f", piece minimum US${ind.min_partial_usd:,.0f}" if ind.min_partial_usd else "") + ".")
    passed = run.passed()
    for status in ("suggested", "needs_look"):
        names = [f"{e.account_name} ({e.account_id}"
                 + (f", US${e.allocation_usd:,.0f}" if e.allocation_usd else "")
                 + (", passed" if e.account_id in passed else "") + ")"
                 for e in run.evaluations if e.status == status]
        if names:
            lines.append(f"{status}: " + "; ".join(names))
    for i in run.open_indications:
        if i["status"] in ("suggested", "needs_look"):
            lines.append(f"{i['status']}: {i['issuer']} ({i['indication_id']}, score {i['score']})")
    if run.open_questions():
        lines.append("Open questions: " + "; ".join(f"{q.id}: {q.text}" for q in run.open_questions()))
    if run.outcomes:
        lines.append("Call outcomes: " + "; ".join(f"{o['account_name']} {o['outcome']}" for o in run.outcomes))
    return "\n".join(lines)


def segment_prompt(run: Run, kind: str, payload: dict) -> str:
    if kind == "start" and run.opening:
        return (f"A new conversation (run {run.run_id}). Mode: {MODE_WORDS[run.mode]}.\n\n"
                f"The rep wrote:\n\n<rep>\n{run.opening}\n</rep>\n\n"
                "Find who this is about with search_crm (a client who wants to sell, or a buyer firm), then work through the steps for this mode.")
    if kind == "start":
        if run.structured is not None:
            source = "The rep typed the sell indication into a form; there is no seller message."
        else:
            source = f"The seller's message, as the rep pasted it:\n\n<message>\n{run.message}\n</message>"
        extras = []
        if run.extras.get("requires_qualified_purchaser"):
            extras.append("limited to qualified purchasers")
        if run.extras.get("excluded_account_ids"):
            extras.append("exclusion list: " + ", ".join(run.extras["excluded_account_ids"]))
        known = f"\n\nAlso known for this sell indication (from the rep): {'; '.join(extras)}." if extras else ""
        return (f"A new sell indication (run {run.run_id}). {source}{known}\n\n"
                "Work through it with your tools.")
    if kind == "answers":
        lines = []
        for q in run.questions:
            if q.answer is None:
                continue
            meta = run.question_meta.get(q.id, {})
            if meta.get("mapped_to"):
                lines.append(f"- {q.id} ({q.text}) → the rep chose “{q.answer}”; applied, and the rules re-ran.")
            elif not any(run.question_meta.get(x.id, {}).get("follow_up_of") == q.id for x in run.questions):
                lines.append(f"- {q.id} ({q.text}) → the rep wrote, in their own words: “{q.answer}”. "
                             "Map it with record_rep_answer, or ask once more with follow_up_of.")
        if run.opening:
            return ("The rep answered:\n" + "\n".join(lines) +
                    "\n\nMap any answer in the rep's own words first. Then go on to the next step for "
                    "interactive mode: say in one sentence what the answer changed, and ask the next step's "
                    "question if it has one, or carry on (evaluate_buyers after any change to the terms).")
        return ("The rep answered:\n" + "\n".join(lines) +
                "\n\nCall evaluate_buyers to see where every buyer stands now, then carry on: draft, check, finish.")
    if kind == "message":
        msg = next((m for m in run.messages if m["id"] == payload.get("message_id")), run.messages[-1])
        return (f"The rep wrote to you (message {msg['id']}):\n\n<rep>\n{msg['text']}\n</rep>\n\n"
                f"Where the run stands:\n{_digest(run)}\n\n"
                "Read the message and decide what it asks for (see \"When the rep writes to you\"). Act with your "
                "tools, then reply to the rep in one to three short sentences and end your turn.")
    from app.runs.engine import _incomplete  # noqa: PLC0415

    return (f"You stopped before the run was finished. {_incomplete(run)}. "
            "Finish the job now: draft and check what is missing, then call finish_run.")


async def drive(run: Run, provider: Provider, kind: str, payload: dict) -> None:
    from claude_agent_sdk import (  # noqa: PLC0415
        AssistantMessage,
        ClaudeAgentOptions,
        ResultMessage,
        TextBlock,
        query,
    )

    holder = tools.Holder()
    options = ClaudeAgentOptions(
        system_prompt=system_prompt(run),
        model=model(),
        tools=[],  # no built-in tool at all
        allowed_tools=tools.allowed(run),
        disallowed_tools=["Read", "Glob", "Grep", "Write", "Edit", "Skill", "Bash", "NotebookEdit", "Task",
                          "WebSearch", "WebFetch"],
        mcp_servers={tools.SERVER: tools.server(run, provider, holder)},
        strict_mcp_config=True,
        setting_sources=[],
        skills=[],
        max_turns=max_turns(),
        max_budget_usd=budget_usd(),
        env={"ENABLE_TOOL_SEARCH": "false"},
    )
    began = time.monotonic()
    run.event("agent", f"System Two ({model()}) is working" + {"start": "", "answers": " on the rep's answers",
                                                                 "nudge": " to finish",
                                                                 "message": " on the rep's message"}.get(kind, ""))
    replying = kind == "message" or (kind == "nudge" and bool(run.messages) and run.reopened > 0)
    result: ResultMessage | None = None
    async for item in query(prompt=segment_prompt(run, kind, payload), options=options):
        if isinstance(item, AssistantMessage):
            said = "".join(b.text for b in item.content if isinstance(b, TextBlock)).strip()
            if said:
                run.event("agent", said)
                if replying:
                    run.say("agent", said)
                    db.append(run.run_id, "agent_message", {"text": said, "reply_to": run.replying_to},
                              actor="system_two")
        elif isinstance(item, ResultMessage):
            result = item
        if holder.fatal:
            break
    used = (result.usage or {}) if result else {}
    run.usage_two.add({
        "calls": 1,
        "input_tokens": int(used.get("input_tokens") or 0) + int(used.get("cache_read_input_tokens") or 0)
        + int(used.get("cache_creation_input_tokens") or 0),
        "output_tokens": int(used.get("output_tokens") or 0),
        "cost_usd": float(result.total_cost_usd or 0) if result else 0.0,
        "seconds": time.monotonic() - began,
        "turns": int(result.num_turns or 0) if result else 0,
    })
    from app.runs.engine import PlainStop  # noqa: PLC0415

    if holder.fatal:
        raise PlainStop(holder.fatal)
    if result is not None and result.is_error:
        raise RuntimeError(f"The agent ended with {result.subtype}"
                           + (f" after {result.num_turns} turns" if result.num_turns else ""))
