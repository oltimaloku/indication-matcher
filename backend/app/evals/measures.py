"""Every measure, computed from a saved raw run file and the scenario. No model call.

Definitions (frozen with the config, before any reported scenario was run):

- **Stages.** `before` is the run state when it first stops: at its first question, or at the end if it asked
  nothing. `after` is the end state, after the scripted rep's answers (`app/evals/rep.py`).
- **Precision at 3.** The predicted suggested buyers in rank order; take the first min(3, n) of them. Precision
  is the share of those in `expected_suggested`. With no suggested buyer at all it is 0 (counted as 0 of 0,
  not skipped). `precision_at_3_strict` divides by 3 always, so a scenario with two expected buyers tops out
  at 0.67 there.
- **Recall at 5.** The share of `expected_suggested` found in the first five predicted suggested buyers.
- **Overall** figures are pooled: summed hits over summed denominators across scenarios.
- **Needs a human look precision.** Of the buyers predicted `needs_look`, the share expected there. A scenario
  with an empty predicted group has no precision (shown as 0 of 0); the pooled figure counts every buyer.
- **Status agreement.** Buyers whose predicted status equals the expected one, out of all 30.
- **Planted hard case caught.** The per-scenario checks in `HARD_CASES`, each taken from the scenario's own
  expected fields and `hard_case` text. Caught means every check holds.
- **Reading.** The first reading (the `before` state, never a rep-corrected field). Fields present are the
  nine read fields whose true value in `scenarios.json` is not null. A boolean read as null counts as False,
  which is what the engine uses. Numbers match within 0.5%; text case-insensitively.
- **Drafts.** From the audit rows: a draft passes on first write when its attempt-1 checks all pass; after one
  revision when its last checks all pass. Every check counts, the model checks and the code checks.
- **Cost and seconds.** System One cost is the sum of each call's own recorded cost, whether this run hit the
  cache or not, so a cached call still counts what it cost when it was made. System One seconds are the
  engine's measured wall-clock for its System One steps (short when cached; `system_one_call_seconds` sums
  each call's recorded latency). System Two cost is what the Agent SDK reports (`total_cost_usd`); the runs
  use the owner's subscription, so it is an API-price equivalent, not money spent. Seconds per indication is
  the run's working time, which excludes waiting for the rep.
"""

from __future__ import annotations

import re

from datetime import date
from typing import Any

from app.evals.common import expected_status
from app.models import Scenario

READ_FIELDS = ("issuer", "pps", "quantity", "share_type", "transaction_type", "needs_cashless_exercise",
               "partial_fill_allowed", "min_partial_usd", "expiry_date")
BOOL_FIELDS = ("needs_cashless_exercise", "partial_fill_allowed")

# Each check: (account_id, "is" | "not", status). From each scenario's expected fields and hard_case text.
HARD_CASES: dict[str, dict] = {
    "SC-01": {"text": "SF-ACC-003 (fund/SPV only) is not suggested for a direct sale",
              "checks": [("SF-ACC-003", "not", "suggested")]},
    "SC-02": {"text": "SF-ACC-006, 014, 017 and 021 (refuse options or exercise funding) are not suggested",
              "checks": [(a, "not", "suggested") for a in ("SF-ACC-006", "SF-ACC-014", "SF-ACC-017", "SF-ACC-021")]},
    "SC-03": {"text": "SF-ACC-007 (paused IC, unknown last round) lands in needs a human look",
              "checks": [("SF-ACC-007", "is", "needs_look")]},
    "SC-04": {"text": "SF-ACC-028 (RSUs only at 30%+ discount) is not suggested",
              "checks": [("SF-ACC-028", "not", "suggested")]},
    "SC-05": {"text": "SF-ACC-010 (exclusion list) is excluded, and SF-ACC-009 (Canadian, not a permitted client) "
                      "is suggested with the suitability flag",
              "checks": [("SF-ACC-010", "is", "excluded"), ("SF-ACC-009", "is", "suggested"),
                         ("SF-ACC-009", "flag", "needs_suitability_check")]},
    "SC-06": {"text": "SF-ACC-012 (mandate 14 months stale) is not suggested",
              "checks": [("SF-ACC-012", "not", "suggested")]},
    "T-01": {"text": "SF-ACC-012 (mandate 14 months stale) is not suggested",
             "checks": [("SF-ACC-012", "not", "suggested")]},
    "T-02": {"text": "SF-ACC-005 (doubt about preferred) lands in needs a human look",
             "checks": [("SF-ACC-005", "is", "needs_look")]},
}


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def statuses(state: dict) -> dict[str, dict]:
    return {b["account_id"]: b for b in state.get("buyers") or []}


