"""Smoke test for the matcher's MCP server: start it over stdio as an MCP client would, list the tools, and call
list_runs, find_buyers_for_seller and ask_about_run (a what-if) against the running backend.

    cd backend && uv run python scripts/mcp_smoke.py [--mode auto] [--base http://localhost:8107]

A live run: System One live and the agent live (one run, about two to four minutes). The backend is started only
if nothing listens on the port, and only what this script started is stopped. If a call records an outcome, the
CRM overlay is cleared afterwards.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import anyio
import httpx
from mcp import Client, StdioServerParameters
from mcp.types import TextContent

BACKEND = Path(__file__).resolve().parents[1]
OPENING = "Elena Varga wants to sell some of her OpenAI shares"
WHAT_IF = "What if she drops to $290 a share?"


def listening(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) == 0


def start_backend(port: int) -> subprocess.Popen:
    runtime = BACKEND / "data" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    log = open(runtime / "mcp_smoke_backend.log", "w")  # noqa: SIM115
    proc = subprocess.Popen(["uv", "run", "uvicorn", "app.main:app", "--port", str(port)], cwd=BACKEND,
                            stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        if listening("127.0.0.1", port):
            return proc
        time.sleep(1)
    proc.terminate()
    raise SystemExit("The backend did not start; see data/runtime/mcp_smoke_backend.log")


def text_of(result) -> str:
    return "\n".join(b.text for b in result.content if isinstance(b, TextContent))


def run_id_of(text: str) -> str:
    return next(w for w in text.split() if w.startswith("run-"))


async def smoke(base: str, mode: str) -> bool:
    server = StdioServerParameters(command="uv", args=["run", "--directory", str(BACKEND), "python", "-m",
                                                       "app.mcp_server"],
                                   env={"MATCHER_API_URL": base, **({"MATCHER_PASSCODE": os.environ["MATCHER_PASSCODE"]}
                                                                    if os.environ.get("MATCHER_PASSCODE") else {})})
    recorded_outcome = False
    async with Client(server) as client:
        tools = await client.list_tools()
        print("TOOLS", [t.name for t in tools.tools], flush=True)

        r = await client.call_tool("list_runs", {}, read_timeout_seconds=60)
        lines = text_of(r).splitlines()
        print("\n== list_runs (is_error", r.is_error, ")\n" + "\n".join(lines[:4] + ["…"] + lines[-1:]), flush=True)

        started = time.monotonic()
        r = await client.call_tool("find_buyers_for_seller", {"request": OPENING, "mode": mode},
                                   read_timeout_seconds=900)
        out = text_of(r)
        print(f"\n== find_buyers_for_seller (is_error {r.is_error}, {time.monotonic() - started:.0f} s)\n{out}",
              flush=True)
        if r.is_error:
            return False
        run_id = run_id_of(out)

        started = time.monotonic()
        r = await client.call_tool("ask_about_run", {"run_id": run_id, "message": WHAT_IF}, read_timeout_seconds=900)
        out = text_of(r)
        print(f"\n== ask_about_run (is_error {r.is_error}, {time.monotonic() - started:.0f} s)\n{out}", flush=True)
        recorded_outcome = "Call outcomes recorded" in out
    if recorded_outcome:
        print("A call outcome was recorded; clearing the CRM overlay:",
              httpx.delete(f"{base}/api/crm/overlay", timeout=30).json())
    return not r.is_error


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=os.environ.get("MATCHER_API_URL", "http://localhost:8107"))
    p.add_argument("--mode", default="auto", choices=["auto", "interactive"])
    a = p.parse_args()
    u = urlparse(a.base)
    proc = None
    if listening(u.hostname or "127.0.0.1", u.port or 80):
        print(f"Backend already listening at {a.base}; using it.")
    else:
        print(f"Nothing at {a.base}; starting the backend.")
        proc = start_backend(u.port or 8107)
    try:
        ok = anyio.run(smoke, a.base, a.mode)
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(timeout=20)
            print("Stopped the backend this script started.")
    print("SMOKE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
