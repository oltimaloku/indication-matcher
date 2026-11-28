"""The hosted demo's gate: a server-side passcode, a signed session cookie, a daily cap on live runs, and limits
on how many agent runs work at once.

Everything here is off when `DEMO_PASSCODE` is unset (local use): `required` is false, nothing is gated and no
run is counted. When it is set:

- `GET /api/auth` → `{required, ok}`; `POST /api/auth {passcode}` → 200 and an HttpOnly, Secure, SameSite=Lax
  cookie signed with `SESSION_SECRET`, or 401 after a short delay. Too many wrong tries from one address, or from
  all addresses together (a forwarded address can be forged), → 429.
- Every `/api/*` route except `/api/health` and `/api/auth` needs the session cookie, or the passcode in the
  `X-Matcher-Passcode` header (the MCP server sends `MATCHER_PASSCODE` there).
- New runs and reopened runs count against `DEMO_DAILY_RUN_CAP` (default 40, reset at midnight UTC). The count is
  kept in SQLite next to the runs store, so it survives a restart when the runtime directory is on a volume.
- One working agent run per session, and at most `DEMO_MAX_LIVE_RUNS` (default 2) working at once in all.

No passcode, secret or cookie value is ever logged or returned.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

COOKIE = "matcher_session"
HEADER = "x-matcher-passcode"
SESSION_DAYS = 7
OPEN_PATHS = ("/api/health", "/api/auth")
STOPS = ("asking", "done", "failed")
# Wrong passcodes: at most this many per address in the window, then 429 until the window passes.
MAX_FAILS = 6
# Wrong passcodes from all addresses together: a forwarded address can be forged, so the per-address limit alone
# does not stop someone guessing a short passcode. Over this, every sign-in waits until the window passes.
MAX_FAILS_ALL = 30
FAIL_WINDOW_S = 600
ALL = "*all*"
WRONG_DELAY_S = 1.0

router = APIRouter(prefix="/api")
_fails: dict[str, list[float]] = {}
_owners: dict[str, str] = {}  # run_id → the session that started it (in memory; restarts forget it)
_lock = threading.Lock()


class HostingError(RuntimeError):
    """Hosted with a passcode but without what the gate needs."""


def passcode() -> str | None:
    code = os.environ.get("DEMO_PASSCODE", "").strip()
    return code or None


def required() -> bool:
    return passcode() is not None


def _secret() -> bytes:
    s = os.environ.get("SESSION_SECRET", "").strip()
    if not s:
        raise HostingError("DEMO_PASSCODE is set but SESSION_SECRET is not; the server will not start without it")
    return s.encode()


def check_config() -> None:
    """Called at start-up. A passcode with no secret, or a secret too short to sign with, stops the server; so
    does the hosted image (MATCHER_HOSTED=1, set in the Dockerfile) with no passcode, so it never runs ungated."""
    if os.environ.get("MATCHER_HOSTED") == "1" and not required():
        raise HostingError("This is the hosted image and DEMO_PASSCODE is not set; it will not start ungated")
    if required() and len(_secret()) < 32:
        raise HostingError("SESSION_SECRET must be at least 32 characters (openssl rand -hex 32)")


def daily_cap() -> int:
    try:
        return max(0, int(os.environ.get("DEMO_DAILY_RUN_CAP", "40")))
    except ValueError:
        return 40


def max_live() -> int:
    try:
        return max(1, int(os.environ.get("DEMO_MAX_LIVE_RUNS", "2")))
    except ValueError:
        return 2


# --- the session cookie -------------------------------------------------------------------------------------

def _sign(body: str) -> str:
    return hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()


def new_cookie() -> str:
    sid = secrets.token_urlsafe(16)
    expires = int(time.time()) + SESSION_DAYS * 86400
    body = f"{sid}.{expires}"
    return f"{body}.{_sign(body)}"


def _cookie_session(value: str | None) -> str | None:
    if not value:
        return None
    parts = value.split(".")
    if len(parts) != 3:
        return None
    sid, expires, sig = parts
    if not hmac.compare_digest(_sign(f"{sid}.{expires}").encode(), sig.encode()):
        return None
    try:
        if int(expires) < time.time():
            return None
    except ValueError:
        return None
    return sid


def _passcode_ok(given: str | None) -> bool:
    code = passcode()
    if code is None or not given:
        return False
    return hmac.compare_digest(given.strip().encode(), code.encode())


def session_of(request: Request) -> str | None:
    """The session id of this request: the cookie's, or "mcp" for the passcode header. None when neither is good."""
    sid = _cookie_session(request.cookies.get(COOKIE))
    if sid:
        return sid
    if _passcode_ok(request.headers.get(HEADER)):
        return "mcp"
    return None