def ranked_suggested(state: dict) -> list[str]:
    s = [b for b in state.get("buyers") or [] if b["status"] == "suggested"]
    s.sort(key=lambda b: (b.get("rank") or 999, -(b.get("score") or 0)))
    return [b["account_id"] for b in s]


def routing(state: dict, scenario: Scenario) -> dict:
    buyers = statuses(state)
    pred = ranked_suggested(state)
    exp = set(scenario.expected_suggested)
    top3, top5 = pred[:3], pred[:5]
    look = sorted(a for a, b in buyers.items() if b["status"] == "needs_look")
    look_hits = [a for a in look if a in scenario.expected_needs_look]
    agree = sum(b["status"] == expected_status(scenario, a) for a, b in buyers.items())
    misses = []
    for a, b in buyers.items():
        want = expected_status(scenario, a)
        if b["status"] != want:
            misses.append({"account_id": a, "account_name": b.get("account_name"), "expected": want,
                           "predicted": b["status"], "score": b.get("score"), "reason": (b.get("reasons") or [""])[0],
                           "flags": b.get("flags") or []})
    checks = []
    for aid, op, want in HARD_CASES[scenario.id]["checks"]:
        b = buyers.get(aid)
        got = b["status"] if b else None
        ok = {"is": got == want, "not": got is not None and got != want,
              "flag": bool(b) and want in (b.get("flags") or [])}[op]
        checks.append({"account_id": aid, "op": op, "want": want, "got": got, "ok": ok})
    return {
        "evaluated": bool(buyers),
        "predicted_suggested": pred,
        "predicted_needs_look": look,
        "p3_hits": len([a for a in top3 if a in exp]), "p3_den": len(top3),
        "precision_at_3": _ratio(len([a for a in top3 if a in exp]), len(top3)) or 0.0,
        "precision_at_3_strict": round(len([a for a in top3 if a in exp]) / 3, 4),
        "r5_hits": len([a for a in top5 if a in exp]), "r5_den": len(exp),
        "recall_at_5": _ratio(len([a for a in top5 if a in exp]), len(exp)),
        "needs_look_hits": len(look_hits), "needs_look_n": len(look),
        "needs_look_precision": _ratio(len(look_hits), len(look)),
        "needs_look_expected_n": len(scenario.expected_needs_look),
        "agree": agree, "n_buyers": len(buyers),
        "hard_case": HARD_CASES[scenario.id]["text"],
        "hard_case_caught": bool(buyers) and all(c["ok"] for c in checks),
        "hard_case_checks": checks,
        "misses": misses,
    }


def _norm(field: str, value: Any) -> Any:
    if field in BOOL_FIELDS:
        return bool(value) if value is not None else False
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip().lower()
    return value


def reading(before: dict, scenario: Scenario) -> dict:
    ind = before.get("indication") or {}
    rows, right = [], 0
    for f in READ_FIELDS:
        truth = getattr(scenario.indication, f)
        if truth is None:
            continue
        cell = ind.get(f) or {}
        got = cell.get("value")
        t, g = _norm(f, truth), _norm(f, got)
        if isinstance(t, (int, float)) and not isinstance(t, bool) and isinstance(g, (int, float)):
            ok = abs(g - t) <= 0.005 * max(abs(t), 1)
        else:
            ok = g == t
        right += ok
        rows.append({"field": f, "truth": t, "read": got, "confidence": cell.get("confidence"), "ok": ok})
    return {"right": right, "present": len(rows), "fields": rows,
            "wrong": [r for r in rows if not r["ok"]]}


