"""Run one scenario end to end from the command line.

    uv run python scripts/run_scenario.py SC-03 --canned --answer first
    uv run python scripts/run_scenario.py SC-03 --answer first            # agent live, System One live or canned
    uv run python scripts/run_scenario.py T-02 --system-one canned --answer first --save-replay

--canned is System One canned and System Two scripted: no model call at all.
--answer first answers every question with its first option; none leaves the run waiting and stops there.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app import db  # noqa: E402
from app.runs import engine, replay  # noqa: E402


async def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("scenario")
    p.add_argument("--canned", action="store_true", help="System One canned and System Two scripted")
    p.add_argument("--system-one", choices=["live", "canned"])
    p.add_argument("--system-two", choices=["agent", "scripted"])
    p.add_argument("--answer", choices=["first", "none"], default="first")
    p.add_argument("--save-replay", action="store_true")
    p.add_argument("--events", action="store_true", help="print every event")
    a = p.parse_args()
    one = a.system_one or ("canned" if a.canned else None)
    two = a.system_two or ("scripted" if a.canned else None)
    run = engine.create_run(scenario_id=a.scenario, system_one=one, system_two=two)
    print(f"run {run.run_id}  scenario {a.scenario}  system one {run.system_one_mode}  system two {run.system_two_mode}")
    await engine.run_segment(run, "start")
    rounds = 0
    while run.status == "asking" and a.answer == "first" and rounds < 3:
        rounds += 1
        for q in run.open_questions():
            print(f"\nQUESTION {q.id}: {q.text}\n  quote: {q.quote}\n  changes: {q.changes}\n  options: {q.options}"
                  f"\n  → answering {q.options[0]!r}")
            engine.answer(run, q.id, q.options[0], rep="cli")
        # the answer spawns a background segment; wait for it
        while engine._tasks:
            await asyncio.gather(*list(engine._tasks))
    if run.status == "done":
        first = next(iter(run.evaluations), None)
        if first is not None and first.status in ("suggested", "needs_look"):
            engine.act(run, first.account_id, "approve", rep="cli")
    show(run)
    if a.save_replay and run.status == "done":
        print("replay saved:", replay.save(run))
    return 0 if run.status in ("done", "asking") else 1


def show(run) -> None:
    if a_events := run.events:
        print("\nEVENTS (last 12)")
        for ev in a_events[-12:]:
            print(f"  {ev['t']:7.2f}s  {ev['step']:<7} {ev['text'][:150]}")
    print(f"\nSTATUS {run.status}" + (f"  ERROR {run.error}" if run.error else ""))
    print("\nBUYERS (not excluded)")
    for e in run.evaluations:
        if e.status == "excluded":
            continue
        score = f"{e.score:5.1f}" if e.score is not None else "    -"
        alloc = f"{e.allocation_usd:>12,.0f}" if e.allocation_usd else " " * 12
        print(f"  {e.account_id}  {e.account_name[:28]:<28} {e.status:<10} {score} {alloc}  {(e.reasons or [''])[0][:90]}")
    excluded = [e.account_id for e in run.evaluations if e.status == "excluded"]
    print(f"  excluded ({len(excluded)}): {', '.join(excluded)}")
    print("\nQUESTIONS")
    for q in run.questions:
        print(f"  {q.id}: {q.text}  → answer {q.answer!r}, mapped to {run.question_meta.get(q.id, {}).get('mapped_to')!r}")
    if run.drafts:
        aid, d = next(iter(run.drafts.items()))
        print(f"\nDRAFTS {len(run.drafts)}: " + ", ".join(
            f"{k} ({v.for_status}, {'pass' if v.public()['checks_pass'] else 'FAIL'}, attempts {v.attempts})"
            for k, v in run.drafts.items()))
        print(f"\nONE DRAFT ({aid}, {d.for_status})\n  brief:")
        for line in d.brief:
            print("   -", line)
        print(f"  subject: {d.subject}\n  body:")
        print(textwrap.indent(d.body, "    "))
        print("  checks: " + ", ".join(f"{n}={'pass' if c['pass'] else 'FAIL'}" for n, c in d.checks.items()))
    if run.summary:
        print("\nSUMMARY", run.summary)
    print("\nUSAGE", {"system_one": run.usage_one.public(), "system_two": run.usage_two.public()},
          f"working seconds {run.working_seconds:.1f}")
    counts: dict[str, int] = {}
    for row in db.rows(run.run_id):
        counts[row["kind"]] = counts.get(row["kind"], 0) + 1
    print("AUDIT ROWS", counts)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
