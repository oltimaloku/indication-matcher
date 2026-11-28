"""Print the routing table for a scenario from the canned answers.

    uv run python scripts/show_routing.py SC-03      # or T-01, T-02, or an issuer name

Exits 1 if the routing differs from the scenario's expected outcomes.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rules.config import DEFAULT_CONFIG  # noqa: E402
from app.rules.data import canned_scenario_ids, load_buyers, load_canned_answers, load_scenarios  # noqa: E402
from app.rules.questions import propose_questions  # noqa: E402
from app.rules.routing import route  # noqa: E402


def find_scenario(key: str):
    scenarios = load_scenarios()
    if key in scenarios:
        return scenarios[key]
    for s in scenarios.values():
        if s.indication.issuer.lower() == key.lower():
            return s
    sys.exit(f"Unknown scenario {key!r}. Known: {', '.join(scenarios)}")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    scenario = find_scenario(sys.argv[1])
    if scenario.id not in canned_scenario_ids():
        sys.exit(f"{scenario.id} has no canned answers. Canned: {', '.join(canned_scenario_ids())}")

    buyers = list(load_buyers())
    ind = scenario.indication
    evaluations = route(ind, buyers, load_canned_answers(scenario.id), DEFAULT_CONFIG)

    print(f"{scenario.id} · {scenario.title} ({scenario.split})")
    print(
        f"{ind.issuer} · {ind.quantity:,} {ind.share_type} at US${ind.pps:,.2f} = US${ind.total_value_usd:,.0f} · "
        f"{ind.transaction_type} · partial fills {'yes' if ind.partial_fill_allowed else 'no'}"
        + (f" (min US${ind.min_partial_usd:,.0f})" if ind.min_partial_usd else "")
    )
    print()
    header = f"{'#':>2}  {'account':<11} {'name':<30} {'status':<10} {'score':>5} {'minconf':>7} {'alloc US$':>11} {'shares':>6}  reason / flags"
    print(header)
    print("-" * len(header))
    for e in evaluations:
        alloc = f"{e.allocation_usd:,.0f}" if e.allocation_usd else ""
        shares = f"{e.allocation_shares:,}" if e.allocation_shares else ""
        score = f"{e.score:.1f}" if e.score is not None else ""
        conf = f"{e.min_confidence:.2f}" if e.min_confidence is not None else ""
        note = "; ".join(e.reasons) + (f"  [{', '.join(e.flags)}]" if e.flags else "")
        print(f"{e.rank or '':>2}  {e.account_id:<11} {e.account_name[:30]:<30} {e.status:<10} {score:>5} {conf:>7} {alloc:>11} {shares:>6}  {note}")

    allocated = sum(e.allocation_usd or 0 for e in evaluations)
    print(f"\nAllocated US${allocated:,.0f} of US${ind.total_value_usd:,.0f}")

    questions = propose_questions(ind, buyers, evaluations, DEFAULT_CONFIG)
    print(f"\nQuestions for the rep ({len(questions)}):")
    for q in questions:
        print(f"- [{q.id}] {q.text}\n    quote: \"{q.quote}\"\n    {q.changes}\n    options: {' / '.join(q.options)}")

    got = {s: sorted(e.account_id for e in evaluations if e.status == s) for s in ("suggested", "needs_look", "excluded")}
    want = {"suggested": sorted(scenario.expected_suggested), "needs_look": sorted(scenario.expected_needs_look),
            "excluded": sorted(scenario.expected_excluded)}
    diffs = [f"{s}: expected {want[s]}, got {got[s]}" for s in want if want[s] != got[s]]
    print("\nExpected outcomes: " + ("MATCH" if not diffs else "MISMATCH\n  " + "\n  ".join(diffs)))
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
