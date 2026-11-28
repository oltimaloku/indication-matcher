"""The tuning sweep: T-01 and T-02 only, System One live (cached after the first run), rules only, no agent.

For each confidence source (Clef's own, or the top probability) and each `low_confidence` value, route the
same live Clef-flash answers and report:

- agreement with every expected status (30 buyers per scenario),
- the "needs a human look" group: its size and how many of it were expected there,
- the large-buyer gate share: of the large, interested buyers that the score did not suggest and no confident
  mismatch dropped, the share whose low-confidence condition is true. Near 100% means the gate does not
  discriminate: every such buyer lands in needs a human look whatever its answers say.

    uv run python -m app.evals.tune
"""

from __future__ import annotations

import asyncio

from app.evals.common import expected_status
from app.rules import score as score_mod
from app.rules.config import DEFAULT_CONFIG, RulesConfig
from app.rules.data import load_scenarios
from app.rules.routing import is_large, is_not_ready, route
from app.runs import engine

TUNE_IDS = ("T-01", "T-02")
SOURCES = ("clef", "top_probability")
LOW_CONFIDENCE = (0.40, 0.50, 0.55, 0.62, 0.70, 0.75, 0.80, 0.85, 0.90)


async def judged(scenario_id: str):
    """One scripted run to the first question: the live reading and the live Clef-flash answers."""
    run = engine.create_run(scenario_id=scenario_id, system_one="live", system_two="scripted")
    await engine.run_segment(run, "start")
    if run.notes:
        raise RuntimeError(f"{scenario_id}: System One fell back: {run.notes}")
    return run


def gate_rows(run, cfg: RulesConfig) -> dict:
    scenario = run.scenario
    evals = route(run.indication, run.buyers_all, run.model_answers, cfg)
    by_id = {b.account_id: b for b in run.buyers_all}
    agree = sum(e.status == expected_status(scenario, e.account_id) for e in evals)
    look = [e.account_id for e in evals if e.status == "needs_look"]
    look_ok = [a for a in look if a in scenario.expected_needs_look]
    wrong = [f"{e.account_id} {expected_status(scenario, e.account_id)}->{e.status}"
             + (f" ({e.score:.0f})" if e.score is not None else "") for e in evals
             if e.status != expected_status(scenario, e.account_id)]
    # Large, interested buyers that only the gate can route: not suggested by score, not dropped by a mismatch.
    pool, low = [], []
    for e in evals:
        if e.status == "excluded" or not e.answers:
            continue
        b, a = by_id[e.account_id], e.answers
        if not is_large(b, cfg) or a["issuer_interest"].p("yes") < cfg.needs_look_min_interest:
            continue
        if score_mod.mismatch_reasons(a, cfg):
            continue
        if e.score >= cfg.suggest_min_score and not is_not_ready(a, cfg):
            continue
        pool.append(e.account_id)
        if score_mod.min_critical_confidence(a, cfg)[1] < cfg.low_confidence:
            low.append(e.account_id)
    return {"agree": agree, "n": len(evals), "look": look, "look_ok": look_ok, "wrong": wrong,
            "pool": pool, "low": low}


async def main() -> None:
    scenarios = load_scenarios()
    runs = [await judged(sid) for sid in TUNE_IDS]
    for run in runs:
        assert scenarios[run.scenario.id].split == "tune"
        print(f"{run.scenario.id}: System One {run.usage_one.public()}")
    print("\nsource           low   agree   needs-look (expected/size)   gate share (low-conf / large pool)   misses")
    for source in SOURCES:
        for low in LOW_CONFIDENCE:
            cfg = DEFAULT_CONFIG.model_copy(update={"confidence_source": source, "low_confidence": low})
            rows = [gate_rows(r, cfg) for r in runs]
            agree = sum(r["agree"] for r in rows)
            n = sum(r["n"] for r in rows)
            look = sum(len(r["look"]) for r in rows)
            ok = sum(len(r["look_ok"]) for r in rows)
            pool = sum(len(r["pool"]) for r in rows)
            lowc = sum(len(r["low"]) for r in rows)
            misses = "; ".join(f"{sid}: {', '.join(r['wrong']) or 'none'}" for sid, r in zip(TUNE_IDS, rows))
            print(f"{source:15} {low:5.2f}  {agree:>3}/{n}   {ok}/{look:<24} {lowc}/{pool:<34} {misses}")
    print("\nLarge pool per scenario at the current config:")
    for run in runs:
        r = gate_rows(run, DEFAULT_CONFIG)
        for aid in r["pool"]:
            a = next(e for e in route(run.indication, run.buyers_all, run.model_answers) if e.account_id == aid).answers
            parts = ", ".join(f"{q}: clef {a[q].confidence:.2f} / top {max(a[q].probabilities.values()):.2f} ({a[q].value})"
                              for q in DEFAULT_CONFIG.critical_questions)
            print(f"  {run.scenario.id} {aid} expected {expected_status(run.scenario, aid)}: {parts}")


if __name__ == "__main__":
    from dotenv import load_dotenv

    from app.evals.common import BACKEND

    load_dotenv(BACKEND.parent / ".env")
    asyncio.run(main())
