"""Questions for the rep: where one missing fact would move a buyer between statuses.

For each buyer that passed the hard rules, take each critical question the model was unsure
about, try every possible answer through the same rules, and keep the question if the answers
lead to different statuses. One question per buyer, needs_look buyers first, then the largest
tickets; at most `config.max_rep_questions`.
"""

from __future__ import annotations

from app.models import (
    AnswerEffect,
    BuyerAccount,
    BuyerAnswers,
    BuyerEvaluation,
    ClefAnswer,
    RepQuestion,
    SellIndication,
)
from app.rules.config import DEFAULT_CONFIG, RulesConfig
from app.rules.routing import evaluate_buyer
from app.rules.score import LABELS, answer_confidence, confidence_words

# Option label -> answer value, per question the rep can settle.
OPTIONS: dict[str, dict[str, bool | str]] = {
    "issuer_interest": {"Interested": True, "Not interested": False},
    "structure_fit": {"Structure fits": "fits", "Structure does not fit": "mismatch"},
    "share_type_fit": {"Will take this share type": True, "Will not": False},
    "price_fit": {"In range": "in_range", "Borderline": "borderline", "Out of range": "out_of_range"},
}

# Words that point at the CRM note behind each question, for the quote.
KEYWORDS: dict[str, list[str]] = {
    "issuer_interest": ["interest", "watch", "looking", "mandate", "want", "paused", "pass"],
    "structure_fit": ["direct", "fund", "spv", "cap table", "dir only", "units"],
    "share_type_fit": ["option", "exercise", "rsu", "common", "pref", "share type"],
    "price_fit": ["pps", "price", "below", "discount", "last round", "cap", "under", "$", "%"],
}

STATUS_WORDS = {
    "suggested": "suggested",
    "needs_look": "needs a human look",
    "not_a_fit": "not a fit",
    "excluded": "excluded",
}


def question_text(question: str, buyer: BuyerAccount, indication: SellIndication) -> str:
    name, issuer = buyer.account_name, indication.issuer
    structure = "a direct investment" if indication.transaction_type == "direct" else "a fund investment"
    share_type = indication.share_type.replace("_", " ")
    return {
        "issuer_interest": f"Is {name} still interested in {issuer}?",
        "structure_fit": f"Will {name} take {issuer} as {structure}?",
        "share_type_fit": f"Will {name} take {issuer} {share_type}"
        + (" with cashless exercise?" if indication.needs_cashless_exercise else "?"),
        "price_fit": f"Is US${indication.pps:,.2f} per share within the price {name} will pay for {issuer}?",
    }[question]


def best_quote(notes: str, question: str, issuer: str, max_chars: int = 220) -> str:
    """The note entry that most likely holds the doubt: the most keyword hits, plus one for naming the issuer."""
    entries = [e.strip() for e in notes.split("\n") if e.strip()]  # one dated entry per line

    def hits(entry: str) -> int:
        low = entry.lower()
        return int(issuer.lower() in low) + sum(low.count(k) for k in KEYWORDS[question])

    best = max(entries, key=hits) if entries else notes
    return best if len(best) <= max_chars else best[: max_chars - 1].rstrip() + "…"


def apply_answer(
    answers_by_account: dict[str, BuyerAnswers], account_id: str, effect: AnswerEffect
) -> dict[str, BuyerAnswers]:
    """Return a copy of the answers with the rep's answer in place, as a certain answer."""
    updated = {k: dict(v) for k, v in answers_by_account.items()}
    updated.setdefault(account_id, {})[effect.question] = ClefAnswer.certain(effect.question, effect.value)
    return updated


def _outcomes(
    indication: SellIndication, buyer: BuyerAccount, answers: BuyerAnswers, question: str, config: RulesConfig
) -> dict[str, BuyerEvaluation]:
    out = {}
    for label, value in OPTIONS[question].items():
        trial = dict(answers)
        trial[question] = ClefAnswer.certain(question, value)
        out[label] = evaluate_buyer(indication, buyer, trial, config)
    return out


def propose_questions(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    evaluations: list[BuyerEvaluation],
    config: RulesConfig = DEFAULT_CONFIG,
) -> list[RepQuestion]:
    """The questions to put to the rep: the open doubts, in priority order, at most `config.max_rep_questions`."""
    return open_doubts(indication, buyers, evaluations, config)[: config.max_rep_questions]


def open_doubts(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    evaluations: list[BuyerEvaluation],
    config: RulesConfig = DEFAULT_CONFIG,
) -> list[RepQuestion]:
    """Every status-changing doubt, one per buyer (the least certain), in priority order, with no cap.

    An answer the rep gave (or the agent read from the notes) is a certain answer, so it is never a doubt."""
    by_id = {b.account_id: b for b in buyers}
    candidates: list[tuple[tuple, RepQuestion]] = []

    for evaluation in evaluations:
        if evaluation.status == "excluded" or not evaluation.answers:
            continue
        buyer = by_id[evaluation.account_id]
        unsure = sorted(
            (q for q in OPTIONS if answer_confidence(evaluation.answers[q], config) < config.low_confidence),
            key=lambda q: answer_confidence(evaluation.answers[q], config),
        )
        for question in unsure:
            outcomes = _outcomes(indication, buyer, evaluation.answers, question, config)
            if len({o.status for o in outcomes.values()}) < 2:
                continue
            changes = "; ".join(
                f"{label}: {STATUS_WORDS[o.status]}" + (f" (score {o.score:.0f})" if o.score is not None else "")
                for label, o in outcomes.items()
            )
            confidence = answer_confidence(evaluation.answers[question], config)
            rep_question = RepQuestion(
                id=f"Q-{buyer.account_id}-{question}",
                account_id=buyer.account_id,
                text=question_text(question, buyer, indication),
                quote=best_quote(buyer.crm_notes, question, indication.issuer),
                changes=f"Now {STATUS_WORDS[evaluation.status]}, {LABELS[question]} "
                f"{confidence_words(evaluation.answers[question], confidence)}. {changes}",
                options=list(OPTIONS[question]),
                effects={label: AnswerEffect(question=question, value=v) for label, v in OPTIONS[question].items()},
            )
            priority = (evaluation.status != "needs_look", -buyer.ticket_max_usd, confidence)
            candidates.append((priority, rep_question))
            break  # one question per buyer: the least certain one that matters

    candidates.sort(key=lambda c: c[0])
    return [q for _, q in candidates]
