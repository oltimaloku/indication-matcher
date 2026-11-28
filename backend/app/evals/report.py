"""Aggregate the scored runs into `data/eval_results.json`, in the shape of the frontend's `EvalResult` mock
(`frontend/src/mocks/types.ts`), with extra keys added beside E's (never renamed).

The headline and the scenario rows use the **before any rep answer** stage, the worse-or-equal of the two by
design (owner default: report the worse number). Both stages are under `stages`, and each row has `after`.
The draft pass rate in the headline is the first-write rate.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from app.evals import measures
from app.evals.common import RESULTS_PATH
from app.models import Scenario
from app.rules.data import load_buyers

HEADLINE_STAGE = "before"


def _row(s: dict, scenario: Scenario, stage: str) -> dict:
    r = s[stage]
    return {
        "scenario_id": scenario.id, "issuer": scenario.indication.issuer, "title": scenario.title,
        "expected_suggested": scenario.expected_suggested, "predicted_suggested": r["predicted_suggested"],
        "expected_needs_look": scenario.expected_needs_look, "predicted_needs_look": r["predicted_needs_look"],
        "hard_case": r["hard_case"], "hard_case_caught": r["hard_case_caught"],
        "latency_seconds": s["usage"]["seconds"], "cost_usd": s["usage"]["cost_usd"],
    }


def build(scored: list[dict], scenarios: dict[str, Scenario], *, records: list[tuple[dict, Scenario]],
          tuning_ids: list[str], extra: dict | None = None, baseline: list[dict] | None = None) -> dict:
    n = len(scored)
    drafts_n = sum(x["drafts"]["n"] for x in scored)
    first = sum(x["drafts"]["first_pass"] for x in scored)
    final = sum(x["drafts"]["final_pass"] for x in scored)
    secs = [x["usage"]["seconds"] for x in scored]
    cost = [x["usage"]["cost_usd"] for x in scored]
    stages = {st: measures.pooled(scored, st) for st in ("before", "after")}
    head = stages[HEADLINE_STAGE]
    rows = []
    for x in scored:
        sc = scenarios[x["scenario_id"]]
        row = _row(x, sc, HEADLINE_STAGE)
        row["after"] = _row(x, sc, "after") | {k: x["after"][k] for k in (
            "precision_at_3", "recall_at_5", "needs_look_precision", "agree", "misses", "hard_case_checks")}
        row["before"] = {k: x["before"][k] for k in (
            "precision_at_3", "precision_at_3_strict", "recall_at_5", "needs_look_precision", "agree", "misses",
            "hard_case_checks", "evaluated")}
        row["status"] = x["status"]
        row["error"] = x["error"]
        row["reading"] = {"right": x["reading"]["right"], "present": x["reading"]["present"],
                          "wrong": x["reading"]["wrong"]}
        row["drafts"] = {k: x["drafts"][k] for k in ("n", "first_pass", "final_pass", "drafts",
                                                     "no_advice_or_seller_failures")}
        row["usage"] = x["usage"]
        row["questions"] = x["questions"]
        rows.append(row)
    out = {
        "_note": "Real eval run by worker H (backend/app/evals). Synthetic data: 30 synthetic buyers and synthetic "
                 "prices; the same author wrote the data and the expected outcomes. Six reported scenarios, one "
                 "live run each. See docs/handovers/h-eval.md.",
        "run_at": max(x["meta"]["started_at"] for x in scored) if scored else None,
        "names": {b.account_id: b.account_name for b in load_buyers()},
        "tuning_scenarios": tuning_ids,
        "report_scenarios": [x["scenario_id"] for x in scored],
        "headline": {
            "precision_at_3": head["precision_at_3"],
            "recall_at_5": head["recall_at_5"],
            "hard_cases_caught": head["hard_cases_caught"],
            "hard_cases_total": head["hard_cases_total"],
            "draft_check_pass_rate": round(first / drafts_n, 4) if drafts_n else None,
            "median_latency_seconds": round(statistics.median(secs), 1) if secs else None,
            "cost_per_indication_usd": round(sum(cost) / n, 4) if n else None,
        },
        "headline_stage": HEADLINE_STAGE,
        "stages": stages,
        "drafts": {"n": drafts_n, "first_pass": first, "final_pass": final,
                   "first_pass_rate": round(first / drafts_n, 4) if drafts_n else None,
                   "final_pass_rate": round(final / drafts_n, 4) if drafts_n else None},
        "reading": {"right": sum(x["reading"]["right"] for x in scored),
                    "present": sum(x["reading"]["present"] for x in scored)},
        "usage": {
            "mean_seconds": round(statistics.mean(secs), 1) if secs else None,
            "system_one_cost_usd_per_indication": round(sum(x["usage"]["system_one"]["cost_usd"] for x in scored) / n, 5) if n else None,
            "system_two_cost_usd_per_indication": round(sum(x["usage"]["system_two"]["cost_usd"] for x in scored) / n, 4) if n else None,
            "system_one_calls": sum(x["usage"]["system_one"]["calls"] for x in scored),
            "system_two_turns": sum(x["usage"]["system_two"]["turns"] for x in scored),
            "system_two_cost_note": "Agent SDK total_cost_usd: an API-price equivalent; the runs used the owner's subscription",
        },
        "model_probabilities": (table := measures.confidence_table(records))
        | {"note": f"Not a calibration study: {table['n_buyers']} judged buyers from six synthetic scenarios, "
                   "one run each." + (f" {table['left_out_reader_answers']} buyers with an answer from the "
                                      "second-stage reader are left out: its stated confidence is not a probability."
                                      if table.get("left_out_reader_answers") else "")},
        "baseline": baseline,
        "scenarios": rows,
        "measure_definitions": "backend/app/evals/measures.py (module docstring)",
    }
    read = [x["usage"]["reader"] for x in scored if x["usage"].get("reader")]
    if read:  # round 4 on: the second-stage reader's own figures
        out["usage"]["reader"] = {
            "cost_usd_per_indication": round(sum(r["cost_usd"] for r in read) / n, 4),
            "turns": sum(r["turns"] for r in read), "calls": sum(r["calls"] for r in read),
            "mean_seconds": round(statistics.mean(r["seconds"] for r in read), 1),
            "buyers_read": sum(r["buyers_read"] for r in read),
            "buyers_read_before": sum(r["buyers_read_before"] for r in read),
            "answers_changed": sum(r["answers_changed"] for r in read),
            "answers_dropped": sum(r["answers_dropped"] for r in read),
            "note": "One Claude call per read, through the Agent SDK; total_cost_usd is an API-price equivalent on "
                    "the owner's subscription"}
    if extra:
        out.update(extra)
    return out


def write(result: dict) -> str:
    RESULTS_PATH.write_text(json.dumps(result, indent=1, default=str) + "\n")
    return str(RESULTS_PATH)
