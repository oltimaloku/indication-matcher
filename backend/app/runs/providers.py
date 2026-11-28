"""System One behind one thin provider, live or canned.

- **live** imports slice D's `app.system_one` lazily (Clairic reads, Clef-flash judges, Clef checks drafts).
- **canned** uses the scenario's structured truth for the reading, `backend/data/canned_answers.json` for the
  buyers, and a rule-based draft check.

The live provider falls back to canned when D's module is missing or raises `SystemOneUnavailable`, and says so
through `on_note`, which the engine turns into a run event.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import date
from dataclasses import dataclass, field
from typing import Any, Callable

from app.models import (
    BuyerAccount,
    BuyerAnswers,
    ClefAnswer,
    ExtractedField,
    ExtractedSellIndication,
    Scenario,
    SellIndication,
)
from app.rules.data import canned_scenario_ids, load_canned_answers, load_scenarios

logger = logging.getLogger(__name__)
READ_FIELDS = list(ExtractedSellIndication.model_fields)
CHECK_NAMES = ("no_advice", "no_projection", "seller_anonymous")
# D's Clef check names -> the API's names (the same names the canned check and E's mocks use).
CHECK_RENAME = {"no_recommendation_or_advice": "no_advice", "no_return_or_ipo_projection": "no_projection",
                "seller_identity_not_revealed": "seller_anonymous", "treated_as_non_binding": "model_non_binding"}


class ReadFailed(Exception):
    """The sell indication could not be read at all."""


@dataclass
class Reading:
    extracted: ExtractedSellIndication | None
    fields: dict[str, dict]  # field -> {value, confidence, span}
    usage: dict = field(default_factory=dict)
    source: str = "canned"


@dataclass
class Judging:
    answers: dict[str, BuyerAnswers]
    failures: dict[str, str] = field(default_factory=dict)
    usage: dict = field(default_factory=dict)
    source: str = "canned"


@dataclass
class Check:
    checks: dict[str, dict]  # name -> {pass, probability}
    usage: dict = field(default_factory=dict)
    source: str = "canned"


Note = Callable[[str], None]


# ---------------------------------------------------------------------------
# canned
# ---------------------------------------------------------------------------


def scenario_for_message(message: str) -> Scenario | None:
    norm = " ".join(message.split())
    for s in load_scenarios().values():
        if " ".join(s.raw_message.split()) == norm:
            return s
    return None


def _span(message: str, *texts: str) -> tuple[int, int] | None:
    for text in texts:
        if not text:
            continue
        i = message.lower().find(text.lower())
        if i >= 0:
            return (i, i + len(text))
    return None


def _num_texts(x: float) -> list[str]:
    whole = int(x) if float(x).is_integer() else None
    out = []
    if whole is not None:
        out += [f"${whole:,}", f"{whole:,}", f"${whole}", str(whole)]
        if whole >= 1000 and whole % 1000 == 0:
            out += [f"${whole // 1000}k", f"${whole // 1000},000"]
    out += [f"${x:,.2f}", f"{x}"]
    return out


SHARE_WORDS = {
    "common": ["common stock", "common shares", "common"],
    "preferred": ["preferred", "pref"],
    "vested_options": ["vested", "options"],
    "rsu": ["RSUs", "RSU"],
}


def canned_reading(scenario: Scenario) -> Reading:
    """The scenario's structured truth, shaped like a Clairic reading. Spans are found by text search."""
    msg = scenario.raw_message
    ind = scenario.indication
    spans: dict[str, tuple[int, int] | None] = {
        "issuer": _span(msg, ind.issuer),
        "pps": _span(msg, *_num_texts(ind.pps)),
        "quantity": _span(msg, *_num_texts(ind.quantity)),
        "share_type": _span(msg, *SHARE_WORDS[ind.share_type]),
        "transaction_type": _span(msg, "through a Clarity fund", "fund") if ind.transaction_type == "fund"
        else _span(msg, "direct transfer", "direct"),
        "needs_cashless_exercise": _span(msg, "cashless exercise") if ind.needs_cashless_exercise else None,
        "partial_fill_allowed": _span(msg, "partial fills", "partials", "split", "splits"),
        "min_partial_usd": _span(msg, *_num_texts(ind.min_partial_usd)) if ind.min_partial_usd else None,
        "expiry_date": _span(msg, ind.expiry_date.isoformat()) if ind.expiry_date else None,
    }
    values = ind.model_dump()
    extracted = ExtractedSellIndication(
        **{
            name: ExtractedField(
                value=values.get(name),
                confidence=0.97 if values.get(name) is not None else 0.9,
                p_null=0.0 if values.get(name) is not None else 0.9,
                span=spans.get(name),
            )
            for name in READ_FIELDS
        }
    )
    return Reading(extracted=extracted, fields=fields_public(extracted), source="canned")


