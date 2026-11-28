"""Run or re-score the eval.

    uv run python scripts/run_eval.py --split report              # re-score the saved runs: no model call
    uv run python scripts/run_eval.py --split tune                # the same for the tuning scenarios
    uv run python scripts/run_eval.py --split report --stage after
    uv run python scripts/run_eval.py --split tune --live         # live runs (System One live, agent live)
    uv run python scripts/run_eval.py --split report --live       # refuses on a dirty tree or existing runs
    uv run python scripts/run_eval.py --split report --baseline   # also score the Pure-Claude baseline runs
    uv run python scripts/run_eval.py --split report --round 2 --live   # worker L's second round, beside H's

Rounds: round 1 is H's frozen run (data/eval_runs/report/), round 2 is worker L's run after the rule and prompt
fixes (data/eval_runs/report-r2/). Re-scoring the report split re-scores every round that has runs and writes one
eval_results.json: the top level is the latest round, and `rounds` holds each round whole. The Pure-Claude baseline
is round 1's (its inputs did not change) and is shown beside every round.

Scoring reads only `backend/data/eval_runs/`; the report split also writes `backend/data/eval_results.json`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.evals import measures, report, runner  # noqa: E402
from app.evals.common import tree_dirty  # noqa: E402
from app.rules.data import load_scenarios  # noqa: E402


ROUNDS = (1, 2, 3, 4)
ROUND_NOTES = {
    2: {"_note": "Round 2, run by worker L after the rule and prompt fixes (ticket size as a rule, open doubts go "
                 "to needs a human look, the agent settles doubts the notes state). These six scenarios were NOT "
                 "unseen when the fixes were written: the fixes were prompted by round 1's SC-01 misses and by "
                 "live chat runs on SC-01. Nothing was tuned after seeing round 2. Synthetic data, one run each. "
                 "See docs/handovers/l-backend-fixes.md.",
        "round": 2},
    3: {"_note": "Round 3, run by worker O after the split fix (no piece below a buyer's own minimum ticket; a buyer "
                 "left out only by that gets exactly their minimum when a higher-placed buyer can give it up; a "
                 "suggested buyer with no valid piece is shown with no allocation and a reason). The split never "
                 "changes a status, so routing measures can move only through the agent's own variance between runs. "
                 "These six scenarios were NOT unseen: they have been run in rounds 1 and 2, and the split fix was "
                 "prompted by round 2's SC-01 and SC-03 splits. Synthetic data, one run each. "
                 "See docs/handovers/o-gaps-backend.md.",
        "round": 3},
    4: {"_note": "Round 4, run by worker T with the second-stage reader on (JUDGE_READER=claude): stage one is "
                 "unchanged (hard rules, Clef-flash on every buyer, the rules); then one Claude call reads the full "
                 "notes of a shortlist of buyers and answers the same six questions with a quote that code checks "
                 "word for word; the rules, score and split run on the merged answers. Tuned on T-01 and T-02 only. "
                 "These six scenarios were NOT unseen: they were run in rounds 1 to 3, and the design came from "
                 "those rounds' results. Synthetic data, one run each. See docs/handovers/t-filter-then-read.md.",
        "round": 4},
}


def fmt(x, pct=False):
    if x is None:
        return "—"
    return f"{x:.2f}"


def print_table(scored: list[dict], stage: str) -> None:
    print(f"\nStage: {stage}")
    print(f"{'scen':6} {'P@3':>9} {'R@5':>9} {'look prec':>10} {'agree':>6} {'hard':>5} {'read':>5} "
          f"{'drafts 1st/final':>16} {'secs':>6} {'S1 US$':>8} {'S2 US$':>7} {'calls':>5} {'asked/ans':>9}")
    for x in scored:
        r = x[stage]
        d = x["drafts"]
        u = x["usage"]
        q = x["questions"]
        print(f"{x['scenario_id']:6} {r['p3_hits']}/{r['p3_den']}={fmt(r['precision_at_3']):>4} "
              f"{r['r5_hits']}/{r['r5_den']}={fmt(r['recall_at_5']):>4} "
              f"{r['needs_look_hits']}/{r['needs_look_n']:<8} {r['agree']:>3}/{r['n_buyers']:<2} "
              f"{'yes' if r['hard_case_caught'] else 'NO':>5} {x['reading']['right']}/{x['reading']['present']:<3} "
              f"{d['first_pass']}/{d['n']} {d['final_pass']}/{d['n']:<9} {u['seconds']:>6.1f} "
              f"{u['system_one']['cost_usd']:>8.5f} {u['system_two']['cost_usd']:>7.3f} {u['model_calls']:>5} "
              f"{q['asked']}/{q['answered']:<6}")
        for m in r["misses"]:
            print(f"         miss {m['account_id']} expected {m['expected']} got {m['predicted']}"
                  + (f" ({m['score']:.0f})" if m["score"] is not None else "") + f": {m['reason'][:110]}")
    p = measures.pooled(scored, stage)
    print(f"pooled  P@3 {p['p3']}={fmt(p['precision_at_3'])} (strict {fmt(p['precision_at_3_strict'])})  "
          f"R@5 {p['r5']}={fmt(p['recall_at_5'])}  needs-look {p['needs_look']}  agree {p['agree']}  "
          f"hard cases {p['hard_cases_caught']}/{p['hard_cases_total']}")


async def live(ids: list[str], split: str, system_two: str, label: str, rerun: bool, round_no: int) -> None:
    if split == "report" and not rerun:
        if tree_dirty():
            raise SystemExit("Refusing a live report run: the tree has uncommitted changes in app/, scripts/ or data/.")
        existing = [i for i in ids if runner.load(split, i, label, round_no)]
        if existing:
            raise SystemExit(f"Refusing: report runs already exist for {', '.join(existing)}. Use --rerun "
                             "only after a crash fix, and say so in the hand-over.")
    for sid in ids:
        print(f"running {sid} ({label}) …", flush=True)
        if label.startswith("baseline"):
            from app.evals import baseline  # noqa: PLC0415

            record = await baseline.run_scenario(sid, rules="today" if label == "baseline_today" else "round1")
        else:
            record = await runner.run_scenario(sid, system_two=system_two, label=label, round_no=round_no)
        print("  saved", runner.save(record), record["after"]["status"], record["after"].get("error") or "", flush=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["tune", "report"], default="report")
    p.add_argument("--stage", choices=["before", "after", "both"], default="both")
    p.add_argument("--live", action="store_true", help="make new live runs before scoring")
    p.add_argument("--rerun", action="store_true", help="allow overwriting saved report runs (crash fixes only)")
    p.add_argument("--baseline", action="store_true", help="the Pure-Claude baseline instead of the system")
    p.add_argument("--baseline-today", action="store_true",
                   help="the Pure-Claude baseline told today's rules (round 4, worker T)")
    p.add_argument("--system-two", choices=["agent", "scripted"], default="agent")
    p.add_argument("--scenario", action="append", help="limit to these scenario ids")
    p.add_argument("--round", type=int, choices=list(ROUNDS), default=None,
                   help="which round to run or print (default: the latest round with runs; the baseline is round 1)")
    a = p.parse_args()
    scenarios = load_scenarios()
    ids = [s.id for s in scenarios.values() if s.split == a.split]
    if a.scenario:
        ids = [i for i in ids if i in a.scenario]
    label = ("baseline_today" if a.baseline_today else "baseline" if a.baseline
             else ("system" if a.system_two == "agent" else "scripted"))
    rounds = [n for n in ROUNDS if any(runner.load(a.split, i, label, n) for i in ids)] or [1]
    round_no = 1 if a.baseline else 4 if a.baseline_today else (a.round or rounds[-1])
    if a.live and round_no == 4 and label == "system":
        from app.runs.reader import enabled  # noqa: PLC0415

        if not enabled():
            raise SystemExit("Round 4 is the reader round: set JUDGE_READER=claude.")
    if a.live:
        asyncio.run(live(ids, a.split, a.system_two, label, a.rerun, round_no))
        rounds = sorted({*rounds, round_no})
    print(f"round {round_no}")
    records = [(runner.load(a.split, i, label, round_no), scenarios[i]) for i in ids]
    missing = [s.id for r, s in records if r is None]
    if missing:
        print("no saved run for:", ", ".join(missing))
    records = [(r, s) for r, s in records if r is not None]
    scored = [measures.score_run(r, s) for r, s in records]
    for st in (["before", "after"] if a.stage == "both" else [a.stage]):
        print_table(scored, st)
    for x in scored:
        for f in x["drafts"]["no_advice_or_seller_failures"]:
            print(f"draft check failure {x['scenario_id']} {f['account_id']} attempt {f['attempt']} {f['check']}: {f['result']}")
        for w in x["reading"]["wrong"]:
            print(f"reading miss {x['scenario_id']} {w['field']}: read {w['read']!r} (conf {w['confidence']}), truth {w['truth']!r}")
    if a.split == "report" and not a.scenario and scored:
        tuning = [s.id for s in scenarios.values() if s.split == "tune"]
        base = None
        if not label.startswith("baseline"):
            base_records = [(runner.load("report", i, "baseline"), scenarios[i]) for i in ids]
            base_records = [(r, s) for r, s in base_records if r is not None]
            if base_records:
                bs = [measures.score_run(r, s) for r, s in base_records]
                base = {"stages": {"before": measures.pooled(bs, "before"), "after": measures.pooled(bs, "after")},
                        "scenarios": [{"scenario_id": x["scenario_id"], "predicted_suggested": x["before"]["predicted_suggested"],
                                       "predicted_needs_look": x["before"]["predicted_needs_look"],
                                       "hard_case_caught": x["before"]["hard_case_caught"], "usage": x["usage"],
                                       "misses": x["before"]["misses"]} for x in bs]}
            by_round = {}
            for n in rounds:
                recs = [(runner.load("report", i, label, n), scenarios[i]) for i in ids]
                recs = [(r, s) for r, s in recs if r is not None]
                if len(recs) != len(ids):
                    print(f"round {n} is incomplete ({len(recs)}/{len(ids)} runs); not written")
                    continue
                sc = [measures.score_run(r, s) for r, s in recs]
                by_round[n] = report.build(sc, scenarios, records=recs, tuning_ids=tuning, baseline=base,
                                           extra=ROUND_NOTES.get(n))
            if by_round:
                latest = max(by_round)
                result = dict(by_round[latest])
                if len(by_round) > 1:
                    result["rounds"] = {str(n): r for n, r in sorted(by_round.items())}
                    result["current_round"] = latest
                # The stricter hard-case count (every trap buyer the scenario names), beside each round's frozen one.
                strict = {"definition": "measures.stricter_hard_case: every buyer a scenario's hard_case text names "
                                        "lands as expected (added by worker L; H counted it by hand in round 1)",
                          "rounds": {}}
                for n in by_round:
                    recs = [(runner.load("report", i, label, n), scenarios[i]) for i in ids]
                    strict["rounds"][str(n)] = {st: measures.stricter_hard_cases(recs, st) for st in ("before", "after")}
                if base_records:
                    strict["baseline"] = {"before": measures.stricter_hard_cases(base_records, "before")}
                today = [(runner.load("report", i, "baseline_today", 4), scenarios[i]) for i in ids]
                today = [(r, s) for r, s in today if r is not None]
                if len(today) == len(ids):  # round 4: the baseline told today's rules, run once and not tuned
                    ts = [measures.score_run(r, s) for r, s in today]
                    result["baseline_today_rules"] = {
                        "_note": "The Pure-Claude baseline re-run once in round 4 with today's rules in its prompt "
                                 "(the ticket rule and the open-doubt rule, added after round 1). Not tuned. "
                                 "`baseline` above is round 1's, told the old rules.",
                        "stages": {"before": measures.pooled(ts, "before"), "after": measures.pooled(ts, "after")},
                        "scenarios": [{"scenario_id": x["scenario_id"],
                                       "predicted_suggested": x["before"]["predicted_suggested"],
                                       "predicted_needs_look": x["before"]["predicted_needs_look"],
                                       "hard_case_caught": x["before"]["hard_case_caught"], "usage": x["usage"],
                                       "misses": x["before"]["misses"]} for x in ts]}
                    strict["baseline_today_rules"] = {"before": measures.stricter_hard_cases(today, "before")}
                result["hard_cases_stricter"] = strict
                print("\nwrote", report.write(result), f"(top level: round {latest})")
                print("headline", result["headline"])
                print("model probabilities", {k: v for k, v in result["model_probabilities"].items() if k != "note"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
