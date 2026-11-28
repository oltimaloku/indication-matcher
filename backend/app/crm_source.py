"""Where the agent's CRM data comes from: `CRM_SOURCE=file` (the default) or `CRM_SOURCE=mcp`.

- `file` reads the local synthetic files directly, as the matcher always has.
- `mcp` asks the mock CRM's MCP server (`python -m app.crm_mcp`, over stdio) for the same thing. That server
  answers from the same files through `FileSource`, so both sources give the same answers. It is the seam where
  a real CRM would plug in: implement these methods against that system (an assumption: none is connected).

Routed through here: the CRM search (client or buyer), the client's record and last email, and the call-note
write-back. Judging still reads the buyers' notes from `crm_overlay.merged_buyers()` on the file side, so the
eval's inputs and the routing never depend on the source. Scenario runs (the eval) never call this module.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

BACKEND = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
TIMEOUT = 30.0


class CrmSource(Protocol):
    name: str

    def search(self, query: str) -> dict: ...
    def client(self, client_id: str) -> dict | None: ...
    def buyer(self, account_id: str) -> dict | None: ...
    def open_indications(self) -> list[dict]: ...
    def append_note(self, account_id: str, text: str, *, run_id: str, rep: str | None, kind: str) -> dict: ...


class FileSource:
    """Today's behaviour: the local synthetic files (crm.json, scenarios.json, buyers.json, the overlay)."""

    name = "file"

    def search(self, query: str) -> dict:
        """The order search_crm has always used: a client's full name, else a buyer firm, else a client's first or
        last name or issuer. Returns {"kind": "client" | "buyer" | None, "client"?, "buyer"?}."""
        from app.agent import buyer_direction, crm  # noqa: PLC0415

        t = " ".join((query or "").lower().split())
        exact = next((c for c in crm.load_crm()["clients"] if c["name"].lower() in t), None)
        buyer = None if exact else buyer_direction.find_buyer(query)
        if buyer is not None:
            return {"kind": "buyer", "buyer": buyer.model_dump(mode="json"), "synthetic": True}
        client = exact or crm.find_client(query)
        if client is None:
            return {"kind": None, "synthetic": True}
        return {"kind": "client", "client": crm.client_record(client), "synthetic": True}

    def client(self, client_id: str) -> dict | None:
        from app.agent import crm  # noqa: PLC0415

        hit = next((c for c in crm.load_crm()["clients"] if c["id"] == client_id), None)
        return crm.client_record(hit) if hit else None

    def buyer(self, account_id: str) -> dict | None:
        from app import crm_overlay  # noqa: PLC0415
        from app.agent import buyer_direction  # noqa: PLC0415

        hit = next((b for b in crm_overlay.merged_buyers() if b.account_id == account_id), None)
        return buyer_direction.buyer_record(hit) if hit else None

    def open_indications(self) -> list[dict]:
        from app.agent import buyer_direction  # noqa: PLC0415

        return buyer_direction.listing()["indications"]

    def append_note(self, account_id: str, text: str, *, run_id: str, rep: str | None, kind: str) -> dict:
        from app import crm_overlay  # noqa: PLC0415

        return crm_overlay.append(account_id, text, run_id=run_id, rep=rep, kind=kind)


class McpSource:
    """The same calls, made to the mock CRM's MCP server over stdio. One short-lived connection per call: the calls
    are few (a search, a record, a write-back), and nothing is left running between them."""

    name = "mcp"

    def _env(self) -> dict[str, str]:
        keep = ("CRM_OVERLAY_PATH", "CRM_OVERLAY", "AUDIT_DB_PATH")
        return {**{k: os.environ[k] for k in keep if k in os.environ}, "CRM_SOURCE": "file"}

    def _call(self, tool: str, args: dict[str, Any]) -> Any:
        import anyio  # noqa: PLC0415
        from mcp import Client, StdioServerParameters  # noqa: PLC0415
        from mcp.types import TextContent  # noqa: PLC0415

        params = StdioServerParameters(command=sys.executable, args=["-m", "app.crm_mcp"], cwd=str(BACKEND),
                                       env=self._env())

        async def go() -> Any:
            async with Client(params) as client:
                r = await client.call_tool(tool, args, read_timeout_seconds=TIMEOUT)
            text = "\n".join(b.text for b in r.content if isinstance(b, TextContent))
            if r.is_error:
                raise RuntimeError(f"CRM MCP server: {text}")
            return json.loads(text)["result"]

        logger.info("CRM read through the mock CRM's MCP server: %s", tool)
        # A fresh thread with its own event loop, so this works from sync code called inside the agent's loop.
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(anyio.run, go).result(timeout=TIMEOUT * 2)

    def search(self, query: str) -> dict:
        return self._call("search_crm", {"query": query})

    def client(self, client_id: str) -> dict | None:
        return self._call("get_client", {"client_id": client_id})

    def buyer(self, account_id: str) -> dict | None:
        return self._call("get_buyer", {"account_id": account_id})

    def open_indications(self) -> list[dict]:
        return self._call("list_open_sell_indications", {})

    def append_note(self, account_id: str, text: str, *, run_id: str, rep: str | None, kind: str) -> dict:
        return self._call("append_rep_note", {"account_id": account_id, "text": text, "run_id": run_id, "rep": rep,
                                              "kind": kind})


def source() -> CrmSource:
    return McpSource() if os.environ.get("CRM_SOURCE", "file").lower() == "mcp" else FileSource()