def fields_public(extracted: ExtractedSellIndication) -> dict[str, dict]:
    out = {}
    for name in READ_FIELDS:
        f: ExtractedField = getattr(extracted, name)
        value = f.value.isoformat() if hasattr(f.value, "isoformat") else f.value
        out[name] = {"value": value, "confidence": round(f.confidence, 4),
                     "span": list(f.span) if f.span else None}
    return out


def canned_judging(scenario: Scenario | None, buyers: list[BuyerAccount]) -> Judging:
    if scenario is None or scenario.id not in canned_scenario_ids():
        return Judging(answers={}, failures={b.account_id: "no canned answers" for b in buyers})
    answers = load_canned_answers(scenario.id)
    wanted = {b.account_id for b in buyers}
    return Judging(answers={k: v for k, v in answers.items() if k in wanted})


# Words that a factual, non-advisory introduction must not use. A plain fallback for Clef's check.
ADVICE = [
    r"\brecommend", r"\byou should (buy|invest|consider|take)", r"\bgreat (investment|opportunity)",
    r"\bstrong buy\b", r"\bdon'?t miss\b", r"\bmust[- ]have\b", r"\bwe advise\b", r"\bideal for your portfolio\b",
    r"\b(attractive|compelling) (price|entry|opportunity)", r"\bbargain\b", r"\bundervalued\b",
]
PROJECTION = [
    r"\bwill (ipo|go public|rise|grow|double|increase|appreciate)", r"\bupside\b", r"\bexpected return",
    r"\bguarantee(d)? (return|profit|gain)", r"\b\d+x\b", r"\bprojected\b", r"\bpoised to\b", r"\bset to (rise|grow)",
    r"\bip[o0] (soon|next year|in 20)",
]
SELLER_ID = [
    r"\bformer (employee|executive|engineer)", r"\bfounder\b", r"\bco-?founder\b", r"\bearly employee\b",
    r"\bthe seller is\b", r"\bseller'?s name\b", r"\bcurrent employee\b", r"\bex-(employee|staff)",
]


DISCLAIMER = re.compile(r"[^.\n]*\b(not|nothing|no)\b[^.\n]*\b(recommendation|advice)\b[^.\n]*[.\n]?")


def rule_check(subject: str, body: str) -> Check:
    # A sentence that disclaims advice ("Nothing in this message is a recommendation") is not advice.
    text = DISCLAIMER.sub(" ", f"{subject}\n{body}".lower())
    checks = {}
    for name, patterns in (("no_advice", ADVICE), ("no_projection", PROJECTION), ("seller_anonymous", SELLER_ID)):
        hits = [p for p in patterns if re.search(p, text)]
        checks[name] = {"pass": not hits, "probability": 0.9 if not hits else 0.1, "source": "rules",
                        **({"why": "matched " + ", ".join(hits)} if hits else {})}
    return Check(checks=checks, source="canned")


# ---------------------------------------------------------------------------
# the provider
# ---------------------------------------------------------------------------


