"""The one entry point: route(indication, buyers, answers_by_account, config).

Order of decisions for each buyer:
1. Hard rules -> excluded (no model answer is read).
1b. Ticket too small: the buyer's top ticket is below the smallest piece they could take -> not_a_fit, flagged
    `ticket_below_piece`. Decided from the record; Clef's ticket_fit answer stays in the trail but does not decide it.
2. No model answers -> not_a_fit, flagged.
3. A high-confidence mismatch -> not_a_fit, with the reason.
4. Score at or above the threshold, and not paused or dormant -> suggested.
5. A large buyer with some issuer interest and either a low-confidence critical answer or a
   paused/dormant readiness -> needs_look.
6. Otherwise -> not_a_fit: not ready, or below the threshold.
Then suggested buyers are ranked by score and the partial-fill split is applied.
"""

from __future__ import annotations

from app.models import BuyerAccount, BuyerAnswers, BuyerEvaluation, SellIndication
from app.rules import hard_rules, score, split

TICKET_BELOW_PIECE = "ticket_below_piece"


def smallest_piece_usd(indication: SellIndication, config: RulesConfig) -> float:
    """The smallest piece any one buyer could take: the piece minimum with partial fills, else the whole indication."""
    if indication.partial_fill_allowed:
        return min(split.piece_minimum(indication, config), indication.total_value_usd)
    return indication.total_value_usd


def ticket_reason(indication: SellIndication, buyer: BuyerAccount, config: RulesConfig) -> str | None:
    piece = smallest_piece_usd(indication, config)
    if buyer.ticket_max_usd < piece:
        what = "the piece minimum" if indication.partial_fill_allowed else "the whole sell indication (no partial fills)"
        return (f"Top ticket US${buyer.ticket_max_usd:,.0f} is below the smallest piece they could take, "
                f"US${piece:,.0f} ({what})")
    return None
from app.rules.config import DEFAULT_CONFIG, RulesConfig

STATUS_ORDER = {"suggested": 0, "needs_look": 1, "not_a_fit": 2, "excluded": 3}


def is_large(buyer: BuyerAccount, config: RulesConfig) -> bool:
    return buyer.is_clarity_plus or buyer.ticket_max_usd >= config.large_buyer_ticket_usd


def p_not_ready(answers: BuyerAnswers) -> float:
    """Model probability that the buyer is paused or dormant (readiness level 0 or 1)."""
    return answers["readiness"].p("0") + answers["readiness"].p("1")


def is_not_ready(answers: BuyerAnswers, config: RulesConfig) -> bool:
    return p_not_ready(answers) >= config.not_ready_p


def needs_look_reason(buyer: BuyerAccount, answers: BuyerAnswers, config: RulesConfig) -> str | None:
    """Why a large buyer who would otherwise be dropped needs a human look, or None."""
    if not is_large(buyer, config):
        return None
    interest = answers["issuer_interest"].p("yes")
    if interest < config.needs_look_min_interest:
        return None
    doubts = []
    question, confidence = score.min_critical_confidence(answers, config)
    if confidence < config.low_confidence:
        doubts.append(
            f"the {score.LABELS[question]} answer has {score.confidence_words(answers[question], confidence)} "
            f"(below {config.low_confidence:.2f})"
        )
    if is_not_ready(answers, config):
        doubts.append(f"readiness is paused or dormant ({score.how_sure(answers['readiness'], p_not_ready(answers))})")
    if not doubts:
        return None
    return f"Large buyer with issuer interest {interest:.2f}, but " + " and ".join(doubts)


