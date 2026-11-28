"""Compare Clef-flash and Clef as the buyer judge on the two tuning scenarios (T-01, T-02).

    uv run python scripts/compare_clef.py

For each model and scenario: judge every buyer, route through `app.rules.route`, and print agreement
with the expected outcomes, mean and lowest confidence per question, fan-out seconds and cost.
A second run is served from the cache (calls = 0). The six reported scenarios are never run here.

Also prints a diagnostic route ("top-p") where each choice/score confidence is the top option's
probability instead of Clef's own confidence, to show how much the 0.62 gate depends on that scale.
"""

from __future__ import annotations

import asyncio
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import QUESTION_TYPES, ClefAnswer  # noqa: E402
from app.rules.data import load_buyers, load_scenarios  # noqa: E402
from app.rules.routing import route  # noqa: E402
from app.system_one import JudgeResult, judge_buyers, spent_usd  # noqa: E402

MODELS = ["clef-flash", "clef"]


def expected_status(scenario, account_id: str) -> str:
    if account_id in scenario.expected_suggested:
        return "suggested"
    if account_id in scenario.expected_needs_look:
        return "needs_look"
    if account_id in scenario.expected_excluded:
        return "excluded"
    return "not_a_fit"


def top_p_answers(raw: dict) -> dict[str, ClefAnswer]:
    out = {}
    for q, kind in QUESTION_TYPES.items():
        r = raw[q]
        if kind == "noul":
            out[q] = ClefAnswer.from_noul(r["noul"])
        elif kind == "choice":
            out[q] = ClefAnswer.from_choice(r["probabilities"])
        else:
            out[q] = ClefAnswer.from_score({str(k): v for k, v in r["probabilities"].items()})
    return out


def score_routing(scenario, buyers, answers) -> dict:
    evals = route(scenario.indication, buyers, answers)
    got = {e.account_id: e.status for e in evals}
    agree = sum(got[b.account_id] == expected_status(scenario, b.account_id) for b in buyers)
    wrong = [
        f"{e.account_id} {expected_status(scenario, e.account_id)}->{e.status}"
        + (f" ({e.score:.0f})" if e.score is not None else "")
        for e in evals
        if e.status != expected_status(scenario, e.account_id)
    ]
    suggested = {a for a, s in got.items() if s == "suggested"}
    exp = set(scenario.expected_suggested)
    return {
        "agree": agree,
        "n": len(buyers),
        "suggested_hits": len(suggested & exp),
        "suggested_n": len(suggested),
        "expected_n": len(exp),
        "wrong": wrong,
    }


async def main() -> int:
    scenarios = load_scenarios()
    buyers = list(load_buyers())
    tuning = [s for s in scenarios.values() if s.split == "tune"]
    print(f"Spent before: US${spent_usd():.4f}\n")
    rows = []
    for scenario in tuning:
        for model in MODELS:
            result: JudgeResult = await judge_buyers(scenario.indication, buyers, model=model, as_of=scenario.as_of)
            documented = score_routing(scenario, buyers, result.answers_by_account)
            top_p = score_routing(scenario, buyers, {a: top_p_answers(r) for a, r in result.raw.items()})
            conf = {
                q: [ans[q].confidence for ans in result.answers_by_account.values()] for q in QUESTION_TYPES
            }
            rows.append((scenario.id, model, result, documented, top_p, conf))

    print("Agreement with expected outcomes (all 30 buyers; suggested = hits / predicted / expected)\n")
    print(f"{'scen':5} {'model':10} {'agree':>6} {'suggested':>10} {'top-p agree':>11} {'top-p sugg':>10} "
          f"{'calls':>5} {'cached':>6} {'tokens':>7} {'US$':>8} {'secs':>5} fail")
    for sid, model, r, d, t, _ in rows:
        print(
            f"{sid:5} {model:10} {d['agree']:>3}/{d['n']} "
            f"{d['suggested_hits']:>3}/{d['suggested_n']}/{d['expected_n']:<4} "
            f"{t['agree']:>8}/{t['n']} {t['suggested_hits']:>4}/{t['suggested_n']}/{t['expected_n']:<3} "
            f"{r.usage.calls:>5} {r.usage.cached_calls:>6} {r.usage.input_tokens:>7} {r.usage.cost_usd:>8.5f} "
            f"{r.usage.seconds:>5.2f} {len(r.failures)}"
        )

    print("\nConfidence per question, mean / lowest (as documented: noul max(p,1-p), choice/score Clef's own)\n")
    print(f"{'scen':5} {'model':10} " + " ".join(f"{q[:14]:>14}" for q in QUESTION_TYPES))
    for sid, model, _, _, _, conf in rows:
        cells = [f"{statistics.mean(v):.2f}/{min(v):.2f}" if v else "-" for v in conf.values()]
        print(f"{sid:5} {model:10} " + " ".join(f"{c:>14}" for c in cells))

    print("\nWhere routing differs from expected (documented confidence | top-p)\n")
    for sid, model, _, d, t, _ in rows:
        print(f"{sid} {model}:\n  documented: {', '.join(d['wrong']) or 'none'}\n  top-p:      {', '.join(t['wrong']) or 'none'}")

    totals = {m: sum(r.usage.cost_usd for _, mm, r, *_ in rows if mm == m) for m in MODELS}
    print(f"\nCost this run: " + ", ".join(f"{m} US${c:.5f}" for m, c in totals.items()))
    print(f"Network calls this run: {sum(r.usage.calls for _, _, r, *_ in rows)}; spent total: US${spent_usd():.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
