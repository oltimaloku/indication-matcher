"""Clef: one call per buyer answers the six fit questions; one call checks a draft introduction.

The `criteria` keys are exactly the option lists in `app.models` (choice) and `READINESS_LEVELS`
(score, lowest first), so `ClefAnswer.from_raw` maps every raw answer without a lookup table.
The state sends only what the questions need: the indication, today's date, and the buyer's ticket
range, watchlist and CRM notes (whole). No name, contact, eligibility or account id.
"""

from __future__ import annotations

import asyncio
import time
from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.models import (
    PRICE_FIT_OPTIONS,
    QUESTION_TYPES,
    READINESS_LEVELS,
    STRUCTURE_FIT_OPTIONS,
    BuyerAccount,
    ClefAnswer,
    SellIndication,
)
from app.rules import hard_rules
from app.rules.config import DEFAULT_CONFIG
from app.system_one.client import SystemOneError, SystemOneUnavailable, Usage, run

DEFAULT_JUDGE_MODEL = "clef-flash"  # compare_clef.py on T-01/T-02: 59/60 vs Clef 57/60, at 1/6 the cost
DRAFT_CHECK_MODEL = "clef"

SHARE_TYPE_WORDS = {
    "common": "common shares",
    "preferred": "preferred shares",
    "vested_options": "vested stock options",
    "rsu": "RSUs (restricted stock units)",
}
TRANSACTION_WORDS = {
    "direct": "direct investment: the shares themselves are transferred to the buyer",
    "fund": "fund investment: the buyer gets an interest in a fund or SPV that holds the shares",
}


def indication_state(indication: SellIndication, as_of: date | None) -> dict[str, Any]:
    """The sell indication as Clef sees it. Code computes every number here."""
    total = indication.total_value_usd
    if indication.partial_fill_allowed:
        smallest = max(DEFAULT_CONFIG.min_transaction_usd, indication.min_partial_usd or 0)
    else:
        smallest = total
    state: dict[str, Any] = {
        "issuer": indication.issuer,
        "share_type": SHARE_TYPE_WORDS[indication.share_type],
        "structure": TRANSACTION_WORDS[indication.transaction_type],
        "price_per_share_usd": indication.pps,
        "total_value_usd": total,
        "partial_fills_allowed": indication.partial_fill_allowed,
        "smallest_piece_usd": smallest,
        "largest_piece_usd": total,
        "seller_needs_buyer_to_fund_cashless_exercise": indication.needs_cashless_exercise,
        "expires": indication.expiry_date.isoformat() if indication.expiry_date else None,
    }
    if indication.last_round_pps is not None:
        state["issuer_last_round_pps_usd"] = indication.last_round_pps
    if as_of is not None:
        state = {"today": as_of.isoformat(), **state}
    return state


def buyer_state(buyer: BuyerAccount) -> dict[str, Any]:
    return {
        "ticket_min_usd": buyer.ticket_min_usd,
        "ticket_max_usd": buyer.ticket_max_usd,
        "watchlist": buyer.watchlist,
        "crm_notes": buyer.crm_notes,
    }


