"""The chat-first run's two extra tools: `search_crm` (a mock CRM) and `record_assumption` (full auto).

The CRM is `backend/data/crm.json`: SYNTHETIC clients, each tied to one scenario whose seller message is the
client's last email. Finding a client sets the run's seller message, scenario and scenario facts in code, so the
agent never retypes the email and `read_sell_indication` reads exactly the scenario's message.

The search goes through `app.crm_source`: the local files (`CRM_SOURCE=file`, the default) or the mock CRM's MCP
server (`CRM_SOURCE=mcp`), which answers from the same files.

`record_assumption` is full auto's stand-in for `ask_rep`: it records the question the agent would have asked
and the safe default it took. It changes nothing: no field, no answer, no status. A buyer assumption carries the
buyer's status and score as code has them, not as the agent says.
"""

from __future__ import annotations

import json
import logging
from functools import cache
from pathlib import Path
from typing import Any

from app import db
from app.agent.operations import refuse
from app.models import BuyerAccount
from app.rules.data import load_scenarios
from app.runs.state import Run

CRM_PATH = Path(__file__).resolve().parents[2] / "data" / "crm.json"
MAX_MISSES = 3
KINDS = ("terms", "indication", "buyer")
logger = logging.getLogger(__name__)


@cache
def load_crm() -> dict:
    return json.loads(CRM_PATH.read_text())


def find_client(text: str) -> dict | None:
    """A client whose full name, first or last name, or issuer appears in `text` (in that order of preference)."""
    t = " ".join((text or "").lower().split())
    if not t:
        return None
    clients = load_crm()["clients"]
    tests = (
        lambda c: c["name"].lower() in t,
        lambda c: any(part.lower() in t.split() for part in c["name"].split()),
        lambda c: c["issuer"].lower() in t,
    )
    for test in tests:
        hit = next((c for c in clients if test(c)), None)
        if hit:
            return hit
    return None


def client_record(client: dict) -> dict:
    """The client as the API and the agent see it: the CRM record plus the last email's text."""
    scenario = load_scenarios()[client["scenario_id"]]
    return {**client, "synthetic": True,
            "last_email": {"date": client["last_email_date"], "from": client["name"], "text": scenario.raw_message}}


def search_crm(run: Run, query: str) -> dict:
    """Finds a client who wants to sell (the seller direction) or a buyer firm (the buyer direction)."""
    from app.agent import buyer_direction  # noqa: PLC0415

    if run.client is not None:
        return {"ok": True, "already_found": True, "client": run.client}
    if run.buyer_record is not None:
        return {"ok": True, "already_found": True, "direction": "buyer", "buyer": run.buyer_record}
    if not run.opening:
        return refuse("This run started from a seller message; there is no client to look up.")
    from app.crm_source import source  # noqa: PLC0415

    src = source()
    try:
        found = src.search(query)
    except Exception:  # noqa: BLE001
        logger.exception("CRM search failed (source %s)", src.name)
        return refuse("The CRM could not be reached just now. Tell the rep in one sentence, and end your turn.")
    if found["kind"] == "buyer":
        return buyer_direction.start(run, BuyerAccount(**found["buyer"]), query)
    if found["kind"] is None:
        run.crm_misses += 1
        run.event("read", f"Searched the CRM for “{query}”: no client found")
        if run.crm_misses >= MAX_MISSES:
            return refuse(f"Nothing in the CRM matches after {MAX_MISSES} searches. Stop searching. Tell the rep in "
                          "two short sentences that you could not find who they mean, and what you can do: look up a "
                          "client who wants to sell, or a buyer firm, by name. Then end your turn.")
        return refuse(f"No client matches “{query}”. The CRM searches client names and issuers; try the full "
                      "name or the issuer from the rep's words.")
    record = found["client"]
    client = record
    scenario = load_scenarios()[client["scenario_id"]]  # the scenario's facts, set in code
    ind = scenario.indication
    run.client = record
    run.scenario = scenario
    run.message = record["last_email"]["text"]  # the client's last email, as the CRM returned it
    run.extras = {"requires_qualified_purchaser": ind.requires_qualified_purchaser,
                  "excluded_account_ids": list(ind.excluded_account_ids), "last_round_pps": ind.last_round_pps}
    db.append(run.run_id, "crm_found", {"query": query, "client_id": client["id"], "scenario_id": scenario.id,
                                        "crm_source": src.name}, actor="system_two")
    run.event("read", f"Searched the CRM: found {client['name']} ({client['id']})")
    run.event("read", f"Read {client['first_name']}'s last email ({client['last_email_date']}), past sales and contacts")
    return {"ok": True, "client": record,
            "next": "The last email is the seller's message for this sell indication. Call read_sell_indication."}


def record_assumption(run: Run, item: dict) -> dict:
    if run.mode != "auto":
        return refuse("record_assumption is for full auto. In interactive mode, ask the rep with ask_rep.")
    kind = item.get("kind")
    if kind not in KINDS:
        return refuse(f"kind is one of {', '.join(KINDS)}")
    asked = (item.get("would_have_asked") or "").strip()
    default = (item.get("default") or "").strip()
    if not asked or not default:
        return refuse("Give would_have_asked (the question) and default (the safe default you take).")
    out: dict[str, Any] = {"kind": kind, "would_have_asked": asked, "default": default,
                           "why": (item.get("why") or "").strip(), "state": "open"}
    if kind == "terms":
        out["id"] = "A-terms"
    elif kind == "indication":
        field = item.get("field")
        reading = (run.reading or {}).get(field)
        if reading is None:
            return refuse("An indication assumption names a field that was read: " + ", ".join(run.reading or {}))
        out.update(id=f"A-IND-{field}", field=field, value=reading.get("value"),
                   confidence=reading.get("confidence"), span=reading.get("span"))
    else:
        account_id = item.get("account_id")
        e = run.evaluation(account_id) if account_id else None
        if e is None:
            return refuse(f"{account_id} is not an evaluated buyer in this run. Call evaluate_buyers first.")
        if e.status == "excluded":
            return refuse(f"{account_id} is excluded by a hard rule; there is nothing to assume.")
        question = item.get("question") or ""
        proposal = next((p for p in [*run.proposed, *run.open_doubts] if p.account_id == account_id
                         and (not question or p.id.endswith(question))), None)
        out.update(id=f"A-{account_id}-{question or 'buyer'}", account_id=account_id,
                   account_name=e.account_name, question=question or None,
                   status=e.status, score=e.score, quote=proposal.quote if proposal else None,
                   proposal_id=proposal.id if proposal else None)
    run.assumptions = [a for a in run.assumptions if a["id"] != out["id"]] + [out]
    db.append(run.run_id, "assumption", out, actor="system_two", account_id=out.get("account_id"))
    run.event("ask", f"Assumption (full auto): {default}", out.get("account_id"))
    return {"ok": True, "recorded": out["id"], "next": "Carry on; do not stop."}
