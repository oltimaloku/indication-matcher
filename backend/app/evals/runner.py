"""One live run of a scenario through the run engine, saved as a raw run file under `data/eval_runs/`.

The raw file holds everything the measures need, so scoring never calls a model:
- `before`: the public run state when the run first stops (its first question, or the end if nothing was asked)
- `after`: the public run state at the end, after the scripted rep's answers
- `rep`: every question, the rep's answer and where the answer came from
- `audit`: the audit rows (first-write draft checks live only there; the audit DB is git-ignored)
- `system_one_calls`: every System One call with its cache record's latency and cost, cached or not
- `meta`: git HEAD, the rules config and its hash, the time, the modes
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone

from app import db
from app.evals import rep as rep_mod
from app.evals.common import RUNS_DIR, config_hash, git_head, tree_dirty
from app.rules.config import DEFAULT_CONFIG
from app.rules.data import load_scenarios
from app.runs import engine
from app.runs.reader import enabled as reader_on

# The eval's inputs never include rep notes written back to the CRM overlay by demo runs.
os.environ["CRM_OVERLAY"] = "off"
os.environ["RUNS_STORE"] = "off"  # and its runs stay out of the rep's stored runs list

MAX_ROUNDS = 4  # rounds of answers; a follow-up adds one round, so 4 is more than the engine allows


class _Recorder:
    """Wraps System One's `client.run` as imported by Clairic and Clef, to keep each call's record."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self._orig: dict = {}

    def __enter__(self):
        from app.system_one import clairic, clef  # noqa: PLC0415

        for mod in (clairic, clef):
            orig = mod.run
            self._orig[mod] = orig

            async def wrapped(model, body, *, tag="", _orig=orig):
                rec = await _orig(model, body, tag=tag)
                self.calls.append({"model": model, "tag": tag, "cached": bool(rec.get("cached")),
                                   "latency_s": rec.get("latency_s"), "usd": rec.get("usd"),
                                   "input_tokens": rec.get("input_tokens")})
                return rec

            mod.run = wrapped
        return self

    def __exit__(self, *exc):
        for mod, orig in self._orig.items():
            mod.run = orig


async def _settle() -> None:
    while engine._tasks:
        await asyncio.gather(*list(engine._tasks))


def run_dir(split: str, round_no: int = 1):
    """Round 1 is H's frozen run (`eval_runs/report/`); later rounds sit beside it (`eval_runs/report-r2/`)."""
    return RUNS_DIR / (split if round_no == 1 else f"{split}-r{round_no}")


def run_path(split: str, scenario_id: str, system: str, round_no: int = 1):
    return run_dir(split, round_no) / f"{scenario_id}.{system}.json"


async def run_scenario(scenario_id: str, *, system_two: str = "agent", label: str = "system",
                       round_no: int = 1) -> dict:
    scenario = load_scenarios()[scenario_id]
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    began = time.monotonic()
    rep_log: list[dict] = []
    with _Recorder() as recorder:
        run = engine.create_run(scenario_id=scenario_id, system_one="live", system_two=system_two)
        await engine.run_segment(run, "start")
        await _settle()
        before = run.public()
        before_working = run.working_seconds
        rounds = 0
        while run.status == "asking" and rounds < MAX_ROUNDS:
            rounds += 1
            for q in list(run.open_questions()):
                meta = run.question_meta.get(q.id, {})
                ans = rep_mod.answer(q, meta, scenario)
                rep_log.append({"round": rounds, "question_id": q.id, "account_id": q.account_id,
                                "kind": meta.get("kind"), "field": meta.get("field"), "asked_by": meta.get("asked_by"),
                                "question": q.text, "options": q.options,
                                "answer": ans["text"], **{k: v for k, v in ans.items() if k != "text"}})
                engine.answer(run, q.id, ans["text"], rep="eval-rep")
            await _settle()
        after = run.public()
    record = {
        "meta": {
            "scenario_id": scenario_id, "split": scenario.split, "system": label, "round": round_no,
            "modes": {"system_one": "live", "system_two": system_two,
                      **({"reader": "claude"} if reader_on() else {})},
            "git_head": git_head(), "tree_dirty": tree_dirty(), "config_hash": config_hash(),
            "config": DEFAULT_CONFIG.model_dump(mode="json"), "started_at": started_at,
            "wall_seconds": round(time.monotonic() - began, 2),
            "working_seconds": round(run.working_seconds, 2),
            "working_seconds_before": round(before_working, 2),
            "rounds": rounds, "rep_policy": {"key_sure": rep_mod.KEY_SURE, "dont_know": rep_mod.DONT_KNOW},
        },
        "before": before,
        "after": after,
        "rep": rep_log,
        "audit": db.rows(run.run_id),
        "system_one_calls": recorder.calls,
    }
    return record


def save(record: dict) -> str:
    m = record["meta"]
    path = run_path(m["split"], m["scenario_id"], m["system"], m.get("round", 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, default=str))
    return str(path)


def load(split: str, scenario_id: str, system: str = "system", round_no: int = 1) -> dict | None:
    path = run_path(split, scenario_id, system, round_no)
    return json.loads(path.read_text()) if path.exists() else None
