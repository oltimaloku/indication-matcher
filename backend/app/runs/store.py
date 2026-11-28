"""Runs survive a restart: each run is stored in SQLite at every stop and restored when the server starts.

The file is `backend/data/runtime/runs.sqlite3` (git-ignored; `RUNS_DB_PATH` overrides it). One row per run,
the whole state as JSON, replaced at each stop. This is the working copy of a run; the audit log
(`app/db.py`) stays the append-only record. A run that was mid-work when the server stopped is restored at its
last stop. A run that never reached a stop is restored as failed, with a plain reason.
"""

from __future__ import annotations

import dataclasses
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from app.models import AnswerEffect, BuyerAccount, BuyerEvaluation, ClefAnswer, RepQuestion, SellIndication
from app.rules.data import load_scenarios
from app.runs.state import Draft, Run, Usage

RUNTIME_DIR = Path(__file__).resolve().parents[2] / "data" / "runtime"
STOPS = ("asking", "done", "failed")
_lock = threading.Lock()
NEVER_STOPPED = ("The server restarted before this run reached its first stop, so it could not be picked up. "
                 "Nothing was sent; start it again.")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
"""

SKIP = {"busy", "replying_to", "started"}


def path() -> Path:
    custom = os.environ.get("RUNS_DB_PATH")
    if custom:
        return Path(custom)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    return RUNTIME_DIR / "runs.sqlite3"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(path())
    conn.executescript(SCHEMA)
    return conn


def _dump(v):
    return v.model_dump(mode="json") if hasattr(v, "model_dump") else v


def to_dict(run: Run) -> dict:
    out: dict = {"elapsed": time.monotonic() - run.started}
    for f in dataclasses.fields(run):
        if f.name in SKIP:
            continue
        v = getattr(run, f.name)
        if f.name == "scenario":
            v = v.id if v else None
        elif f.name in ("structured", "indication"):
            v = _dump(v) if v is not None else None
        elif f.name in ("buyers_all", "evaluations", "proposed", "open_doubts", "questions"):
            v = [_dump(x) for x in v]
        elif f.name == "model_answers":
            v = {aid: {q: _dump(a) for q, a in qs.items()} for aid, qs in v.items()}
        elif f.name == "overrides":
            v = [[aid, _dump(e), qid] for aid, e, qid in v]
        elif f.name == "drafts":
            v = {aid: dataclasses.asdict(d) for aid, d in v.items()}
        elif f.name in ("usage_one", "usage_two", "usage_reader"):
            v = dataclasses.asdict(v)
        out[f.name] = v
    return out


def from_dict(data: dict) -> Run:
    d = dict(data)
    elapsed = float(d.pop("elapsed", 0.0))
    kw: dict = {}
    names = {f.name for f in dataclasses.fields(Run)}
    for name, v in d.items():
        if name not in names:
            continue
        if name == "scenario":
            v = load_scenarios().get(v) if v else None
        elif name in ("structured", "indication"):
            v = SellIndication(**v) if v else None
        elif name == "buyers_all":
            v = [BuyerAccount(**x) for x in v]
        elif name == "evaluations":
            v = [BuyerEvaluation(**x) for x in v]
        elif name in ("proposed", "open_doubts", "questions"):
            v = [RepQuestion(**x) for x in v]
        elif name == "model_answers":
            v = {aid: {q: ClefAnswer(**a) for q, a in qs.items()} for aid, qs in v.items()}
        elif name == "overrides":
            v = [(aid, AnswerEffect(**e), qid) for aid, e, qid in v]
        elif name == "drafts":
            v = {aid: Draft(**x) for aid, x in v.items()}
        elif name in ("usage_one", "usage_two", "usage_reader"):
            v = Usage(**v)
        kw[name] = v
    run = Run(**kw)
    run.started = time.monotonic() - elapsed
    return run


def save(run: Run) -> None:
    body = json.dumps(to_dict(run), default=str, ensure_ascii=False)
    with _lock:
        conn = _connect()
        try:
            conn.execute("INSERT OR REPLACE INTO runs (run_id, created_at, updated_at, status, data) VALUES (?,?,?,?,?)",
                         (run.run_id, run.created_at, run.updated_at, run.status, body))
            conn.commit()
        finally:
            conn.close()


def load_all() -> list[Run]:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT data FROM runs ORDER BY created_at").fetchall()
        finally:
            conn.close()
    out = []
    for (body,) in rows:
        try:
            run = from_dict(json.loads(body))
        except Exception:  # noqa: BLE001 - one bad row must not stop the server
            continue
        if run.status not in STOPS:
            # Stored at creation and never at a stop: nothing to pick up.
            run.error = run.error or "server restarted before the first stop"
            run.failure_reason = NEVER_STOPPED
            run.status = "failed"
        out.append(run)
    return out
