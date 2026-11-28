"""The partial-fill split: dollars and whole shares per suggested buyer, in rank order.

Each piece becomes its own match (its own transaction and STN) on the platform.
"""

from __future__ import annotations

import math

from app.models import BuyerAccount, SellIndication
from app.rules.config import RulesConfig


def piece_minimum(indication: SellIndication, config: RulesConfig) -> float:
    """The smallest piece allowed: the minimum transaction, or the seller's minimum if higher."""
    return max(config.min_transaction_usd, indication.min_partial_usd or 0)


def whole_shares(usd: float, pps: float) -> int:
    return math.floor(usd / pps + 1e-9)


def split(indication: SellIndication, ranked: list[BuyerAccount], config: RulesConfig,
          amounts: dict[str, float] | None = None) -> dict[str, int]:
    """Shares per account_id for buyers in rank order. See `plan()`."""
    return plan(indication, ranked, config, amounts)[0]


def plan(indication: SellIndication, ranked: list[BuyerAccount], config: RulesConfig,
         amounts: dict[str, float] | None = None) -> tuple[dict[str, int], dict[str, str]]:
    """Shares per account_id, and a plain reason for each buyer given no piece.

    - No buyer is given a piece below their own minimum ticket (`ticket_min_usd`) or the piece minimum.
    - Amounts the rep recorded from a call (`amounts`, US$) replace that buyer's top ticket as their cap, and
      those buyers are placed first, in rank order; the rest follow in rank order.
    - Partial fills not allowed: the first buyer whose cap covers the whole sell indication (and whose minimum
      ticket it meets) gets all of it; nobody else gets a piece.
    - Partial fills allowed: each buyer takes up to their cap of what remains, in whole shares. A piece that
      would leave a remainder smaller than the piece minimum is shrunk so the remainder stays usable, unless that
      would take it below the buyer's own minimum. Shares nobody can take stay unallocated.
    - Then, a buyer left out only because what was left is under their own minimum gets exactly that minimum when
      the higher-placed buyer with the most room above its own minimum can give it up (never a stated amount).
    """
    amounts = amounts or {}
    pps = indication.pps
    total = indication.total_value_usd
    order = [b for b in ranked if b.account_id in amounts] + [b for b in ranked if b.account_id not in amounts]
    reasons: dict[str, str] = {}

    def cap(b: BuyerAccount) -> float:
        return amounts.get(b.account_id, b.ticket_max_usd)

    if not indication.partial_fill_allowed:
        for buyer in order:
            if cap(buyer) >= total and (buyer.account_id in amounts or buyer.ticket_min_usd <= total):
                for other in order:
                    if other.account_id != buyer.account_id:
                        reasons[other.account_id] = ("No partial fills: the whole sell indication goes to one buyer, "
                                                     "and a higher-placed buyer can take all of it")
                return {buyer.account_id: indication.quantity}, reasons
            reasons[buyer.account_id] = (f"No partial fills, and their {'stated amount' if buyer.account_id in amounts else 'top ticket'} "
                                         f"US${cap(buyer):,.0f} is below the whole sell indication, US${total:,.0f}")
        return {}, reasons

    minimum = piece_minimum(indication, config)
    min_shares = math.ceil(minimum / pps - 1e-9)
    remaining = indication.quantity
    out: dict[str, int] = {}
    for buyer in order:
        stated = buyer.account_id in amounts
        floor_usd = minimum if stated else max(minimum, buyer.ticket_min_usd)
        floor_shares = math.ceil(floor_usd / pps - 1e-9)
        left_usd = remaining * pps
        if remaining < min_shares:
            reasons[buyer.account_id] = "The sell indication is fully split among higher-placed buyers"
            continue
        if remaining < floor_shares:
            reasons[buyer.account_id] = (f"Their minimum ticket, US${buyer.ticket_min_usd:,.0f}, is more than what is "
                                         f"left of the sell indication, US${left_usd:,.0f}")
            continue
        shares = min(remaining, whole_shares(cap(buyer), pps))
        if shares < floor_shares:
            what = "stated amount" if stated else "top ticket"
            reasons[buyer.account_id] = (f"Their {what}, US${cap(buyer):,.0f}, is below the smallest piece they can take, "
                                         f"US${floor_usd:,.0f}")
            continue
        leftover = remaining - shares
        if 0 < leftover < min_shares and remaining - min_shares >= floor_shares:
            # Do not strand a remainder too small for anyone: shrink this piece so it leaves one.
            shares = remaining - min_shares
        out[buyer.account_id] = shares
        remaining -= shares
    # Make room: a buyer left out because what was left is under their own minimum gets a piece when higher-placed
    # buyers can give up some of theirs and still keep at least their own minimum.
    floors = {b.account_id: math.ceil((minimum if b.account_id in amounts else max(minimum, b.ticket_min_usd))
                                      / pps - 1e-9) for b in order}
    for buyer in order:
        aid = buyer.account_id
        if aid in out or whole_shares(cap(buyer), pps) < floors[aid]:
            continue
        need = floors[aid] - remaining
        donors = sorted((d for d in out if d not in amounts and out[d] - floors[d] >= need),
                        key=lambda d: out[d] - floors[d], reverse=True)
        if need <= 0 or not donors:
            continue
        out[donors[0]] -= need
        out[aid] = floors[aid]
        remaining = 0
        reasons.pop(aid, None)
    return out, reasons
