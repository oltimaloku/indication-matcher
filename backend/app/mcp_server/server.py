"""The Sell Indication Matcher as an MCP server: a thin client of the matcher's HTTP API, run over stdio.

    uv run --directory backend python -m app.mcp_server

It adds no logic. The agent, the judging and the rules stay behind the API (docs/conversation-contract.md).
There is no approve tool on purpose: approving a draft stays a human act in the interface.
"""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from app.mcp_server import api, text

logging.getLogger("httpx").setLevel(logging.WARNING)

INSTRUCTIONS = (
    "Tools for a Clarity rep's assistant over the Sell Indication Matcher (synthetic data). Start a run from the "
    "rep's words, show suggested buyers with their reasons and every doubt, answer the run's questions only with "
    "the rep's own answers, and never advise on an investment. Nothing is sent to anyone; the rep approves drafts "
    "in the interface."
)

mcp = MCPServer("sell-indication-matcher", instructions=INSTRUCTIONS, version="0.1.0")

Mode = Annotated[Literal["auto", "interactive"], Field(
    description="auto: the run never stops to ask; it records each question it would have asked and the safe default "
                "it took. interactive: the run may stop with questions for the rep (answer with answer_question).")]
RunId = Annotated[str, Field(description="The run id, for example run-3b19f80f5b (from a start tool or list_runs).")]


async def _start(request: str, mode: str) -> str:
    started = await api.call("POST", "/runs", json={"opening": request, "mode": mode})
    st, stopped = await api.wait(started["run_id"])
    return text.result(st, stopped)


@mcp.tool()
async def find_buyers_for_seller(
    request: Annotated[str, Field(description="The rep's own words about a client who wants to sell, e.g. "
                                              "'Elena Varga wants to sell some of her OpenAI shares'.")],
    mode: Mode = "auto",
) -> str:
    """Start a run for a client who wants to sell. The agent finds the client in the mock CRM, reads their sell
    indication, judges every synthetic buyer, applies the rules, and drafts checked introductions. Waits for the
    run to stop (about one to three minutes) and returns the sell indication as read, suggested buyers with score,
    reasons and piece, buyers needing a human look with the doubt, the split, open questions or assumptions, and
    the run id."""
    return await _start(request, mode)


@mcp.tool()
async def find_sell_indications_for_buyer(
    request: Annotated[str, Field(description="The rep's own words about a buyer firm, e.g. 'Halvard Peak has $2M "
                                              "for AI names. What do we have for them?'.")],
    mode: Mode = "auto",
) -> str:
    """Start a run from a buyer: the same judging and rules, run across the open sell indications. Waits for the
    run to stop and returns the indications that fit with score and the piece this buyer could take, those needing
    a human look with the doubt, open questions or assumptions, and the run id."""
    return await _start(request, mode)


@mcp.tool()
async def ask_about_run(
    run_id: RunId,
    message: Annotated[str, Field(description="The rep's message, in their words: a what-if ('What if she drops to "
                                              "$290 a share?'), 'why isn't X on the list', a fact a buyer stated, or "
                                              "a call outcome ('Halvard passed, too rich').")],
) -> str:
    """Send the rep's message to a stopped run (asking or done; a done run reopens). Waits, then returns the
    agent's reply and what changed: a what-if entry (on a copy; the real terms never change), a re-judged buyer,
    a recorded call outcome (written to the local CRM overlay), status changes and the new split. Pass only what
    the rep said; a call outcome or a fact must be the rep's own words."""
    before = await api.run(run_id)
    await api.call("POST", f"/runs/{run_id}/messages", json={"text": message, "rep": api.REP})
    after, stopped = await api.wait(run_id)
    return text.changes(before, after, stopped)


@mcp.tool()
async def answer_question(
    run_id: RunId,
    question_id: Annotated[str, Field(description="The open question's id, e.g. Q-TERMS (from the run's result).")],
    answer: Annotated[str, Field(description="The rep's answer: one of the question's options, or the rep's own "
                                             "words. Never answer for the rep.")],
) -> str:
    """Answer one open question in an interactive run with the rep's answer. When no question is left open the run
    continues; this waits for it to stop and returns the result."""
    out = await api.call("POST", f"/runs/{run_id}/answers",
                         json={"question_id": question_id, "answer": answer, "rep": api.REP})
    if out.get("open_questions"):
        return text.result(await api.run(run_id), True)
    st, stopped = await api.wait(run_id)
    return text.result(st, stopped)


@mcp.tool()
async def get_report(run_id: RunId) -> str:
    """The run as it stands: the sell indication (or buyer), suggested and needs-a-look buyers, the split, open
    questions, assumptions, drafts and their checks, what-ifs, rep facts, call outcomes and the summary."""
    return text.report(await api.run(run_id))


@mcp.tool()
async def get_draft(
    run_id: RunId,
    account_id: Annotated[str, Field(description="The buyer's account id (SF-ACC-…), or in a buyer run the sell "
                                                 "indication id (SI-…).")],
) -> str:
    """One draft introduction: the three-line brief for the rep, the subject and body, and each check (no advice, no
    projection, seller not named, terms match, required lines). Drafts are never sent; the rep approves them in
    the interface."""
    st = await api.run(run_id)
    d = (st.get("drafts") or {}).get(account_id)
    if d is None:
        raise api.fail(f"No draft for {account_id} in {run_id}. Drafts: {', '.join(st.get('drafts') or {}) or 'none'}.")
    return text.draft(account_id, d)


@mcp.tool()
async def list_runs() -> str:
    """Every stored run, newest first: direction, client or buyer, issuer, status and counts. Use a run id with
    get_report or ask_about_run to come back to it."""
    return text.runs((await api.call("GET", "/runs"))["runs"])