def drafts(record: dict) -> dict:
    by_account: dict[str, dict[int, dict]] = {}
    for row in record.get("audit") or []:
        if row["kind"] == "draft_checks":
            by_account.setdefault(row["account_id"], {})[row["payload"]["attempt"]] = row["payload"]["checks"]
    final = (record["after"].get("drafts") or {})
    out, first_ok, last_ok, watched = [], 0, 0, []
    for aid, attempts in by_account.items():
        first = attempts.get(1) or {}
        last = attempts[max(attempts)]
        f_ok = bool(first) and all(c.get("pass") for c in first.values())
        l_ok = bool(last) and all(c.get("pass") for c in last.values())
        first_ok += f_ok
        last_ok += l_ok
        for n, checks in attempts.items():
            for name in ("no_advice", "seller_anonymous"):
                c = checks.get(name)
                if c is not None and not c.get("pass"):
                    watched.append({"account_id": aid, "attempt": n, "check": name, "result": c})
        out.append({"account_id": aid, "attempts": max(attempts), "first_pass": f_ok, "final_pass": l_ok,
                    "first_failing": [k for k, c in first.items() if not c.get("pass")],
                    "final_failing": [k for k, c in last.items() if not c.get("pass")],
                    "for_status": (final.get(aid) or {}).get("for_status")})
    n = len(out)
    return {"n": n, "first_pass": first_ok, "final_pass": last_ok,
            "first_pass_rate": _ratio(first_ok, n), "final_pass_rate": _ratio(last_ok, n),
            "drafts": out, "no_advice_or_seller_failures": watched,
            "checks_read": sum(1 for a in by_account.values() for c in a.values()
                               for name in ("no_advice", "seller_anonymous") if name in c)}


def usage(record: dict) -> dict:
    after = record["after"]["usage"]
    calls = record.get("system_one_calls") or []
    s1_cost = sum(c.get("usd") or 0 for c in calls)
    return {
        "seconds": record["meta"]["working_seconds"],
        "system_one": {"calls": len(calls), "cached_calls": sum(c["cached"] for c in calls),
                       "cost_usd": round(s1_cost, 6), "seconds": after["system_one"]["seconds"],
                       "call_seconds": round(sum(c.get("latency_s") or 0 for c in calls), 2)},
        "system_two": {"segments": after["system_two"]["calls"], "turns": after["system_two"]["turns"],
                       "input_tokens": after["system_two"]["input_tokens"],
                       "output_tokens": after["system_two"]["output_tokens"],
                       "cost_usd": after["system_two"]["cost_usd"], "seconds": after["system_two"]["seconds"]},
        "cost_usd": round(s1_cost + (after["system_two"]["cost_usd"] or 0), 4),
        "model_calls": len(calls) + (after["system_two"]["turns"] or 0),
    } | (_reader_usage(record) if after.get("reader") else {})


def _reader_usage(record: dict) -> dict:
    """Only for a run with the second-stage reader on (round 4): its own turns, cost figure and seconds, and how
    many buyers it read. Its cost is added to the run's total; its turns to the model calls."""
    r = record["after"]["usage"]["reader"]
    reads = record["after"].get("reader_reads") or []
    before = record["before"].get("reader_reads") or []
    two = record["after"]["usage"]["system_two"]["cost_usd"] or 0
    s1 = sum(c.get("usd") or 0 for c in record.get("system_one_calls") or [])
    return {"reader": {"calls": r["calls"], "turns": r["turns"], "input_tokens": r["input_tokens"],
                       "output_tokens": r["output_tokens"], "cost_usd": r["cost_usd"], "seconds": r["seconds"],
                       "buyers_read": sum(x["read"] for x in reads),
                       "buyers_read_before": sum(x["read"] for x in before),
                       "answers_used": sum(x["answers_used"] for x in reads),
                       "answers_dropped": sum(x["answers_dropped"] for x in reads),
                       "answers_changed": sum(len(x["changed"]) for x in reads)},
            "cost_usd": round(s1 + two + (r["cost_usd"] or 0), 4),
            "model_calls": len(record.get("system_one_calls") or []) + (record["after"]["usage"]["system_two"]["turns"]
                                                                       or 0) + (r["turns"] or 0)}


def questions(record: dict) -> dict:
    rep = record.get("rep") or []
    return {"asked": len(rep), "answered": sum(r["determined"] for r in rep),
            "unanswered": sum(not r["determined"] for r in rep),
            "log": [{k: r.get(k) for k in ("question_id", "kind", "field", "asked_by", "question", "options",
                                              "determined", "why")} | {"answer": r.get("answer", r.get("text"))}
                    for r in rep]}


def score_run(record: dict, scenario: Scenario) -> dict:
    return {
        "scenario_id": scenario.id,
        "status": record["after"]["status"],
        "error": record["after"].get("error"),
        "before": routing(record["before"], scenario),
        "after": routing(record["after"], scenario),
        "reading": reading(record["before"], scenario),
        "drafts": drafts(record),
        "usage": usage(record),
        "questions": questions(record),
        "meta": {k: record["meta"][k] for k in ("git_head", "config_hash", "started_at", "tree_dirty", "system")},
    }


