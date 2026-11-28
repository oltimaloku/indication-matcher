"""The matcher's HTTP API, as the MCP server calls it. Nothing here decides anything: it posts, polls and reads.

Base URL from `MATCHER_API_URL` (default `http://localhost:8107`). If `MATCHER_PASSCODE` is set it is sent as the
`X-Matcher-Passcode` header; a hosted backend with `DEMO_PASSCODE` set checks it (backend/app/api/hosting.py).
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from app.mcp_server.text import FOOTER

STOPS = ("asking", "done", "failed")
REP = os.environ.get("MATCHER_REP", "Rep (via MCP)")


def base_url() -> str:
    return os.environ.get("MATCHER_API_URL", "http://localhost:8107").rstrip("/")


def wait_seconds() -> float:
    """How long one tool call waits for a run to stop before it returns "still working"."""
    try:
        return float(os.environ.get("MATCHER_WAIT_SECONDS", "540"))
    except ValueError:
        return 540.0


def _headers() -> dict[str, str]:
    code = os.environ.get("MATCHER_PASSCODE")
    return {"X-Matcher-Passcode": code} if code else {}


def fail(text: str) -> ToolError:
    return ToolError(f"{text}\n\n{FOOTER}")


async def call(method: str, path: str, **kwargs: Any) -> Any:
    """One request to the API. A plain error when the backend is down, times out, or refuses."""
    url = f"{base_url()}/api{path}"
    try:
        async with httpx.AsyncClient(timeout=30, headers=_headers()) as client:
            r = await client.request(method, url, **kwargs)
    except httpx.ConnectError:
        raise fail(f"The matcher backend is not running at {base_url()}. Start it from the repo with "
                   "`cd backend && uv run uvicorn app.main:app --port 8107`, then try again.") from None
    except httpx.TimeoutException:
        raise fail(f"The matcher backend at {base_url()} did not answer within 30 seconds.") from None
    except httpx.TransportError:
        raise fail(f"The connection to the matcher backend at {base_url()} failed. Check that it is running.") from None
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        if r.status_code == 409 and detail == "busy":
            raise fail("The run is still working on something. Wait, then call get_report and try again.")
        if r.status_code in (401, 403):
            raise fail("The matcher backend refused the passcode. Set MATCHER_PASSCODE for this server.")
        if r.status_code == 404:
            raise fail(str(detail or f"Not found: {path}") + ". Call list_runs to see the run ids.")
        raise fail(f"The matcher refused: {detail or r.status_code}.")
    return r.json()


async def run(run_id: str) -> dict:
    return await call("GET", f"/runs/{run_id}")


async def wait(run_id: str) -> tuple[dict, bool]:
    """Polls the run until it stops (asking, done or failed). Returns (state, stopped)."""
    deadline = time.monotonic() + wait_seconds()
    await asyncio.sleep(1.0)
    while True:
        st = await run(run_id)
        if st["status"] in STOPS:
            return st, True
        if time.monotonic() > deadline:
            return st, False
        await asyncio.sleep(2.0)
