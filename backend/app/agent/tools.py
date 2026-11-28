"""The agent's in-process MCP tools, bound to one run (the Neuron director pattern).

Each tool is a thin wrapper over `operations.py`. There is no tool that changes a score, a status, a hard rule
or an approval, and no tool that sends anything.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.agent import buyer_direction, conversation, crm
from app.agent import operations as ops
from app.rules.questions import OPTIONS
from app.runs.providers import Provider
from app.runs.state import Run

logger = logging.getLogger(__name__)

SERVER = "matcher"
MAX_RESULT_CHARS = 40_000

NAMES = ("read_sell_indication", "evaluate_buyers", "read_buyer", "read_from_notes", "ask_rep", "record_rep_answer",
         "draft_introduction", "check_draft", "finish_run")
CHAT_NAMES = ("search_crm", "record_assumption")
# For a run from the rep's words, and for any run the rep has written to (docs/conversation-contract.md).
TALK_NAMES = ("explain_buyer", "record_rep_fact", "record_call_outcome", "what_if")
BUYER_NAMES = ("evaluate_indications",)  # chat runs only: the buyer direction


def qualified(name: str) -> str:
    return f"mcp__{SERVER}__{name}"


def names_for(run: Run | None = None) -> tuple[str, ...]:
    """The tools one run's agent gets. A run from the rep's words adds search_crm; full auto swaps ask_rep for
    record_assumption, so it cannot stop to ask."""
    if run is None or not (run.opening or run.messages):
        return NAMES
    if not run.opening:
        return (*NAMES, *TALK_NAMES)
    if run.mode == "auto":
        return ("search_crm", *(n for n in NAMES if n != "ask_rep"), "record_assumption", *TALK_NAMES, *BUYER_NAMES)
    return ("search_crm", *NAMES, *TALK_NAMES, *BUYER_NAMES)


def allowed(run: Run | None = None) -> list[str]:
    return [qualified(n) for n in names_for(run)]


def _text(value: Any) -> dict:
    body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    if len(body) > MAX_RESULT_CHARS:
        body = body[:MAX_RESULT_CHARS] + "\n[cut]"
    return {"content": [{"type": "text", "text": body}]}


EMPTY = {"type": "object", "properties": {}}

ASK = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array", "minItems": 1, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "use": {"type": "string", "description": "id of a rules-proposed question to ask as it is (or reworded with `text`)"},
                    "text": {"type": "string", "description": "the question in plain words"},
                    "kind": {"type": "string", "enum": ["terms", "buyer", "indication"],
                             "description": "terms: confirm the terms in the client's last email (runs from the rep's words only)"},
                    "account_id": {"type": "string", "description": "kind buyer: the buyer the question is about"},
                    "question": {"type": "string", "enum": sorted({*OPTIONS, "readiness", "ticket_fit"}),
                                 "description": "kind buyer: which of the buyer's answers the rep settles; code builds the options"},
                    "field": {"type": "string", "enum": sorted(ops.INDICATION_FIELDS),
                              "description": "kind indication: the unclear field of the sell indication"},
                    "options": {"type": "array", "items": {"type": "string"}, "maxItems": 3,
                                "description": "kind indication: two or three short answers"},
                    "changes": {"type": "string", "description": "kind indication: what each answer would change"},
                    "follow_up_of": {"type": "string", "description": "ask again, once, about an answered question whose free-text answer was unclear"},
                },
            },
        }
    },
    "required": ["questions"],
}

ANSWER = {
    "type": "object",
    "properties": {
        "question_id": {"type": "string"},
        "option": {"type": "string", "description": "one of that question's options, exactly"},
        "value": {"type": ["string", "number", "boolean"], "description": "indication questions: the value the rep stated"},
        "no_change": {"type": "string", "description": "only when the answer changes nothing: the reason. Leave out when you give option or value"},
        "field": {"type": "string", "enum": sorted(ops.INDICATION_FIELDS),
                  "description": "terms question only: the field the rep changed (one call per field)"},
    },
    "required": ["question_id"],
}

DRAFT = {
    "type": "object",
    "properties": {
        "account_id": {"type": "string"},
        "brief": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": {"type": "object", "properties": {
                "line": {"type": "string"},
                "quote": {"type": "string", "description": "words copied exactly from this buyer's CRM notes, or empty"},
            }, "required": ["line"]},
        },
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["account_id", "brief", "subject", "body"],
}

SEARCH = {"type": "object", "properties": {"query": {"type": "string", "description": "the client's name, or the issuer"}},
          "required": ["query"]}

ASSUME = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": list(crm.KINDS)},
        "would_have_asked": {"type": "string", "description": "the question interactive mode would have asked the rep"},
        "default": {"type": "string", "description": "the safe default you take, in one plain sentence"},
        "why": {"type": "string", "description": "the facts behind the doubt, with their source"},
        "field": {"type": "string", "description": "kind indication: the unclear field"},
        "account_id": {"type": "string", "description": "kind buyer: the buyer"},
        "question": {"type": "string", "description": "kind buyer: the question key the doubt is about"},
    },
    "required": ["kind", "would_have_asked", "default"],
}

READING = {
    "type": "object",
    "properties": {
        "account_id": {"type": "string"},
        "question": {"type": "string", "enum": sorted(ops.READABLE),
                     "description": "which of the buyer's answers the note settles"},
        "option": {"type": "string", "description": "the answer the note states, exactly one of that question's "
                   "options: " + "; ".join(f"{q}: {', '.join(o)}" for q, o in sorted(ops.READABLE.items()))},
        "quote": {"type": "string", "description": "the words in this buyer's CRM notes that state the fact, "
                  "copied exactly (checked in code)"},
    },
    "required": ["account_id", "question", "option", "quote"],
}

FACT = {
    "type": "object",
    "properties": {
        "account_id": {"type": "string", "description": "the buyer the fact is about"},
        "text": {"type": "string", "description": "the rep's own words stating the fact, copied exactly from the rep's "
                 "message (checked in code)"},
    },
    "required": ["account_id", "text"],
}

OUTCOME = {
    "type": "object",
    "properties": {
        "account_id": {"type": "string"},
        "outcome": {"type": "string", "enum": list(conversation.OUTCOMES)},
        "amount_usd": {"type": "number", "description": "wants_amount: the US$ amount the rep stated"},
        "note": {"type": "string", "description": "the rep's own words about this buyer's call, copied exactly from "
                 "the rep's message (checked in code); written to the buyer's CRM record"},
    },
    "required": ["account_id", "outcome", "note"],
}

WHAT_IF = {
    "type": "object",
    "properties": {
        "field": {"type": "string", "enum": sorted(conversation.WHAT_IF_FIELDS)},
        "value": {"type": ["string", "number", "boolean"], "description": "the new value to try"},
        "asked": {"type": "string", "description": "the rep's question, in their words"},
    },
    "required": ["field", "value"],
}

ACCOUNT = {"type": "object", "properties": {"account_id": {"type": "string"}}, "required": ["account_id"]}
FINISH = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}


class Holder:
    """What the tools tell the runner: a fatal refusal ends the run."""

    def __init__(self) -> None:
        self.fatal: str | None = None


def server(run: Run, provider: Provider, holder: Holder, judge_model: str | None = None):
    from claude_agent_sdk import create_sdk_mcp_server, tool  # noqa: PLC0415

    def wrap(name: str, description: str, schema: dict, act):
        @tool(name, description, schema)
        async def handler(args: dict) -> dict:
            try:
                result = await act(args or {})
            except Exception as error:  # a tool failure is reported to the agent, not raised
                logger.warning("tool %s failed on %s", name, run.run_id, exc_info=True)
                result = ops.refuse("That tool failed on our side. Do not retry the same call; tell the rep plainly "
                                    "what you could not do.")
            if result.get("fatal"):
                holder.fatal = result["why"]
            return _text(result)
        return handler

    async def read(_a):
        return await ops.read_sell_indication(run, provider)

    async def evaluate(_a):
        if run.direction == "buyer":
            return await buyer_direction.evaluate_indications(run, provider)
        return await ops.evaluate_buyers(run, provider, judge_model)

    async def indications(_a):
        return await buyer_direction.evaluate_indications(run, provider)

    async def buyer(a):
        return ops.read_buyer(run, str(a.get("account_id") or ""))

    async def reading(a):
        if run.direction == "buyer":
            return buyer_direction.read_from_notes(run, str(a.get("account_id") or ""), str(a.get("question") or ""),
                                                   str(a.get("option") or ""), str(a.get("quote") or ""))
        return ops.read_from_notes(run, str(a.get("account_id") or ""), str(a.get("question") or ""),
                                   str(a.get("option") or ""), str(a.get("quote") or ""))

    async def ask(a):
        return await ops.ask_rep(run, list(a.get("questions") or []))

    async def answer(a):
        return await ops.record_rep_answer(run, str(a.get("question_id") or ""), a.get("option"), a.get("value"),
                                           a.get("no_change"), a.get("field"))

    async def draft(a):
        if run.direction == "buyer":
            return await buyer_direction.draft(run, str(a.get("account_id") or ""), list(a.get("brief") or []),
                                               str(a.get("subject") or ""), str(a.get("body") or ""))
        return await ops.draft_introduction(run, str(a.get("account_id") or ""), list(a.get("brief") or []),
                                            str(a.get("subject") or ""), str(a.get("body") or ""))

    async def check(a):
        if run.direction == "buyer":
            return await buyer_direction.check(run, provider, str(a.get("account_id") or ""))
        return await ops.check_draft(run, provider, str(a.get("account_id") or ""))

    async def finish(a):
        return await ops.finish_run(run, str(a.get("summary") or ""))

    async def search(a):
        return crm.search_crm(run, str(a.get("query") or ""))

    async def assume(a):
        return crm.record_assumption(run, a)

    async def explain(a):
        key = str(a.get("account_id") or "")
        if run.direction == "buyer" and key.startswith("SI-"):
            return buyer_direction.explain(run, key)
        return conversation.explain_buyer(run, key)

    async def fact(a):
        return await conversation.record_rep_fact(run, provider, str(a.get("account_id") or ""),
                                                  str(a.get("text") or ""))

    async def outcome(a):
        return conversation.record_call_outcome(run, str(a.get("account_id") or ""), str(a.get("outcome") or ""),
                                                str(a.get("note") or ""), a.get("amount_usd"))

    async def whatif(a):
        return await conversation.what_if(run, provider, str(a.get("field") or ""), a.get("value"),
                                          str(a.get("asked") or ""))

    wanted = set(names_for(run))
    every = [
        wrap("search_crm", "Find the client in the CRM by name or issuer. Returns their profile, last email (the "
             "seller's message for this sell indication), past sales on Clarity and contact history. SYNTHETIC "
             "data.", SEARCH, search),
        wrap("record_assumption", "Full auto only: record a question you would have asked the rep and the safe "
             "default you take instead. Changes nothing; the rep confirms or changes it later.", ASSUME, assume),
        wrap("read_sell_indication", "Read the seller's message into the sell indication's fields, each with its "
             "confidence and the span it came from. Call first.", EMPTY, read),
        wrap("evaluate_buyers", "Judge every buyer against the sell indication (a model), then apply the hard rules, "
             "score and split (code). Returns statuses, scores, reasons, the notes of suggested and needs-a-look "
             "buyers, and the rules' proposed questions. Call again after the rep answers.", EMPTY, evaluate),
        wrap("read_buyer", "One buyer's whole record: contact, eligibility, ticket range, watchlist, CRM notes, and "
             "its evaluation.", ACCOUNT, buyer),
        wrap("read_from_notes", "Settle one open doubt yourself when the buyer's CRM note states the fact outright "
             "(for example \"under $280 only\" against a US$310 price). Give the option and the exact words; code "
             "checks they are in the notes and records it as your reading, not the rep's answer. Not for a note "
             "that is silent, vague or contradicts itself.", READING, reading),
        wrap("ask_rep", "Put up to three questions to the rep, then end your turn. Use a proposed question (`use`), "
             "add a buyer question (account_id + question), or ask about an unclear indication field.", ASK, ask),
        wrap("record_rep_answer", "Map a free-text rep answer to a typed change. Give exactly one of: `option` (one of "
             "the question's options), `value` (an indication question), or `no_change` with the reason.", ANSWER, answer),
        wrap("draft_introduction", "Write the three-line brief and the introduction email for one suggested or "
             "needs-a-look buyer. Quotes are checked against the notes in code.", DRAFT, draft),
        wrap("check_draft", "Check one draft for advice, projections, seller identity, the terms and the required "
             "lines.", ACCOUNT, check),
        wrap("explain_buyer", "Why one buyer stands where it does, from the trail: status, score parts, rule reasons, "
             "the model's answers, the notes that bear, rep facts and the call outcome. No model call. Use it to "
             "answer \"why is X (not) on the list\".", ACCOUNT, explain),
        wrap("record_rep_fact", "Record a fact the rep stated about a buyer, in the rep's exact words. Code logs it as "
             "the rep's statement, adds it to what the judge reads for that buyer, judges that one buyer again and "
             "re-runs the rules. Returns what changed.", FACT, fact),
        wrap("record_call_outcome", "Record what happened on the rep's call with one buyer: passed, interested, or "
             "wants an amount. Code takes a buyer who passed out of the split, re-plans the split around stated "
             "amounts, marks drafts that are now out of date, and writes the note to the buyer's CRM record. One call "
             "per buyer.", OUTCOME, outcome),
        wrap("what_if", "Try a changed term (price per share, quantity, piece minimum, partial fills, share type, "
             "structure, expiry) on a copy of the sell indication: every buyer is judged and ruled again on the "
             "copy. Returns who moves and how the split changes. The real sell indication is never changed.",
             WHAT_IF, whatif),
        wrap("evaluate_indications", "A run that starts from a buyer: judge that buyer against every open sell "
             "indication (the same six questions, a model) and rule on each (the same rules in code; hard rules per "
             "indication). Returns each indication's status, score, reasons and the piece this buyer could take. "
             "In a buyer run, every tool's account_id is the indication_id (SI-…).", EMPTY, indications),
        wrap("finish_run", "End the run with a short summary for the rep. Refused until every needed draft is "
             "written and checked.", FINISH, finish),
    ]
    return create_sdk_mcp_server(name=SERVER, version="1.0.0",
                                 tools=[t for t in every if t.name in wanted])
