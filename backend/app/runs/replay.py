"""Replay files: a finished run saved as JSON, so the interface can run with no keys.

Two kinds live in `backend/data/replays/`:

- **Scenario replays** (`SC-01.json`, `SC-03.json`, F's): `{replay, scenario_id, saved_at, source, run, snapshots,
  audit}`.
- **Chat replays** (`chat-<client>-<mode>.json`): a run started from the rep's own words, recorded live:

      {meta: {client: {id, name}, mode, recorded_at, models: {system_one: {reader, judge, checker}, system_two},
              scenario_id, run_id, git_head, synthetic: true},
       opening: "<the rep's first words>",
       steps: [{t, status, state}],       # state = GET /api/runs/{id} without events, at every status change
       answers: [{t, question_id, answer, rep}],
       final: <GET /api/runs/{id} with events; each event has t>}

  `t` is seconds since the run started, including the time the rep took to answer.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from app import db
from app.runs.state import Run

REPLAY_DIR = Path(__file__).resolve().parents[2] / "data" / "replays"
NAME = re.compile(r"^[A-Za-z0-9-]{1,80}$")


def path_for(name: str) -> Path:
    if not NAME.match(name or ""):
        raise ValueError("bad replay name")
    return REPLAY_DIR / f"{name}.json"


def chat_name(run: Run) -> str:
    who = run.client["name"] if run.client else run.buyer_record["account_name"]
    slug = re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
    return f"chat-{slug}-{run.mode}" + ("-buyer" if run.direction == "buyer" else "")


def _models(run: Run) -> dict:
    from app.agent.runner import model  # noqa: PLC0415
    from app.system_one.clairic import DEFAULT_READ_MODEL  # noqa: PLC0415
    from app.system_one.clef import DEFAULT_JUDGE_MODEL, DRAFT_CHECK_MODEL  # noqa: PLC0415

    return {"system_one": {"reader": DEFAULT_READ_MODEL, "judge": DEFAULT_JUDGE_MODEL, "checker": DRAFT_CHECK_MODEL,
                           "mode": run.system_one_mode},
            "system_two": model() if run.system_two_mode == "agent" else "scripted"}


def _git_head() -> str | None:
    out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPLAY_DIR, capture_output=True, text=True)
    return out.stdout.strip() or None


def save(run: Run, name: str | None = None) -> Path:
    if run.status not in ("done", "failed"):
        raise ValueError(f"The run is {run.status}; save it once it is done")
    REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    if run.opening:
        if run.client is None and run.buyer_record is None:
            raise ValueError("The run never found a client or a buyer")
        data = {
            "meta": {"client": {"id": run.client["id"], "name": run.client["name"]} if run.client else None,
                     "buyer": ({"account_id": run.buyer_record["account_id"],
                                "account_name": run.buyer_record["account_name"]} if run.buyer_record else None),
                     "direction": run.direction, "mode": run.mode,
                     "recorded_at": db.now(), "models": _models(run),
                     "scenario_id": run.scenario.id if run.scenario else None, "run_id": run.run_id,
                     "git_head": _git_head(), "synthetic": True, "fallbacks": run.notes},
            "opening": run.opening,
            "steps": [{"t": s["t"], "status": s["status"], "state": s["state"]} for s in run.snapshots],
            "answers": list(run.answer_log),
            "final": run.public(),
        }
        path = path_for(name or chat_name(run))
    else:
        if run.scenario is None:
            raise ValueError("Only scenario runs and runs from the rep's words are saved as replays")
        data = {
            "replay": True,
            "scenario_id": run.scenario.id,
            "saved_at": db.now(),
            "source": {"system_one": run.system_one_mode, "system_two": run.system_two_mode,
                       "fallbacks": run.notes,
                       "synthetic": "All buyers, prices and notes are synthetic."},
            "run": run.public(),
            "snapshots": run.snapshots,
            "audit": db.rows(run.run_id),
        }
        path = path_for(run.scenario.id)
    path.write_text(json.dumps(data, indent=1, default=str, ensure_ascii=False))
    return path


def load(name: str) -> dict | None:
    path = path_for(name)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def listing() -> list[dict]:
    out = []
    for path in sorted(REPLAY_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        if "meta" in data:
            final = data.get("final") or {}
            out.append({"name": path.stem, "client": data["meta"]["client"], "mode": data["meta"]["mode"],
                        "direction": data["meta"].get("direction", "seller"), "buyer": data["meta"].get("buyer"),
                        "messages": len(final.get("messages") or []),
                        "recorded_at": data["meta"]["recorded_at"], "scenario_id": data["meta"].get("scenario_id"),
                        "questions": len(final.get("questions") or []),
                        "assumptions": len(final.get("assumptions") or [])})
        else:
            run = data.get("run") or {}
            out.append({"name": path.stem, "client": None, "mode": None, "recorded_at": data.get("saved_at"),
                        "scenario_id": data.get("scenario_id"), "questions": len(run.get("questions") or []),
                        "assumptions": 0})
    return out
