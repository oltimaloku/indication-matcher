"""Tune the second-stage reader on the two tuning scenarios only (T-01, T-02).

    uv run python -m app.evals.tune_reader --read     # one live reader call per tuning scenario, on a wide shortlist
    uv run python -m app.evals.tune_reader            # the offline sweep over the saved replies (no model call)

Stage one is System One live (Clef-flash answers come from the cache when the same call was made before). The
reader is called once per scenario on every buyer that passes the hard rules and the ticket rule, so any narrower
shortlist can be swept offline from the same replies. Output: `data/eval_runs/tune/reader_replies.json` and
`data/eval_runs/tune/reader_sweep.txt`.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import sys
from pathlib import Path

from app.evals.common import RUNS_DIR, expected_status
from app.rules import hard_rules
from app.rules import reader as rr
from app.rules.config import DEFAULT_CONFIG, ReaderConfig
from app.rules.data import load_buyers, load_scenarios
from app.rules.routing import evaluate_buyer, route

os.environ["CRM_OVERLAY"] = "off"
TUNING = ("T-01", "T-02")
OUT = RUNS_DIR / "tune"
REPLIES = OUT / "reader_replies.json"


async def stage_one(sid: str) -> tuple:
    from app.runs.providers import Provider  # noqa: PLC0415

    scenario = load_scenarios()[sid]
    ind = scenario.indication
    buyers = list(load_buyers())
    passing = [b for b in buyers if not hard_rules.hard_rule_reasons(ind, b, DEFAULT_CONFIG)]
    judging = await Provider("live").judge(ind, passing, scenario)
    return scenario, buyers, passing, judging.answers


async def read_all() -> None:
    from app.runs import reader  # noqa: PLC0415

    saved = {}
    for sid in TUNING:
        scenario, _buyers, passing, answers = await stage_one(sid)
        wide = ReaderConfig(score_margin=100, large_min_interest=0.0, max_buyers=40)
        items = [(b.account_id, evaluate_buyer(scenario.indication, b, answers.get(b.account_id), DEFAULT_CONFIG), b)
                 for b in passing]
        keys = rr.to_read(rr.shortlist(items, DEFAULT_CONFIG, wide))
        by_id = {b.account_id: b for b in passing}
        replies, usage, error, raw = await reader.call([(k, scenario.indication, by_id[k], scenario.as_of)
                                                        for k in keys])
        print(sid, "read", len(keys), "buyers", usage, error or "")
        saved[sid] = {"read": keys, "replies": replies, "usage": usage, "error": error, "raw": raw}
    OUT.mkdir(parents=True, exist_ok=True)
    REPLIES.write_text(json.dumps(saved, indent=1))


def agree(scenario, buyers, answers) -> tuple[int, int, list[str]]:
    routed = route(scenario.indication, buyers, answers, DEFAULT_CONFIG)
    misses = [f"{e.account_id} want {expected_status(scenario, e.account_id)} got {e.status} ({e.score or 0:.0f})"
              for e in routed if e.status != expected_status(scenario, e.account_id)]
    return len(routed) - len(misses), len(routed), misses


async def sweep() -> None:
    saved = json.loads(REPLIES.read_text())
    lines = []
    base = {}
    data = {}
    for sid in TUNING:
        scenario, buyers, passing, answers = await stage_one(sid)
        data[sid] = (scenario, buyers, passing, answers)
        a, n, misses = agree(scenario, buyers, answers)
        base[sid] = a
        lines.append(f"{sid} stage one only: {a}/{n} agree; misses: {misses}")
    grid = {
        "score_margin": [0, 5, 10, 15],
        "large_min_interest": [0.2, 0.3, 0.5, 1.01],
        "weights": [(0.90, 0.72, 0.55), (0.95, 0.80, 0.60), (0.85, 0.72, 0.50), (0.90, 0.75, 0.65)],
    }
    lines.append("\nscore_margin large_min_interest weights(high,medium,low) -> agree per scenario, read per scenario")
    for margin, interest, w in itertools.product(*grid.values()):
        cfg = ReaderConfig(score_margin=margin, large_min_interest=interest,
                           confidence_weight={"high": w[0], "medium": w[1], "low": w[2]})
        row = []
        for sid in TUNING:
            scenario, buyers, passing, answers = data[sid]
            items = [(b.account_id, evaluate_buyer(scenario.indication, b, answers.get(b.account_id), DEFAULT_CONFIG),
                      b) for b in passing]
            keys = [k for k in rr.to_read(rr.shortlist(items, DEFAULT_CONFIG, cfg)) if k in saved[sid]["read"]]
            notes = {b.account_id: b.crm_notes for b in passing}
            merged, _trail = rr.merge({k: answers[k] for k in keys if k in answers},
                                      {k: saved[sid]["replies"].get(k, {}) for k in keys}, notes, cfg)
            full = {**answers, **merged}
            a, n, misses = agree(scenario, buyers, full)
            row.append((a, n, len(keys), misses))
        lines.append(f"{margin:>4} {interest:>5} {w} -> " + "  ".join(f"{sid} {a}/{n} read {k}"
                                                                    for sid, (a, n, k, _m) in zip(TUNING, row))
                     + "  | misses: " + "; ".join(m for r in row for m in r[3]))
    text = "\n".join(lines)
    (OUT / "reader_sweep.txt").write_text(text + "\n")
    print(text)


def main() -> int:
    from dotenv import load_dotenv  # noqa: PLC0415

    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
    p = argparse.ArgumentParser()
    p.add_argument("--read", action="store_true")
    a = p.parse_args()
    if a.read:
        asyncio.run(read_all())
    asyncio.run(sweep())
    return 0


if __name__ == "__main__":
    sys.exit(main())
