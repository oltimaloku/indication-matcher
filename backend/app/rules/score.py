"""The score out of 100 and the high-confidence mismatches that drop a buyer."""

from __future__ import annotations

from app.models import BuyerAccount, BuyerAnswers, ClefAnswer
from app.rules.config import RulesConfig

LABELS = {
    "issuer_interest": "issuer interest",
    "structure_fit": "structure fit",
    "share_type_fit": "share type fit",
    "price_fit": "price fit",
    "ticket_fit": "ticket fit",
    "readiness": "readiness",
}


def score_parts(answers: BuyerAnswers, buyer: BuyerAccount, config: RulesConfig) -> dict[str, float]:
    """Points per question, plus the ClarityPlus tie-breaker as its own part. The parts sum to the score."""
    structure = answers["structure_fit"]
    price = answers["price_fit"]
    price_credit = sum(price.p(option) * credit for option, credit in config.price_credit.items())
    parts = {
        "issuer_interest": config.weight_issuer_interest * answers["issuer_interest"].p("yes"),
        "structure_fit": config.weight_structure_fit
        * (structure.p("fits") + config.structure_unknown_credit * structure.p("unknown")),
        "price_fit": config.weight_price_fit * price_credit,
        "share_type_fit": config.weight_share_type_fit * answers["share_type_fit"].p("yes"),
        "ticket_fit": config.weight_ticket_fit * answers["ticket_fit"].p("yes"),
        "readiness": config.weight_readiness * answers["readiness"].expected_score() / 4,
        "clarity_plus": config.clarity_plus_bonus if buyer.is_clarity_plus else 0.0,
    }
    return {name: round(points, 2) for name, points in parts.items()}


def total_score(parts: dict[str, float]) -> float:
    return round(sum(parts.values()), 2)


def mismatch_reasons(answers: BuyerAnswers, config: RulesConfig) -> list[str]:
    """Mismatches Clef is confident about. Any one sends the buyer to not_a_fit."""
    checks = [
        ("structure_fit", answers["structure_fit"].p("mismatch"), config.structure_mismatch_p,
         "Structure does not fit"),
        ("share_type_fit", answers["share_type_fit"].p("no"), config.share_type_refusal_p,
         "Will not take this share type"),
        ("issuer_interest", answers["issuer_interest"].p("no"), config.no_interest_p,
         "No interest in this issuer"),
        ("price_fit", answers["price_fit"].p("out_of_range"), config.price_out_of_range_p,
         "Price is out of the buyer's range"),
        ("ticket_fit", answers["ticket_fit"].p("no"), config.ticket_mismatch_p,
         "Ticket size does not fit"),
    ]
    return [
        f"{text} ({how_sure(answers[question], p)})"
        for question, p, threshold, text in checks
        if p >= threshold
    ]


def how_sure(answer: ClefAnswer, p: float) -> str:
    """How sure the answer is, in words the trail can show: Clef's model probability, or, for an answer the
    second-stage reader gave, the reader's own stated confidence (never shown as a probability)."""
    if answer.source == "reader":
        return f"the reader's stated confidence: {answer.stated_confidence}"
    return f"model probability {p:.2f}"


def confidence_words(answer: ClefAnswer, confidence: float) -> str:
    """The gate's number in words: "confidence 0.63", or the reader's stated confidence."""
    if answer.source == "reader":
        return f"the reader's stated confidence {answer.stated_confidence}"
    return f"confidence {confidence:.2f}"


def answer_confidence(answer: ClefAnswer, config: RulesConfig) -> float:
    """The confidence the gate reads: Clef's own, or the top option's probability (`config.confidence_source`)."""
    if config.confidence_source == "top_probability" and answer.probabilities:
        return max(answer.probabilities.values())
    return answer.confidence


def min_critical_confidence(answers: BuyerAnswers, config: RulesConfig) -> tuple[str, float]:
    """The critical question with the lowest confidence, and that confidence."""
    question = min(config.critical_questions, key=lambda q: answer_confidence(answers[q], config))
    return question, answer_confidence(answers[question], config)