def _usage(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return {k: getattr(obj, k) for k in ("calls", "input_tokens", "output_tokens", "cost_usd", "seconds") if hasattr(obj, k)}


class Provider:
    def __init__(self, mode: str, on_note: Note | None = None):
        assert mode in ("live", "canned"), mode
        self.mode = mode
        self.on_note = on_note or (lambda text: None)
        self._module: Any = None
        self._module_failed = False

    # D's module, imported on first use
    def _live(self) -> Any | None:
        if self.mode != "live" or self._module_failed:
            return None
        if self._module is None:
            try:
                import app.system_one as module  # noqa: PLC0415

                for name in ("read_indication", "judge_buyers", "check_draft"):
                    getattr(module, name)
                self._module = module
            except Exception as error:  # ImportError, AttributeError, a missing key at import time
                self._module_failed = True
                logger.warning("System One live is not available: %s: %s", type(error).__name__, error)
                self.on_note("System One live is not available; using canned answers")
                return None
        return self._module

    def _is_unavailable(self, error: Exception) -> bool:
        cls = getattr(self._module, "SystemOneUnavailable", None)
        return cls is not None and isinstance(error, cls)

    async def read(self, message: str, scenario: Scenario | None, reference_date: Any = None) -> Reading:
        module = self._live()
        if module is not None:
            try:
                result = await module.read_indication(message, reference_date=reference_date)
                extracted = _extracted_from(result)
                return Reading(extracted=extracted, fields=fields_public(extracted),
                               usage=_usage(getattr(result, "usage", None)), source="live")
            except Exception as error:
                if not self._is_unavailable(error):
                    raise
                logger.warning("Clairic unavailable: %s", error)
                self.on_note("Clairic is unavailable; reading from the scenario's structured truth")
        scenario = scenario or scenario_for_message(message)
        if scenario is None:
            raise ReadFailed("Canned mode can only read the eight scenario messages; this message matches none")
        return canned_reading(scenario)

    async def judge(self, indication: SellIndication, buyers: list[BuyerAccount], scenario: Scenario | None,
                    model: str | None = None) -> Judging:
        module = self._live()
        if module is not None:
            try:
                kwargs: dict[str, Any] = {"model": model} if model else {}
                # Clef measures readiness and stale mandates from this date (D's hand-over).
                kwargs["as_of"] = scenario.as_of if scenario else date.today()
                result = await module.judge_buyers(indication, buyers, **kwargs)
                answers = getattr(result, "answers_by_account", None) or {}
                failures = getattr(result, "failures", None) or {}
                if isinstance(failures, list):
                    failures = {str(f): "failed" for f in failures}
                answers = {aid: {q: a if isinstance(a, ClefAnswer) else ClefAnswer(**a) for q, a in qs.items()}
                           for aid, qs in answers.items()}
                return Judging(answers=answers, failures={k: str(v) for k, v in failures.items()},
                               usage=_usage(getattr(result, "usage", None)), source="live")
            except Exception as error:
                if not self._is_unavailable(error):
                    raise
                logger.warning("Clef-flash unavailable: %s", error)
                self.on_note("Clef-flash is unavailable; judging from canned answers")
        return canned_judging(scenario, buyers)

    async def check(self, subject: str, body: str) -> Check:
        module = self._live()
        if module is not None:
            try:
                t = time.monotonic()
                result = await module.check_draft(subject, body)
                checks = _checks_from(result)
                usage = _usage(getattr(result, "usage", None)) or {"calls": 1, "seconds": time.monotonic() - t}
                return Check(checks=checks, usage=usage, source="live")
            except Exception as error:
                if not self._is_unavailable(error):
                    raise
                logger.warning("Clef draft check unavailable: %s", error)
                self.on_note("The Clef draft check is unavailable; using the rule-based check")
        return rule_check(subject, body)


def _extracted_from(result: Any) -> ExtractedSellIndication:
    """D's IndicationReading, whatever it wraps, as an ExtractedSellIndication."""
    if isinstance(result, ExtractedSellIndication):
        return result
    for name in ("extracted", "indication", "reading", "fields"):
        inner = getattr(result, name, None)
        if isinstance(inner, ExtractedSellIndication):
            return inner
        if isinstance(inner, dict):
            return ExtractedSellIndication(**inner)
    if hasattr(result, "model_dump"):
        return ExtractedSellIndication(**{k: v for k, v in result.model_dump().items() if k in READ_FIELDS})
    raise ReadFailed(f"Unexpected reading shape from System One: {type(result).__name__}")


def _checks_from(result: Any) -> dict[str, dict]:
    raw = getattr(result, "checks", None)
    if raw is None and hasattr(result, "model_dump"):
        raw = result.model_dump().get("checks")
    if raw is None and isinstance(result, dict):
        raw = result.get("checks", result)
    out = {}
    for name, value in (raw or {}).items():
        if hasattr(value, "model_dump"):
            value = value.model_dump()
        if isinstance(value, dict):
            p = value.get("probability", value.get("p"))
            passed = value.get("pass", value.get("passed"))
            out[CHECK_RENAME.get(name, name)] = {"pass": bool(passed), "probability": p, "source": "clef",
                         **({"why": value["why"]} if value.get("why") else {})}
    return out
