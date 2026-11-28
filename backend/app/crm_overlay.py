"""The CRM write-back: rep notes and call outcomes appended to a runtime overlay, never to `buyers.json`.

The overlay is one JSON file, `backend/data/runtime/crm_overlay.json` (git-ignored; `CRM_OVERLAY_PATH`
overrides it). `merged_buyers()` returns each buyer with its overlay notes appended, so the next run's judging
reads them. `GET /api/buyers` shows the same notes marked `{source: "rep", at, run_id}`.

Scenario runs from the eval harness bypass the overlay (`CRM_OVERLAY=off`), so the measured inputs never change.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from app import db
from app.models import BuyerAccount
from app.rules.data import load_buyers

RUNTIME_DIR = Path(__file__).resolve().parents[1] / "data" / "runtime"
_lock = threading.Lock()


def path() -> Path:
    custom = os.environ.get("CRM_OVERLAY_PATH")
    return Path(custom) if custom else RUNTIME_DIR / "crm_overlay.json"


def enabled() -> bool:
    return os.environ.get("CRM_OVERLAY", "on").lower() != "off"


def load() -> list[dict]:
    p = path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text()).get("notes", [])
    except (json.JSONDecodeError, OSError):
        return []


def append(account_id: str, text: str, *, run_id: str, rep: str | None, kind: str) -> dict:
    note = {"account_id": account_id, "text": text, "source": "rep", "rep": rep, "at": db.now(), "run_id": run_id,
            "kind": kind}
    with _lock:
        notes = load() + [note]
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"_note": "SYNTHETIC. Rep notes written back by the matcher (runtime, git-ignored).",
                                 "notes": notes}, indent=1, ensure_ascii=False))
    return note


def clear() -> int:
    with _lock:
        n = len(load())
        if path().exists():
            path().unlink()
    return n


def notes_for(account_id: str) -> list[dict]:
    return [n for n in load() if n["account_id"] == account_id]


def merged_buyers() -> tuple[BuyerAccount, ...]:
    """Every buyer with its overlay notes appended as dated lines. Copies; the cached records are untouched."""
    base = load_buyers()
    if not enabled():
        return base
    notes = load()
    if not notes:
        return base
    out = []
    for b in base:
        mine = [n for n in notes if n["account_id"] == b.account_id]
        if mine:
            extra = "\n".join(n["text"] for n in mine)
            b = b.model_copy(update={"crm_notes": f"{b.crm_notes}\n{extra}"})
        out.append(b)
    return tuple(out)