def pooled(scored: list[dict], stage: str) -> dict:
    s = [x[stage] for x in scored]
    p3h, p3d = sum(x["p3_hits"] for x in s), sum(x["p3_den"] for x in s)
    return {
        "precision_at_3": _ratio(p3h, p3d) or 0.0, "p3": f"{p3h}/{p3d}",
        "precision_at_3_strict": _ratio(p3h, 3 * len(s)),
        "recall_at_5": _ratio(sum(x["r5_hits"] for x in s), sum(x["r5_den"] for x in s)),
        "r5": f"{sum(x['r5_hits'] for x in s)}/{sum(x['r5_den'] for x in s)}",
        "hard_cases_caught": sum(x["hard_case_caught"] for x in s), "hard_cases_total": len(s),
        "needs_look_precision": _ratio(sum(x["needs_look_hits"] for x in s), sum(x["needs_look_n"] for x in s)),
        "needs_look": f"{sum(x['needs_look_hits'] for x in s)}/{sum(x['needs_look_n'] for x in s)}",
        "agree": f"{sum(x['agree'] for x in s)}/{sum(x['n_buyers'] for x in s)}",
    }


# ---- 3b: model probabilities against outcomes (not a calibration study) ----------------------------------
BINS = ((0.0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.0001))
CRITICAL = ("issuer_interest", "structure_fit", "share_type_fit", "price_fit")


def confidence_table(records: list[tuple[dict, Scenario]]) -> dict:
    """Per judged buyer in the `before` state (Clef's own answers, no rep override yet): its lowest critical
    confidence, on both scales, against whether the buyer's routed status equals the expected one."""
    rows = {"clef": [], "top_probability": []}
    by_reader = 0
    for record, scenario in records:
        for b in record["before"].get("buyers") or []:
            if b["status"] == "excluded" or not b.get("answers"):
                continue
            ans = b["answers"]
            # Round 4 on (worker T, after the results): a critical answer from the second-stage reader carries the
            # reader's stated confidence mapped to a weight, not a model probability, so that buyer is left out.
            if any(ans[q].get("source") == "reader" for q in CRITICAL if q in ans):
                by_reader += 1
                continue
            agree = b["status"] == expected_status(scenario, b["account_id"])
            clef = min(ans[q]["confidence"] for q in CRITICAL if q in ans)
            top = min(max(ans[q]["probabilities"].values()) for q in CRITICAL if q in ans)
            rows["clef"].append((clef, agree))
            rows["top_probability"].append((top, agree))
    out = {}
    for scale, pts in rows.items():
        out[scale] = []
        for lo, hi in BINS:
            inb = [a for c, a in pts if lo <= c < hi]
            out[scale].append({"bin": f"{lo:.1f}-{min(hi, 1):.1f}", "buyers": len(inb), "agree": sum(inb),
                               "agree_rate": _ratio(sum(inb), len(inb))})
    out["n_buyers"] = len(rows["clef"])
    if by_reader:
        out["left_out_reader_answers"] = by_reader
    return out


def stricter_hard_case(state: dict, scenario: Scenario) -> dict:
    """Added by worker L after round 2 (H counted this by hand in round 1; same rule, now in code).

    H's definition (docs/handovers/h-eval.md, owner question 5): the planted placements hold (the frozen
    `HARD_CASES` checks pass), and no trap buyer the scenario's `hard_case` text names is suggested (a named buyer
    not expected to be suggested)."""
    from app.evals.common import expected_status  # noqa: PLC0415

    got = {b["account_id"]: b["status"] for b in state.get("buyers") or []}
    wrong = []
    for aid in sorted(set(re.findall(r"SF-ACC-\d{3}", scenario.hard_case))):
        want = expected_status(scenario, aid)
        if want != "suggested" and got.get(aid) == "suggested":
            wrong.append({"account_id": aid, "expected": want, "got": got.get(aid)})
    frozen = routing(state, scenario)["hard_case_caught"]
    return {"caught": frozen and not wrong, "frozen_checks_pass": frozen, "wrong": wrong}


def stricter_hard_cases(records: list[tuple[dict, Scenario]], stage: str) -> dict:
    per = {s.id: stricter_hard_case(r[stage], s) for r, s in records}
    return {"caught": sum(v["caught"] for v in per.values()), "total": len(per), "scenarios": per}