async def gate(request: Request, call_next):
    """HTTP middleware: every /api route but health and auth needs a session when a passcode is set."""
    path = request.url.path
    if required() and path.startswith("/api/") and path not in OPEN_PATHS and request.method != "OPTIONS":
        if session_of(request) is None:
            # A wrong passcode header counts against the same per-address limit as the sign-in form.
            if request.headers.get(HEADER):
                if _too_many(_address(request)):
                    return JSONResponse({"detail": "Too many wrong passcodes. Wait ten minutes, then try again."},
                                        status_code=429)
                _failed(_address(request))
            return JSONResponse({"detail": "Enter the passcode first."}, status_code=401)
    return await call_next(request)


# --- the auth endpoints ---------------------------------------------------------------------------------------

class PasscodeBody(BaseModel):
    passcode: str


def _address(request: Request) -> str:
    # uvicorn runs with --proxy-headers on Railway, so this is the visitor's address, not the proxy's.
    return request.client.host if request.client else "unknown"


def _recent(key: str, now: float) -> int:
    recent = [t for t in _fails.get(key, []) if now - t < FAIL_WINDOW_S]
    _fails[key] = recent
    return len(recent)


def _too_many(who: str) -> bool:
    now = time.monotonic()
    with _lock:
        return _recent(who, now) >= MAX_FAILS or _recent(ALL, now) >= MAX_FAILS_ALL


def _failed(who: str) -> None:
    now = time.monotonic()
    with _lock:
        _fails.setdefault(who, []).append(now)
        _fails.setdefault(ALL, []).append(now)


@router.get("/auth")
def auth_state(request: Request) -> dict:
    return {"required": required(), "ok": (not required()) or session_of(request) is not None}


@router.post("/auth")
async def auth_login(body: PasscodeBody, request: Request, response: Response) -> dict:
    if not required():
        return {"required": False, "ok": True}
    who = _address(request)
    if _too_many(who):
        raise HTTPException(429, "Too many wrong passcodes. Wait ten minutes, then try again.")
    if not _passcode_ok(body.passcode):
        _failed(who)
        await asyncio.sleep(WRONG_DELAY_S)
        raise HTTPException(401, "That passcode is not right.")
    with _lock:
        _fails.pop(who, None)
    response.set_cookie(COOKIE, new_cookie(), max_age=SESSION_DAYS * 86400, httponly=True, secure=True,
                        samesite="lax", path="/")
    return {"required": True, "ok": True}


# --- the daily cap and the concurrency limits ----------------------------------------------------------------

def _cap_path() -> Path:
    from app.runs import store  # noqa: PLC0415

    p = store.path().parent / "hosting.sqlite3"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_cap_path())
    conn.execute("CREATE TABLE IF NOT EXISTS live_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, "
                 "at TEXT NOT NULL, kind TEXT NOT NULL, run_id TEXT)")
    return conn


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def used_today() -> int:
    with _lock:
        conn = _connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM live_runs WHERE day = ?", (_today(),)).fetchone()[0]
        finally:
            conn.close()


def count(kind: str, run_id: str | None) -> None:
    """Count one live run against today's cap ("new" or "reopen"). Nothing is counted without a passcode."""
    if not required():
        return
    with _lock:
        conn = _connect()
        try:
            conn.execute("INSERT INTO live_runs (day, at, kind, run_id) VALUES (?, ?, ?, ?)",
                         (_today(), datetime.now(timezone.utc).isoformat(timespec="seconds"), kind, run_id))
            conn.commit()
        finally:
            conn.close()


def runs_left() -> int | None:
    """Live runs left today, or None when nothing is capped (no passcode set)."""
    if not required():
        return None
    return max(0, daily_cap() - used_today())


def _working(run) -> bool:
    return bool(getattr(run, "busy", False)) or run.status not in STOPS


def admit(request: Request, *, counts: bool) -> str | None:
    """Before an agent run starts work: refuse in plain words when the cap (if `counts`) or a concurrency limit
    says no. Returns the session id (None when nothing is gated). The caller counts the run once it starts."""
    if not required():
        return None
    from app.runs import engine  # noqa: PLC0415

    sid = session_of(request) or "anonymous"
    if counts and runs_left() == 0:
        raise HTTPException(429, f"Today's live runs are used up ({daily_cap()} a day; the count starts again at "
                                 "midnight UTC). The recorded runs still play: switch the desk to Replay.")
    working = [r for r in engine.RUNS.values() if _working(r)]
    if any(_owners.get(r.run_id) == sid for r in working):
        raise HTTPException(429, "Your last run is still working. Wait for it to stop, then start the next one.")
    if len(working) >= max_live():
        raise HTTPException(429, "Other reviewers' runs are working right now. Wait a minute and try again, "
                                 "or watch a recorded run.")
    return sid


def own(run_id: str, sid: str | None) -> None:
    if sid is not None:
        _owners[run_id] = sid


def health_fields() -> dict:
    """What /api/health adds: whether the keys are present (never their values) and the cap's state."""
    left = runs_left()
    return {
        "auth_required": required(),
        "claude_token": bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")),
        "daily_run_cap": daily_cap() if required() else None,
        "live_runs_left": left,
        "live": left is None or left > 0,
    }
