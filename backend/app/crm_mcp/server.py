"""The mock CRM as a standalone MCP server, run over stdio: the "data in" direction.

    cd backend && uv run python -m app.crm_mcp

It serves the existing SYNTHETIC files through `crm_source.FileSource`: the clients in `data/crm.json` (with each
client's last email), the buyers in `data/buyers.json` with their notes and the rep notes from the overlay, the
open sell indications in `data/open_indications.json`, and one write, a rep note appended to the overlay
(`data/runtime/crm_overlay.json`, never `buyers.json`). The matcher reads through it when `CRM_SOURCE=mcp`.

At Clarity the same tools would be implemented against their own systems. That is an assumption: the author has
not seen them, and nothing here connects to one.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app.crm_source import FileSource

LABEL = "SYNTHETIC mock CRM data for the Sell Indication Matcher prototype; not a real Clarity system."

mcp = MCPServer("mock-crm", version="0.1.0", instructions=LABEL + " Search clients and buyers, read records, list "
                "open sell indications, and append a rep note to the overlay.")
FILES = FileSource()


def _out(result: Any) -> str:
    return json.dumps({"synthetic": True, "label": LABEL, "result": result}, ensure_ascii=False, default=str)


@mcp.tool()
def search_crm(query: Annotated[str, Field(description="Words naming a client (full, first or last name, or issuer) "
                                                       "or a buyer firm.")]) -> str:
    """Find a client who wants to sell, or a buyer firm, in the mock CRM. Returns kind ("client", "buyer" or null)
    and the record: a client with profile, past sales, contacts and last email; or a buyer with eligibility, ticket
    range, watchlist and notes (rep notes from the overlay appended)."""
    return _out(FILES.search(query))


@mcp.tool()
def get_client(client_id: Annotated[str, Field(description="Client id, e.g. S-0217.")]) -> str:
    """One client's record and last email (the seller's message)."""
    return _out(FILES.client(client_id))


@mcp.tool()
def get_buyer(account_id: Annotated[str, Field(description="Buyer account id, e.g. SF-ACC-001.")]) -> str:
    """One buyer's record with its CRM notes, and the rep notes from the overlay in rep_notes."""
    return _out(FILES.buyer(account_id))


@mcp.tool()
def list_open_sell_indications() -> str:
    """The open sell indications (synthetic: the eight scenario indications)."""
    return _out(FILES.open_indications())


@mcp.tool()
def append_rep_note(
    account_id: Annotated[str, Field(description="Buyer account id, e.g. SF-ACC-001.")],
    text: Annotated[str, Field(description="The note line, written by the matcher's code from the rep's words.")],
    run_id: Annotated[str, Field(description="The matcher run the note comes from.")],
    rep: Annotated[str | None, Field(description="The rep's name, if known.")] = None,
    kind: Annotated[Literal["call_outcome", "rep_note"], Field(description="What the note records.")] = "call_outcome",
) -> str:
    """Append one rep note to a buyer's record in the overlay (never to buyers.json). Returns the stored note."""
    if FILES.buyer(account_id) is None:
        raise ToolError(f"No buyer {account_id}. {LABEL}")
    return _out(FILES.append_note(account_id, text, run_id=run_id, rep=rep, kind=kind))
