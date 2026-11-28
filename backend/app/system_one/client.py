"""A small async client for Cloudflare Workers AI (Clairic, Clef), with a disk cache and a spend cap.

- Endpoint: POST .../accounts/{id}/ai/run/@cf/cloudflare/<model>; the body repeats the short `model`
  selector (research/cloudflare-setup.md section 1).
- Order on every call: cache, then keys, then budget, then network. A cached call needs no key, so the
  keyless replay works from the committed cache.
- Cache files hold the request body, the response, latency and cost only: never the URL, account id,
  headers or token. Failures are not cached.
- Spend is input tokens at list price (output is free), kept in a git-ignored ledger beside this file.
  The cap is SYSTEM_ONE_BUDGET_USD (default 3).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1]
REPO = BACKEND.parent
CACHE_DIR = BACKEND / "data" / "system_one_cache"
LEDGER = HERE / "spend.jsonl"

load_dotenv(REPO / ".env")

#: US$ per million input tokens; output is not billed (Workers AI pricing, research section 1).
#: Clairic is at a promotional US$0.10 until 1 Dec 2026, then US$0.24.
PRICE_PER_MTOK = {"clairic": 0.10, "clairic-flash": 0.10, "clef": 0.24, "clef-flash": 0.038}
MODELS = tuple(PRICE_PER_MTOK)

TIMEOUT_S = float(os.getenv("SYSTEM_ONE_TIMEOUT_S", "90"))
CONCURRENCY = 10
RETRY_BACKOFF_S = 1.5


class SystemOneUnavailable(RuntimeError):
    """No keys, or the spend cap is reached. F falls back to canned answers."""


class SystemOneError(RuntimeError):
    """A call failed after its retry (HTTP error, timeout, or `success: false`)."""


class Usage(BaseModel):
    calls: int = 0  # calls that reached the network
    cached_calls: int = 0
    input_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0  # wall-clock of the operation, not summed per call

    def add_call(self, tokens: int, usd: float, cached: bool) -> None:
        if cached:
            self.cached_calls += 1
        else:
            self.calls += 1
            self.input_tokens += tokens
            self.cost_usd += usd

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            calls=self.calls + other.calls,
            cached_calls=self.cached_calls + other.cached_calls,
            input_tokens=self.input_tokens + other.input_tokens,
            cost_usd=self.cost_usd + other.cost_usd,
            seconds=self.seconds + other.seconds,
        )


def budget_usd() -> float:
    return float(os.getenv("SYSTEM_ONE_BUDGET_USD", "3"))


def spent_usd() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(line)["usd"] for line in LEDGER.read_text().splitlines() if line.strip())


def cache_key(model: str, body: dict) -> str:
    raw = json.dumps({"model": model, "body": body}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def cache_path(model: str, body: dict) -> Path:
    return CACHE_DIR / f"{model}-{cache_key(model, body)}.json"


def unwrap(payload: Any) -> Any:
    """REST v4 wraps results as {result, success, errors, messages}; the Workers binding does not."""
    if isinstance(payload, dict) and "result" in payload and "success" in payload:
        if not payload.get("success"):
            raise SystemOneError(f"Workers AI error: {payload.get('errors')}")
        return payload["result"]
    return payload


def _credentials() -> tuple[str, str]:
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not account or not token:
        raise SystemOneUnavailable("CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN is not set, and the call is not cached")
    return account, token


def available() -> bool:
    """True when a live call could be made: keys are set and the budget is not spent."""
    try:
        _credentials()
    except SystemOneUnavailable:
        return False
    return spent_usd() < budget_usd()


# One semaphore and client per event loop: F runs under uvicorn, the scripts under asyncio.run.
_loop_state: dict[int, tuple[asyncio.Semaphore, httpx.AsyncClient]] = {}


def _state() -> tuple[asyncio.Semaphore, httpx.AsyncClient]:
    loop = asyncio.get_running_loop()
    key = id(loop)
    if key not in _loop_state:
        _loop_state.clear()  # drop clients from finished loops
        _loop_state[key] = (asyncio.Semaphore(CONCURRENCY), httpx.AsyncClient(timeout=TIMEOUT_S))
    return _loop_state[key]


async def run(model: str, body: dict, *, tag: str = "") -> dict:
    """One call. Returns {response, latency_s, usd, input_tokens, cached}."""
    if model not in PRICE_PER_MTOK:
        raise ValueError(f"unknown model {model!r}; use one of {MODELS}")
    body = {"model": model, **body}
    path = cache_path(model, body)
    if path.exists():
        record = json.loads(path.read_text())
        return {**record, "cached": True}

    account, token = _credentials()
    if spent_usd() >= budget_usd():
        raise SystemOneUnavailable(f"System One spend US${spent_usd():.4f} has reached the US${budget_usd():.2f} cap")

    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/cloudflare/{model}"
    semaphore, client = _state()
    last_error = ""
    async with semaphore:
        for attempt in range(2):
            started = time.perf_counter()
            try:
                reply = await client.post(url, json=body, headers={"Authorization": f"Bearer {token}"})
            except httpx.TimeoutException:
                last_error = f"timeout after {TIMEOUT_S:.0f} s"
                reply = None
            except httpx.TransportError as exc:  # connection refused or reset, DNS
                last_error = f"{type(exc).__name__}: {exc}"
                reply = None
            latency = time.perf_counter() - started
            if reply is not None and reply.status_code < 400:
                try:
                    response = unwrap(reply.json())
                except ValueError as exc:
                    raise SystemOneError(f"{model} {tag}: reply is not JSON ({exc})") from exc
                break
            if reply is not None:
                last_error = f"HTTP {reply.status_code}: {reply.text[:400]}"
                retryable = reply.status_code == 429 or reply.status_code >= 500
            else:
                retryable = True
            if attempt == 0 and retryable:
                await asyncio.sleep(RETRY_BACKOFF_S)
                continue
            raise SystemOneError(f"{model} {tag}: {last_error}")

    tokens = int((response.get("usage") or {}).get("input_tokens") or 0)
    usd = tokens / 1e6 * PRICE_PER_MTOK[model]
    record = {
        "model": model,
        "tag": tag,
        "request": body,
        "response": response,
        "latency_s": round(latency, 3),
        "input_tokens": tokens,
        "usd": usd,
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, sort_keys=True))
    with LEDGER.open("a") as ledger:
        ledger.write(json.dumps({"at": time.time(), "model": model, "tag": tag, "input_tokens": tokens, "usd": usd}) + "\n")
    return {**record, "cached": False}
