"""An unanswered doubt is never shown as suggested.

Once the questions are over (drafting starts), every suggested buyer that still has a status-changing doubt (a
question the rules would ask, which neither the rep nor a verified note reading has settled) goes to needs a human
look, with the doubt as its reason, and takes no part of the split. The split is then recomputed over the buyers
still suggested. Pure: takes `route()`'s output and returns a new list.
"""

from __future__ import annotations

from app.models import BuyerAccount, BuyerEvaluation, SellIndication
from app.rules.config import DEFAULT_CONFIG, RulesConfig
from app.rules.questions import open_doubts
from app.rules.routing import STATUS_ORDER, apply_split

OPEN_DOUBT = "open_doubt"


def settle_open_doubts(
    indication: SellIndication,
    buyers: list[BuyerAccount],
    evaluations: list[BuyerEvaluation],
    config: RulesConfig = DEFAULT_CONFIG,
    passed: set[str] | frozenset[str] = frozenset(),
    amounts: dict[str, float] | None = None,
) -> list[BuyerEvaluation]:
    doubts = {q.account_id: q for q in open_doubts(indication, buyers, evaluations, config)}
    out: list[BuyerEvaluation] = []
    for e in evaluations:
        e = e.model_copy(deep=True)
        q = doubts.get(e.account_id)
        if e.status == "suggested" and q is not None:
            e.status = "needs_look"
            e.reasons = [f"Open doubt, not answered: {q.text} ({q.changes})"]
            e.flags = [*e.flags, OPEN_DOUBT]
        if e.status != "suggested":
            e.rank, e.allocation_shares, e.allocation_usd = None, None, None
        out.append(e)
    out.sort(key=lambda e: (STATUS_ORDER[e.status], -(e.score or 0), e.account_id))

    return apply_split(indication, buyers, out, config, passed, amounts)
