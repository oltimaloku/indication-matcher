"""Every threshold and weight the rules use, in one place.

Tune these on the two tuning scenarios (T-01 Lambda, T-02 Kraken) only; the six reported
scenarios are scored with whatever this file says at the time.
"""

from __future__ import annotations

from pydantic import BaseModel


class RulesConfig(BaseModel):
    # --- Hard rules -------------------------------------------------------
    # Clarity's minimum transaction: shares x PPS must be at least US$25,000.
    min_transaction_usd: float = 25_000

    # --- High-confidence mismatch -> not_a_fit ----------------------------
    # A buyer is dropped only when Clef is this sure of the mismatch.
    structure_mismatch_p: float = 0.75  # P(structure_fit = "mismatch") at or above this
    share_type_refusal_p: float = 0.75  # P(share_type_fit = no) at or above this
    no_interest_p: float = 0.80  # P(issuer_interest = no) at or above this
    price_out_of_range_p: float = 0.75  # P(price_fit = "out_of_range") at or above this
    ticket_mismatch_p: float = 0.80  # P(ticket_fit = no) at or above this

    # --- Score out of 100 -------------------------------------------------
    # Base weights sum to 97 so the ClarityPlus tie-breaker can take a buyer to 100 without a cap.
    weight_issuer_interest: float = 30  # x P(yes)
    weight_structure_fit: float = 18  # x (P(fits) + 0.5 x P(unknown))
    weight_price_fit: float = 20  # x the price credit below, weighted by probability
    weight_share_type_fit: float = 8  # x P(yes)
    weight_ticket_fit: float = 8  # x P(yes)
    weight_readiness: float = 13  # x expected level / 4
    clarity_plus_bonus: float = 3  # small tie-breaker, shown as its own score part

    # Credit per price answer: in range is full credit; no stated price is a mild unknown.
    price_credit: dict[str, float] = {
        "in_range": 1.0,
        "no_price_stated": 0.65,
        "borderline": 0.45,
        "out_of_range": 0.0,
    }
    structure_unknown_credit: float = 0.5  # share of the structure weight for P(unknown)

    # A buyer at or above this score (and not dropped by a rule) is suggested.
    # Tuned on T-02: at 65, SF-ACC-005 (a coin-flip share-type answer) was suggested at 65.4.
    suggest_min_score: float = 70

    # --- Readiness gate ---------------------------------------------------
    # Readiness is only 13 points, so a stale or paused buyer could still score high.
    # If P(readiness is paused or dormant, level 0 or 1) is at or above this, the buyer is
    # not suggested: a large buyer with some interest needs a look, anyone else is not a fit.
    not_ready_p: float = 0.6

    # --- Needs a human look -----------------------------------------------
    # A large buyer: ClarityPlus, or a top ticket at least this size.
    large_buyer_ticket_usd: float = 500_000
    # "Some issuer interest": P(issuer_interest = yes) at or above this.
    needs_look_min_interest: float = 0.45
    # An answer on a critical question below this confidence is "low confidence".
    # Tuned by H on T-01/T-02 with live Clef-flash answers (app/evals/tune.py): was 0.62 on Clef's own
    # confidence. On that scale every value from 0.40 to 0.90 routed identically, because Clef-flash's own
    # confidence on choice answers sits at 0.06-0.30 even for correctly suggested buyers, so the gate was
    # always true. On the top probability, 0.62 missed T-02's planted SF-ACC-005 (lowest critical top
    # probability 0.63); 0.70 is the lowest tested value that catches it. One buyer decides this value.
    low_confidence: float = 0.70
    # Which number "confidence" means for that gate (and for the rep questions):
    # "clef" is Clef's own confidence for choice/score answers (max(p, 1-p) for a noul);
    # "top_probability" is the chosen option's probability. They are the same for a noul, so this puts
    # all three answer types on one probability scale. Chosen by H, see docs/handovers/h-eval.md.
    confidence_source: str = "top_probability"
    # The questions whose doubt can send a large buyer to needs_look.
    critical_questions: tuple[str, ...] = ("issuer_interest", "structure_fit", "share_type_fit", "price_fit")

    # --- Rep questions ----------------------------------------------------
    max_rep_questions: int = 3  # at most this many questions per run


DEFAULT_CONFIG = RulesConfig()


class ReaderConfig(BaseModel):
    """The second stage: Claude reads the notes of a shortlist of buyers after the filter (`JUDGE_READER=claude`).

    Kept apart from `RulesConfig` so the rules' config hash, stamped into rounds 1 to 3, does not change.
    Tuned on T-01 and T-02 only (docs/handovers/t-filter-then-read.md).
    """

    # --- The shortlist: who gets a careful read --------------------------------------------------------------
    # Every suggested and every needs-a-look buyer is read: these are the ones the rep will see.
    # A buyer not a fit but within this many points below the score bar is read too: one answer read differently
    # could move them over it (SC-05's SF-ACC-009 was 67 against 70 in round 1).
    score_margin: float = 10
    # A large buyer (ClarityPlus or top ticket >= RulesConfig.large_buyer_ticket_usd) is read when stage one gives
    # at least this P(issuer interest = yes): a large buyer is costly to miss, and a weak "yes" is the case where
    # the notes may say more than Clef-flash read.
    large_min_interest: float = 0.30
    # At most this many buyers in one read, best placed first (suggested, needs a look, then by score). One call
    # with about a dozen buyers' notes stays well inside one reply.
    max_buyers: int = 12

    # --- The reader's stated confidence -> the number the rules read ----------------------------------------
    # The reader states "high", "medium" or "low". It is the reader's own statement, not a probability. The rules
    # read one number per answer, so each word maps to the weight put on the chosen option; the rest is spread
    # over the other options in proportion to stage one's answer. Bands that matter to the rules: below
    # RulesConfig.low_confidence (0.70) the doubt stays open (a question or needs a look); 0.70 to 0.74 settles the
    # doubt without a mismatch drop; 0.75 or more can drop a buyer on a mismatch (structure, share type, price;
    # 0.80 for interest and ticket).
    confidence_weight: dict[str, float] = {"high": 0.90, "medium": 0.72, "low": 0.55}
    # A "not stated" answer has no quote to check, so it keeps stage one's answer, except for the options that
    # mean the notes are silent or unclear: there the silence is the answer.
    not_stated_options: tuple[str, ...] = ("no_price_stated", "unknown")

    # --- The call ---------------------------------------------------------------------------------------------
    timeout_seconds: float = 240  # past this the run goes on with stage one's answers, and says so
    budget_usd: float = 1.0  # the Agent SDK's cap for the one call


READER_CONFIG = ReaderConfig()
