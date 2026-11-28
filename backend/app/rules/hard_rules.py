"""Hard rules: decided from the records alone, before any model answer is read."""

from __future__ import annotations

from app.models import BuyerAccount, SellIndication
from app.rules.config import RulesConfig

NEEDS_SUITABILITY_CHECK = "needs_suitability_check"


def below_minimum(indication: SellIndication, config: RulesConfig) -> str | None:
    """The whole sell indication fails if shares x PPS is under the minimum transaction."""
    if indication.total_value_usd < config.min_transaction_usd:
        return (
            f"Sell indication is US${indication.total_value_usd:,.0f}, "
            f"below the US${config.min_transaction_usd:,.0f} minimum transaction"
        )
    return None


def eligibility_reason(indication: SellIndication, buyer: BuyerAccount) -> str | None:
    """Non-accredited buyers are always excluded; non-QPs where the indication requires a QP."""
    if buyer.eligibility == "non_accredited":
        return "Not an accredited investor"
    if indication.requires_qualified_purchaser and buyer.eligibility != "qualified_purchaser":
        return "Sell indication requires a qualified purchaser; buyer is an accredited investor only"
    return None


def exclusion_reason(indication: SellIndication, buyer: BuyerAccount) -> str | None:
    if buyer.account_id in indication.excluded_account_ids:
        return "On the exclusion list for this sell indication"
    return None


def hard_rule_reasons(indication: SellIndication, buyer: BuyerAccount, config: RulesConfig) -> list[str]:
    """Every hard rule that excludes this buyer. Empty means the buyer passes."""
    reasons = [
        below_minimum(indication, config),
        eligibility_reason(indication, buyer),
        exclusion_reason(indication, buyer),
    ]
    return [r for r in reasons if r]


def hard_rule_flags(buyer: BuyerAccount) -> list[str]:
    """Flags that do not exclude: a Canadian buyer who is not a permitted client needs a
    suitability determination before any match."""
    if buyer.jurisdiction == "CA" and not buyer.canadian_permitted_client:
        return [NEEDS_SUITABILITY_CHECK]
    return []
