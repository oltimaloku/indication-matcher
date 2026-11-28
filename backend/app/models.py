"""Typed records for the Sell Indication Matcher.

These models are the contract between slices: C (data and rules) writes them,
D (System One client), F (agent and API) and H (eval) read them. Field names
follow `GLOSSARY.md` and the API shape in `docs/roadmap.md`.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, computed_field, model_serializer

# ---------------------------------------------------------------------------
# Vocabularies
# ---------------------------------------------------------------------------

ShareType = Literal["common", "preferred", "vested_options", "rsu"]
TransactionType = Literal["direct", "fund"]  # direct investment / fund investment
Segment = Literal[
    "vc_fund", "secondary_fund", "family_office", "hedge_fund", "crossover_fund", "uhnw"
]
Eligibility = Literal["non_accredited", "accredited_investor", "qualified_purchaser"]
Jurisdiction = Literal["US", "CA"]
BuyerStatus = Literal["suggested", "needs_look", "excluded", "not_a_fit"]
QuestionKey = Literal[
    "issuer_interest", "structure_fit", "share_type_fit", "price_fit", "ticket_fit", "readiness"
]

# The six Clef questions and the answer values the rules expect.
# Slice D builds the Clef `criteria` from these lists; the rules read the same values.
STRUCTURE_FIT_OPTIONS = ["fits", "mismatch", "unknown"]
PRICE_FIT_OPTIONS = ["in_range", "borderline", "out_of_range", "no_price_stated"]
READINESS_LEVELS = ["paused", "dormant", "passive", "active", "urgent"]  # score 0..4
QUESTION_TYPES: dict[str, str] = {
    "issuer_interest": "noul",
    "structure_fit": "choice",
    "share_type_fit": "noul",
    "price_fit": "choice",
    "ticket_fit": "noul",
    "readiness": "score",
}


# ---------------------------------------------------------------------------
# Sell indication
# ---------------------------------------------------------------------------


class SellIndication(BaseModel):
    """A seller's non-binding order, as the rules see it (after Clairic has read it)."""

    issuer: str
    pps: float = Field(gt=0, description="Price per share in US$")
    quantity: int = Field(gt=0, description="Number of shares")
    share_type: ShareType
    transaction_type: TransactionType
    needs_cashless_exercise: bool = False
    partial_fill_allowed: bool = False
    min_partial_usd: float | None = Field(
        default=None, description="Smallest piece the seller accepts per match, if partial fills are allowed"
    )
    expiry_date: date | None = None
    requires_qualified_purchaser: bool = False
    excluded_account_ids: list[str] = Field(
        default_factory=list, description="The exclusion list for this sell indication"
    )
    last_round_pps: float | None = Field(
        default=None,
        description="Issuer's last-round price per share (synthetic). Context for Clef's price question, not read from the seller",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_value_usd(self) -> float:
        """Shares times PPS. Computed in code, never by a model."""
        return round(self.pps * self.quantity, 2)


T = TypeVar("T")


class ExtractedField(BaseModel, Generic[T]):
    """One field as Clairic returned it. `span` is [start, end] into the raw message, or None
    (number fields often carry no span; slice D may find offsets in code)."""

    value: T | None = None
    confidence: float = Field(ge=0, le=1)
    p_null: float = Field(default=0.0, ge=0, le=1)
    span: tuple[int, int] | None = None


class ExtractedSellIndication(BaseModel):
    """What Clairic read from a seller message, field by field.

    Fields the seller never states (exclusion list, QP requirement, last-round PPS) come from
    the rep or the scenario and are passed to `to_indication` directly.
    """

    issuer: ExtractedField[str]
    pps: ExtractedField[float]
    quantity: ExtractedField[int]
    share_type: ExtractedField[ShareType]
    transaction_type: ExtractedField[TransactionType]
    needs_cashless_exercise: ExtractedField[bool]
    partial_fill_allowed: ExtractedField[bool]
    min_partial_usd: ExtractedField[float]
    expiry_date: ExtractedField[date]

    def to_indication(self, **extra: Any) -> SellIndication:
        values = {name: getattr(self, name).value for name in type(self).model_fields}
        values = {k: v for k, v in values.items() if v is not None}
        return SellIndication(**values, **extra)


# ---------------------------------------------------------------------------
# Buyer accounts (Salesforce-shaped)
# ---------------------------------------------------------------------------


class Contact(BaseModel):
    name: str
    title: str


class BuyerAccount(BaseModel):
    account_id: str = Field(pattern=r"^SF-ACC-\d{3}$")
    account_name: str
    contact: Contact
    segment: Segment
    eligibility: Eligibility
    jurisdiction: Jurisdiction
    canadian_permitted_client: bool = False
    is_clarity_plus: bool = False
    closed_volume_12m_usd: float = 0
    ticket_min_usd: float
    ticket_max_usd: float
    watchlist: list[str] = Field(default_factory=list)
    crm_notes: str


# ---------------------------------------------------------------------------
# Clef answers
# ---------------------------------------------------------------------------


class ClefAnswer(BaseModel):
    """One Clef answer in one shape for all three question types.

    - noul: `value` is a bool (P(yes) >= 0.5), `probabilities` is {"yes": p, "no": 1 - p}.
      Clef returns only P(yes) for a noul, with no confidence, so we derive
      `confidence = max(p, 1 - p)`: how far the answer is from a coin flip.
    - choice: `value` is the chosen option, `probabilities` per option, Clef's own confidence.
    - score: `value` is the level 0..4, `probabilities` keyed by level "0".."4", Clef's confidence.

    These are model probabilities, not calibrated ones, until the eval measures them.
    Use the `from_*` constructors so every slice derives the same values.
    """

    value: bool | str | int
    probabilities: dict[str, float]
    confidence: float = Field(ge=0, le=1)
    # Set only on an answer the second-stage reader gave (JUDGE_READER=claude): `source` is "reader",
    # `stated_confidence` the reader's own word (high, medium, low; not a probability) and `quote` the note words
    # that support it, checked word for word, or "not stated". Absent from the dump when unset, so a run with the
    # reader off serialises exactly as before.
    source: str | None = None
    stated_confidence: str | None = None
    quote: str | None = None

    @model_serializer(mode="wrap")
    def _drop_unset_reader_fields(self, handler):  # noqa: ANN001, ANN202
        out = handler(self)
        if isinstance(out, dict):
            for key in ("source", "stated_confidence", "quote"):
                if out.get(key) is None:
                    out.pop(key, None)
        return out

    @classmethod
    def from_noul(cls, p_yes: float) -> ClefAnswer:
        p = min(max(float(p_yes), 0.0), 1.0)
        return cls(value=p >= 0.5, probabilities={"yes": p, "no": round(1 - p, 6)}, confidence=max(p, 1 - p))

    @classmethod
    def from_choice(cls, probabilities: dict[str, float], confidence: float | None = None) -> ClefAnswer:
        best = max(probabilities, key=probabilities.__getitem__)
        conf = probabilities[best] if confidence is None else confidence
        return cls(value=best, probabilities=dict(probabilities), confidence=conf)

    @classmethod
    def from_score(cls, probabilities: dict[str, float], confidence: float | None = None) -> ClefAnswer:
        probs = {str(k): v for k, v in probabilities.items()}
        best = max(probs, key=probs.__getitem__)
        conf = probs[best] if confidence is None else confidence
        return cls(value=int(best), probabilities=probs, confidence=conf)

    @classmethod
    def from_raw(cls, question: str, raw: dict[str, Any]) -> ClefAnswer:
        """Convert a raw Clef answer (research/cloudflare-setup.md section 1) into a ClefAnswer.

        noul -> {"noul": p}; choice -> {"choice", "probabilities", "confidence"};
        score -> {"score", "legend", "probabilities", "confidence"}. Score probabilities may be
        keyed by level label or index, or be a list lowest level first; all become "0".."4".
        Clef has not been called yet (roadmap), so slice D should confirm these shapes.
        """
        kind = QUESTION_TYPES[question]
        if kind == "noul":
            return cls.from_noul(raw["noul"])
        if kind == "choice":
            return cls.from_choice(raw["probabilities"], raw.get("confidence"))
        raw_probs = raw["probabilities"]
        if isinstance(raw_probs, list):  # a list ordered lowest level first
            raw_probs = {str(i): p for i, p in enumerate(raw_probs)}
        probs = {}
        for key, p in raw_probs.items():
            level = READINESS_LEVELS.index(key) if key in READINESS_LEVELS else int(key)
            probs[str(level)] = p
        return cls.from_score(probs, raw.get("confidence"))

    @classmethod
    def certain(cls, question: str, value: bool | str | int) -> ClefAnswer:
        """An answer the rep supplied: probability 1 on one value."""
        kind = QUESTION_TYPES[question]
        if kind == "noul":
            return cls.from_noul(1.0 if value else 0.0)
        if kind == "choice":
            options = STRUCTURE_FIT_OPTIONS if question == "structure_fit" else PRICE_FIT_OPTIONS
            return cls.from_choice({o: 1.0 if o == value else 0.0 for o in options}, 1.0)
        return cls.from_score({str(i): 1.0 if i == int(value) else 0.0 for i in range(5)}, 1.0)

    def p(self, key: str) -> float:
        return self.probabilities.get(key, 0.0)

    def expected_score(self) -> float:
        """For a score answer: the probability-weighted level, 0..4."""
        return sum(int(k) * v for k, v in self.probabilities.items())


# question key -> answer, for one buyer
BuyerAnswers = dict[str, ClefAnswer]


# ---------------------------------------------------------------------------
# Rule outcomes
# ---------------------------------------------------------------------------


class BuyerEvaluation(BaseModel):
    """The rules' outcome for one buyer on one sell indication. Matches `buyers[]` in the API."""

    account_id: str
    account_name: str
    segment: Segment
    eligibility: Eligibility
    is_clarity_plus: bool
    answers: BuyerAnswers = Field(default_factory=dict)
    status: BuyerStatus
    score: float | None = None
    score_parts: dict[str, float] = Field(default_factory=dict)
    min_confidence: float | None = Field(
        default=None, description="Lowest confidence across the four critical questions"
    )
    rank: int | None = Field(default=None, description="1 = first suggested buyer")
    reasons: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    allocation_usd: float | None = None
    allocation_shares: int | None = None


class AnswerEffect(BaseModel):
    """What one rep answer does: set `question` for `account_id` to `value` with certainty."""

    question: QuestionKey
    value: bool | str | int


class RepQuestion(BaseModel):
    """A question for the rep where one missing fact would move a buyer between statuses."""

    id: str
    account_id: str | None
    text: str
    quote: str = Field(description="The CRM note the doubt comes from, quoted")
    changes: str = Field(description="What each answer would do to the buyer's status")
    options: list[str]
    effects: dict[str, AnswerEffect] = Field(
        description="Option label -> the answer it sets; apply with rules.questions.apply_answer"
    )
    answer: str | None = None


class Scenario(BaseModel):
    """One sell indication with its ground truth, for the demo and the eval."""

    id: str
    title: str
    split: Literal["tune", "report"]
    as_of: date = Field(description="The date the scenario happens; 'stale' is measured from here")
    raw_message: str
    indication: SellIndication
    expected_suggested: list[str]
    expected_needs_look: list[str]
    expected_excluded: list[str]
    hard_case: str


class SystemUsage(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0


class RunUsage(BaseModel):
    system_one: SystemUsage = Field(default_factory=SystemUsage)  # Cloudflare: Clairic, Clef-flash, Clef
    system_two: SystemUsage = Field(default_factory=SystemUsage)  # Claude through the Agent SDK