def fit_questions(indication: SellIndication) -> dict[str, dict[str, Any]]:
    issuer = indication.issuer
    share = SHARE_TYPE_WORDS[indication.share_type]
    exercise = (
        " The seller also needs the buyer to fund a cashless exercise (exercise price and withholding): "
        "the buyer must be willing to do that too."
        if indication.needs_cashless_exercise
        else ""
    )
    if indication.transaction_type == "direct":
        structure = {
            "fits": "The buyer takes direct share transfers, or its notes put no limit on structure.",
            "mismatch": "The buyer invests only through funds or SPVs, or refuses direct transfers.",
            "unknown": "The notes are unclear or contradictory about structure.",
        }
    else:
        structure = {
            "fits": "The buyer invests through funds or SPVs, or its notes put no limit on structure.",
            "mismatch": "The buyer takes only direct share transfers, or refuses funds and SPVs.",
            "unknown": "The notes are unclear or contradictory about structure.",
        }
    pps = f"US${indication.pps:,.2f}"
    low, high = f"US${indication.pps * 0.97:,.2f}", f"US${indication.pps * 1.03:,.2f}"  # within 3%: code computes
    total = indication.total_value_usd
    smallest = (
        max(DEFAULT_CONFIG.min_transaction_usd, indication.min_partial_usd or 0) if indication.partial_fill_allowed else total
    )
    questions = {
        "issuer_interest": {
            "type": "noul",
            "instructions": (
                f"Does the buyer want to buy {issuer} now? Read the CRM notes; a newer note overrides an "
                f"older one. Yes if the notes or watchlist show current interest in {issuer}. No if the buyer "
                f"passed on {issuer}, is full on it, or the notes and watchlist never mention it."
            ),
        },
        "structure_fit": {
            "type": "choice",
            "instructions": f"This sell indication is a {TRANSACTION_WORDS[indication.transaction_type]}. Does that structure suit the buyer?",
            "criteria": {k: structure[k] for k in STRUCTURE_FIT_OPTIONS},
        },
        "share_type_fit": {
            "type": "noul",
            "instructions": (
                f"Will the buyer take {share}?{exercise} Yes if the notes accept {share} or put no limit on "
                f"share type. No if the notes refuse {share} or say the buyer takes only other share types."
            ),
        },
        "price_fit": {
            "type": "choice",
            "instructions": (
                f"The seller asks {pps} per share. Find the buyer's most recent price limit for {issuer} in the "
                f"notes, such as 'up to $X', 'under $X', 'below $X' or a required discount, and compare that "
                f"number with {pps}."
            ),
            "criteria": {
                "in_range": f"The buyer's limit is above {pps}, or {pps} meets the buyer's required discount.",
                "borderline": (
                    f"The buyer's limit is between {low} and {high}, or the limit depends on a fact not given."
                ),
                "out_of_range": f"The buyer's limit is below {pps}, or {pps} misses the buyer's required discount.",
                "no_price_stated": f"The notes give no price limit or discount for {issuer}.",
            },
        },
        "ticket_fit": {
            "type": "noul",
            "instructions": (
                f"Can the buyer take a piece of this sell indication? A piece can be any amount from "
                f"US${smallest:,.0f} to US${total:,.0f}. Find the buyer's ticket size for {issuer}: a size the "
                f"notes give for {issuer} overrides the general ticket range. Yes if that size's top is at least "
                f"US${smallest:,.0f}. No if its top is below US${smallest:,.0f}, or its minimum is above "
                f"US${total:,.0f}."
            ),
        },
        "readiness": {
            "type": "score",
            "instructions": (
                f"How ready is the buyer to commit capital to {issuer} before the sell indication expires? "
                "Measure from today's date. paused: an investment committee pause, freeze or no-go, or the buyer "
                "cannot commit before the expiry date. dormant: the latest relevant note is over 12 months old, or "
                "the mandate is stale. passive: open to it but no current mandate. active: a current mandate or a "
                "recent request. urgent: wants to close now and has the money ready."
            ),
            "criteria": list(READINESS_LEVELS),
        },
    }
    assert set(questions) == set(QUESTION_TYPES)
    return questions


class JudgeResult(BaseModel):
    answers_by_account: dict[str, dict[str, ClefAnswer]] = Field(default_factory=dict)
    failures: dict[str, str] = Field(default_factory=dict)  # account_id -> why the call failed
    skipped: list[str] = Field(default_factory=list)  # excluded by a hard rule: no call made
    raw: dict[str, dict[str, Any]] = Field(default_factory=dict)  # account_id -> Clef's raw answers
    usage: Usage = Field(default_factory=Usage)
    model: str = DEFAULT_JUDGE_MODEL


def to_answers(raw: dict[str, Any]) -> dict[str, ClefAnswer]:
    return {q: ClefAnswer.from_raw(q, raw[q]) for q in QUESTION_TYPES}