def evaluate_buyer(
    indication: SellIndication,
    buyer: BuyerAccount,
    answers: BuyerAnswers | None,
    config: RulesConfig = DEFAULT_CONFIG,
) -> BuyerEvaluation:
    """Status, score and reasons for one buyer. No ranking or allocation."""
    evaluation = BuyerEvaluation(
        account_id=buyer.account_id,
        account_name=buyer.account_name,
        segment=buyer.segment,
        eligibility=buyer.eligibility,
        is_clarity_plus=buyer.is_clarity_plus,
        answers=answers or {},
        status="not_a_fit",
        flags=hard_rules.hard_rule_flags(buyer),
    )

    excluded = hard_rules.hard_rule_reasons(indication, buyer, config)
    if excluded:
        evaluation.status = "excluded"
        evaluation.reasons = excluded
        return evaluation

    too_small = ticket_reason(indication, buyer, config)
    if too_small:
        # The record answers this; no model answer can change it, so no question is proposed about it.
        evaluation.reasons = [too_small]
        evaluation.flags.append(TICKET_BELOW_PIECE)
        if answers:  # keep the model's answers and the score in the trail
            evaluation.score_parts = score.score_parts(answers, buyer, config)
            evaluation.score = score.total_score(evaluation.score_parts)
            evaluation.min_confidence = round(score.min_critical_confidence(answers, config)[1], 4)
        return evaluation

    if not answers:
        evaluation.reasons = ["No model answers for this buyer"]
        evaluation.flags.append("no_answers")
        return evaluation

    parts = score.score_parts(answers, buyer, config)
    evaluation.score_parts = parts
    evaluation.score = score.total_score(parts)
    evaluation.min_confidence = round(score.min_critical_confidence(answers, config)[1], 4)

    mismatches = score.mismatch_reasons(answers, config)
    if mismatches:
        evaluation.reasons = mismatches
        return evaluation

    if evaluation.score >= config.suggest_min_score and not is_not_ready(answers, config):
        evaluation.status = "suggested"
        evaluation.reasons = [f"Score {evaluation.score:.0f} of 100 (threshold {config.suggest_min_score:.0f})"]
        return evaluation

    look = needs_look_reason(buyer, answers, config)
    if look:
        evaluation.status = "needs_look"
        evaluation.reasons = [look]
        return evaluation

    if is_not_ready(answers, config):
        evaluation.reasons = [f"Not ready to buy: paused or dormant "
                              f"({score.how_sure(answers['readiness'], p_not_ready(answers))})"]
    else:
        evaluation.reasons = [f"Score {evaluation.score:.0f} of 100, below the threshold of {config.suggest_min_score:.0f}"]
    return evaluation


def route(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    answers_by_account: dict[str, BuyerAnswers],
    config: RulesConfig = DEFAULT_CONFIG,
    passed: set[str] | frozenset[str] = frozenset(),
    amounts: dict[str, float] | None = None,
) -> list[BuyerEvaluation]:
    """Evaluate every buyer, rank the suggested ones and apply the split (`apply_split`).

    Returns suggested buyers first (by rank), then needs_look, not_a_fit and excluded.
    """
    evaluations = [
        evaluate_buyer(indication, b, answers_by_account.get(b.account_id), config) for b in buyers
    ]
    evaluations.sort(key=lambda e: (STATUS_ORDER[e.status], -(e.score or 0), e.account_id))

    return apply_split(indication, buyers, evaluations, config, passed, amounts)


NO_PIECE = "no_piece"
PASSED = "passed"


def apply_split(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    evaluations: list[BuyerEvaluation],
    config: RulesConfig = DEFAULT_CONFIG,
    passed: set[str] | frozenset[str] = frozenset(),
    amounts: dict[str, float] | None = None,
) -> list[BuyerEvaluation]:
    """Rank the suggested buyers and give each a piece (in place). A buyer the rep recorded as passed keeps the
    rules' status in the trail but takes no rank and no piece. A suggested buyer who cannot be given a valid piece
    is shown with no allocation and a plain reason."""
    by_id = {b.account_id: b for b in buyers}
    for e in evaluations:
        e.flags = [f for f in e.flags if f not in (NO_PIECE, PASSED)]
        e.reasons = [r for r in e.reasons if not r.startswith(("No piece in the split:", "Passed on a call"))]
        if e.account_id in passed:
            e.flags.append(PASSED)
            e.reasons.append("Passed on a call (recorded by the rep); takes no part of the split")
        if e.status != "suggested" or e.account_id in passed:
            e.rank, e.allocation_shares, e.allocation_usd = None, None, None
    suggested = [e for e in evaluations if e.status == "suggested" and e.account_id not in passed]
    for rank, evaluation in enumerate(suggested, start=1):
        evaluation.rank = rank
    shares, why = split.plan(indication, [by_id[e.account_id] for e in suggested], config,
                             {k: v for k, v in (amounts or {}).items() if k not in passed})
    for evaluation in suggested:
        n = shares.get(evaluation.account_id, 0)
        if n:
            evaluation.allocation_shares = n
            evaluation.allocation_usd = round(n * indication.pps, 2)
        else:
            evaluation.allocation_shares, evaluation.allocation_usd = None, None
            evaluation.flags.append(NO_PIECE)
            evaluation.reasons.append("No piece in the split: " + why.get(
                evaluation.account_id, "no valid piece is left for this buyer"))
    return evaluations
