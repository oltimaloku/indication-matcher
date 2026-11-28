"""The audit log: an append-only SQLite table.

Rows are only ever inserted. Triggers refuse UPDATE and DELETE, so a row once written stays as written.
The file lives in `backend/data/audit/`, a folder this module creates with its own `.gitignore` (`*`),
so the log never reaches git. Set `AUDIT_DB_PATH` to put it elsewhere.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "audit"
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    actor TEXT NOT NULL,
    account_id TEXT,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_run ON audit(run_id, id);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""

# The kinds of row written. Kept here so the API and the hand-over can list them.
KINDS = (
    "run_started",       # the input: scenario or message, the modes
    "indication_read",   # System One's reading, field by field
    "model_answers",     # one set of Clef answers (every judged buyer)
    "rule_outcome",      # the statuses, scores and reasons after a route()
    "question",          # a question put to the rep
    "answer",            # the rep's answer, and the typed change it made
    "draft",             # a draft brief and introduction
    "draft_checks",      # the checks on one draft
    "rep_action",        # approve, flag or dismiss, with the rep's name
    "run_finished",      # done or failed, with the reason and usage
    "crm_found",         # chat runs: the client search_crm found, and the scenario it ties to
    "assumption",        # full auto: a question the agent would have asked, and the default it took
    "agent_reading",     # the agent settled a buyer doubt by quoting the buyer's note (verified verbatim)
    "doubts_settled",    # drafting started: suggested buyers with an open doubt moved to needs a human look
    "rep_message",       # the rep wrote to the agent (at any stop, including after the report)
    "agent_message",     # the agent's reply to a rep message
    "run_reopened",      # a message on a done run reopened it
    "rep_fact",          # a fact the rep stated about a buyer, in the rep's words
    "rejudge",           # one buyer judged again (with a rep fact), and what changed
    "call_outcome",      # the rep recorded a call: passed, interested, or wants an amount
    "crm_write",         # a rep note appended to the CRM overlay (never to buyers.json)
    "what_if",           # a what-if on the terms, judged and ruled on a copy; the real indication untouched
    "reader",            # JUDGE_READER=claude: the shortlist, Claude's reading of those buyers' notes, checked quotes
    "indications_evaluated",  # the buyer direction: one buyer judged and ruled against each open sell indication
)


def db_path() -> Path:
    custom = os.environ.get("AUDIT_DB_PATH")
    if custom:
        return Path(custom)
    DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
    ignore = DEFAULT_DIR / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n")
    return DEFAULT_DIR / "audit.sqlite3"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.executescript(SCHEMA)
    return conn


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def append(run_id: str, kind: str, payload: Any, *, actor: str = "system", account_id: str | None = None) -> None:
    """Insert one row. `actor` is `system`, `system_one`, `system_two`, or `rep:<name>`."""
    if kind not in KINDS:
        raise ValueError(f"unknown audit kind {kind!r}")
    body = json.dumps(payload, default=str, ensure_ascii=False)
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO audit (run_id, at, kind, actor, account_id, payload) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, now(), kind, actor, account_id, body),
            )
            conn.commit()
        finally:
            conn.close()


def rows(run_id: str) -> list[dict]:
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute(
                "SELECT id, at, kind, actor, account_id, payload FROM audit WHERE run_id = ? ORDER BY id", (run_id,)
            )
            out = []
            for id_, at, kind, actor, account_id, payload in cur.fetchall():
                out.append(
                    {"id": id_, "at": at, "kind": kind, "actor": actor, "account_id": account_id,
                     "payload": json.loads(payload)}
                )
            return out
        finally:
            conn.close()