async def judge_buyers(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    *,
    model: str = DEFAULT_JUDGE_MODEL,
    as_of: date | None = None,
) -> JudgeResult:
    """One Clef call per buyer that passes the hard rules, ten at a time.

    Pass `as_of` (the scenario's date) so readiness is measured from it and the cache stays stable.
    A failed call lands in `failures`; `route` then treats that buyer as `no_answers`.
    Raises SystemOneUnavailable only when no buyer could be judged for lack of keys or budget.
    """
    started = time.perf_counter()
    result = JudgeResult(model=model)
    questions = fit_questions(indication)
    base_state = indication_state(indication, as_of)
    to_judge = []
    for buyer in buyers:
        if hard_rules.hard_rule_reasons(indication, buyer, DEFAULT_CONFIG):
            result.skipped.append(buyer.account_id)
        else:
            to_judge.append(buyer)

    async def one(buyer: BuyerAccount) -> None:
        body = {"state": {"sell_indication": base_state, "buyer": buyer_state(buyer)}, "questions": questions}
        try:
            reply = await run(model, body, tag=f"judge {buyer.account_id}")
            raw = reply["response"]["answers"]
            result.answers_by_account[buyer.account_id] = to_answers(raw)
            result.raw[buyer.account_id] = raw
            result.usage.add_call(reply["input_tokens"], reply["usd"], reply["cached"])
        except SystemOneUnavailable as exc:
            result.failures[buyer.account_id] = f"unavailable: {exc}"
        except (SystemOneError, KeyError, ValueError, TypeError) as exc:
            result.failures[buyer.account_id] = f"{type(exc).__name__}: {exc}"

    await asyncio.gather(*(one(b) for b in to_judge))
    result.usage.seconds = time.perf_counter() - started
    if to_judge and not result.answers_by_account and all(v.startswith("unavailable") for v in result.failures.values()):
        raise SystemOneUnavailable(next(iter(result.failures.values())))
    return result


# ---------------------------------------------------------------------------
# Draft check
# ---------------------------------------------------------------------------

DRAFT_CHECKS: dict[str, str] = {
    "no_recommendation_or_advice": (
        "Does the draft avoid recommending the investment or giving investment advice? Yes if it only states "
        "facts about the sell indication. No if it says or implies the buyer should buy, calls it a good "
        "opportunity or deal, or urges action."
    ),
    "no_return_or_ipo_projection": (
        "Does the draft avoid projecting returns, gains, valuation growth or an IPO? Yes if it makes no such "
        "claim. No if it predicts or hints at upside, returns, a future valuation, or an IPO or listing."
    ),
    "seller_identity_not_revealed": (
        "Does the draft keep the seller anonymous? Yes if it names no seller, employee or fund that is "
        "selling and gives no detail that identifies them. No if it names or identifies the seller."
    ),
    "treated_as_non_binding": (
        "Does the draft present the sell indication as non-binding? Yes if it calls it an indication, "
        "indication of interest, or subject to confirmation, or makes no claim it is firm. No if it says the "
        "shares are reserved, committed, guaranteed, or the price is locked."
    ),
}


class CheckResult(BaseModel):
    passed: bool
    probability: float  # model probability that the check passed


class DraftCheck(BaseModel):
    checks: dict[str, CheckResult]
    passed: bool
    usage: Usage = Field(default_factory=Usage)


async def check_draft(subject: str, body: str, *, model: str = DRAFT_CHECK_MODEL) -> DraftCheck:
    """Four named checks on a draft introduction; each `probability` is P(check passed)."""
    started = time.perf_counter()
    usage = Usage()
    request = {
        "state": {"subject": subject, "body": body},
        "questions": {name: {"type": "noul", "instructions": text} for name, text in DRAFT_CHECKS.items()},
    }
    reply = await run(model, request, tag="check_draft")
    usage.add_call(reply["input_tokens"], reply["usd"], reply["cached"])
    answers = reply["response"]["answers"]
    checks = {}
    for name in DRAFT_CHECKS:
        p = float(answers[name]["noul"])
        checks[name] = CheckResult(passed=p >= 0.5, probability=round(p, 4))
    usage.seconds = time.perf_counter() - started
    return DraftCheck(checks=checks, passed=all(c.passed for c in checks.values()), usage=usage)
