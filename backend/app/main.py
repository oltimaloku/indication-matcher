"""FastAPI app: `cd backend && uv run uvicorn app.main:app --port 8107`.

Hosted (the Dockerfile at the repo root), the same app also serves the statically exported frontend from
`STATIC_DIR`, so the browser talks to one origin; and `DEMO_PASSCODE` gates the API (`app/api/hosting.py`).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

# Load the repo-root .env before anything reads the environment (System One keys, an optional Claude token).
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# RUNTIME_DIR puts everything the app writes at run time in one folder (a Railway volume can be mounted there):
# the stored runs, the audit log, the CRM overlay, the live-run count and the System One spend ledger. Unset,
# each file stays where it always was. An explicit RUNS_DB_PATH, AUDIT_DB_PATH or CRM_OVERLAY_PATH still wins.
RUNTIME_DIR = os.environ.get("RUNTIME_DIR", "").strip()
if RUNTIME_DIR:
    Path(RUNTIME_DIR).mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("RUNS_DB_PATH", str(Path(RUNTIME_DIR) / "runs.sqlite3"))
    os.environ.setdefault("AUDIT_DB_PATH", str(Path(RUNTIME_DIR) / "audit.sqlite3"))
    os.environ.setdefault("CRM_OVERLAY_PATH", str(Path(RUNTIME_DIR) / "crm_overlay.json"))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse  # noqa: E402

from app.api import hosting  # noqa: E402
from app.api.routes import router  # noqa: E402

if RUNTIME_DIR:
    # The ledger has no variable of its own; it is read and appended through this module constant.
    import app.system_one.client as _system_one_client  # noqa: E402

    _system_one_client.LEDGER = Path(RUNTIME_DIR) / "system_one_spend.jsonl"

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
hosting.check_config()

app = FastAPI(title="Sell Indication Matcher", version="0.1.0")
# `pnpm dev` serves on 3000; earlier sessions ran the frontend on 3107. CORS_ORIGINS overrides both.
DEFAULT_ORIGINS = ",".join(f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (3000, 3107))
origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
app.middleware("http")(hosting.gate)
app.include_router(hosting.router)
app.include_router(router)


@app.on_event("startup")
def _restore_runs() -> None:
    from app.runs import engine  # noqa: PLC0415

    n = engine.restore()
    logging.getLogger(__name__).info("restored %d stored runs", n)


# --- the static frontend (hosted only) ----------------------------------------------------------------------

STATIC_DIR = os.environ.get("STATIC_DIR", "").strip()
# What the Next config's redirects did in development; a static export has no redirects of its own.
REDIRECTS = {"": "/passcode", "chat": "/desk"}

if STATIC_DIR:
    _root = Path(STATIC_DIR).resolve()

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def static(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        clean = path.strip("/")
        if clean in REDIRECTS:
            return RedirectResponse(REDIRECTS[clean], status_code=307)
        # /desk → desk.html, /welcome/problem → welcome/problem.html, plus files as they are (/_next/…, /replays/…).
        for candidate in (clean, f"{clean}.html", f"{clean}/index.html"):
            target = (_root / candidate).resolve()
            if target.is_file() and target.is_relative_to(_root):
                cache = "public, max-age=31536000, immutable" if clean.startswith("_next/static/") else "no-cache"
                return FileResponse(target, headers={"Cache-Control": cache})
        missing = _root / "404.html"
        if missing.is_file():
            return FileResponse(missing, status_code=404, headers={"Cache-Control": "no-cache"})
        return JSONResponse({"detail": "Not Found"}, status_code=404)
