"""Clairic reads a seller message into the sell indication's fields.

Schema design (research/cloudflare-setup.md section 1): every `text` field makes Clairic take
another pass over the whole message, and each pass re-bills the input. So `issuer` is the only text
field; prices and amounts are `number`, the share type and structure are `enum`, the two flags are
`boolean`, and the expiry is a `date`. Clairic only reads: code multiplies (total value), scales
"$150k" from the span text, and finds offsets for fields that come back without a span.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models import ExtractedField, ExtractedSellIndication, SellIndication
from app.system_one.client import Usage, run

DEFAULT_READ_MODEL = "clairic-flash"  # T-01/T-02: both read every field right; flash was faster and stays at US$0.10/M after 1 Dec

FIELDS: dict[str, dict[str, Any]] = {
    "issuer": {
        "type": "text",
        "instructions": "The company whose shares are being sold, as written (e.g. 'Stripe').",
    },
    "pps": {
        "type": "number",
        "instructions": "The asking price per share in US dollars.",
    },
    "quantity": {
        "type": "number",
        "instructions": "The number of shares, options or units being sold.",
    },
    "share_type": {
        "type": "enum",
        "enum": ["common", "preferred", "vested_options", "rsu"],
        "instructions": "What is being sold: common shares, preferred shares, vested stock options, or RSUs.",
    },
    "transaction_type": {
        "type": "enum",
        "enum": ["direct", "fund"],
        "instructions": "direct if the shares themselves transfer to the buyer; fund if the buyer gets an interest in a fund or SPV that holds them.",
    },
    "needs_cashless_exercise": {
        "type": "boolean",
        "instructions": "True if the seller needs the buyer to fund the option exercise (cashless exercise).",
    },
    "partial_fill_allowed": {
        "type": "boolean",
        "instructions": "True if the seller accepts selling to several buyers in pieces (partial fills, splits). False if all to one buyer.",
    },
    "min_partial_usd": {
        "type": "number",
        "instructions": "The smallest piece in US dollars the seller accepts per buyer, if stated.",
    },
    "expiry_date": {
        "type": "date",
        "instructions": "The date the sell indication expires or must be completed by.",
    },
}

# Words that locate an enum or boolean value in the message, when Clairic gives no span.
KEYWORDS: dict[str, dict[Any, list[str]]] = {
    "share_type": {
        "common": ["common"],
        "preferred": ["preferred", "pref"],
        "vested_options": ["vested options", "options"],
        "rsu": ["rsus", "rsu"],
    },
    "transaction_type": {"direct": ["direct"], "fund": ["spv", "fund"]},
    "needs_cashless_exercise": {True: ["cashless"]},
    "partial_fill_allowed": {
        True: ["partial", "splits", "split", "pieces"],
        False: ["no partial", "all or none", "one buyer", "single buyer"],
    },
}

NUMBER_RE = re.compile(r"(?i)\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|m|mm|thousand|million)?\b")
SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6}


class IndicationReading(BaseModel):
    fields: ExtractedSellIndication
    model: str
    passes: int | None = None
    usage: Usage = Field(default_factory=Usage)
    raw: dict[str, Any] = Field(default_factory=dict)

    @property
    def total_value_usd(self) -> float | None:
        if self.fields.pps.value is None or self.fields.quantity.value is None:
            return None
        return round(self.fields.pps.value * self.fields.quantity.value, 2)

    def to_indication(self, **extra: Any) -> SellIndication:
        return self.fields.to_indication(**extra)


def parse_number(text: str) -> float | None:
    """'$150k' -> 150000, '19,000' -> 19000, '$1.2M' -> 1200000. None if no number."""
    match = NUMBER_RE.search(text)
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    return value * SCALE.get((match.group(2) or "").lower(), 1)


def find_number(message: str, value: float) -> tuple[int, int] | None:
    for match in NUMBER_RE.finditer(message):
        parsed = parse_number(match.group(0))
        if parsed is not None and abs(parsed - value) < 1e-6 * max(1, abs(value)):
            start = match.start() + (len(match.group(0)) - len(match.group(0).lstrip()))
            return (start, match.end())
    return None


DATE_PATTERNS = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), ["%Y-%m-%d"]),
    (re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"), ["%m/%d/%Y", "%m/%d/%y"]),
    (
        re.compile(r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b"),
        ["%b %d %Y", "%B %d %Y"],
    ),
    (
        re.compile(r"(?i)\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+\d{4}\b"),
        ["%d %b %Y", "%d %B %Y"],
    ),
]


def find_date(message: str, value: date) -> tuple[int, int] | None:
    for pattern, formats in DATE_PATTERNS:
        for match in pattern.finditer(message):
            text = re.sub(r"(?i)(\d)(st|nd|rd|th)", r"\1", match.group(0)).replace(",", "").replace(".", "")
            text = text.replace("Sept", "Sep").replace("sept", "sep")
            for fmt in formats:
                try:
                    if datetime.strptime(text, fmt).date() == value:
                        return (match.start(), match.end())
                except ValueError:
                    continue
    return None


def find_keyword(message: str, name: str, value: Any) -> tuple[int, int] | None:
    low = message.lower()
    for word in KEYWORDS.get(name, {}).get(value, []):
        match = re.search(rf"\b{re.escape(word)}", low)
        if match:
            return (match.start(), match.start() + len(word))
    return None


def _span(raw: Any) -> tuple[int, int] | None:
    if isinstance(raw, (list, tuple)) and len(raw) == 2 and all(isinstance(x, int) for x in raw):
        return (raw[0], raw[1])
    if isinstance(raw, dict) and "start" in raw and "end" in raw:
        return (int(raw["start"]), int(raw["end"]))
    return None


def build_field(name: str, answer: dict[str, Any] | None, message: str) -> ExtractedField:
    answer = answer or {}
    value = answer.get("value")
    span = _span(answer.get("span"))
    confidence = answer.get("confidence")
    p_null = float(answer.get("p_null") or 0.0)

    if value is not None:
        kind = FIELDS[name]["type"]
        if kind == "number":
            if span is not None:  # read the amount from the span text, so "$150k" is 150000
                parsed = parse_number(message[span[0] : span[1]])
                if parsed is not None:
                    value = parsed
            value = float(value)
            if name == "quantity":
                value = int(round(value))
            span = span or find_number(message, float(value))
        elif kind == "date":
            value = date.fromisoformat(str(value)[:10])
            span = span or find_date(message, value)
        elif kind == "text":
            value = str(value).strip()
            if span is None:
                at = message.lower().find(value.lower())
                span = (at, at + len(value)) if at >= 0 else None
        else:
            span = span or find_keyword(message, name, value)
    if confidence is None:
        confidence = 1 - p_null if value is not None else 0.0
    return ExtractedField(value=value, confidence=float(confidence), p_null=p_null, span=span)


async def read_indication(
    message: str, *, reference_date: date | None = None, model: str = DEFAULT_READ_MODEL
) -> IndicationReading:
    """Clairic reads the seller's message. Raises SystemOneUnavailable or SystemOneError on failure."""
    started = time.perf_counter()
    body: dict[str, Any] = {"state": message, "fields": FIELDS}
    if reference_date is not None:
        body["reference_date"] = reference_date.isoformat()
    reply = await run(model, body, tag="read_indication")
    response = reply["response"]
    answers = response.get("answers") or {}
    fields = ExtractedSellIndication(**{name: build_field(name, answers.get(name), message) for name in FIELDS})
    usage = Usage()
    usage.add_call(reply["input_tokens"], reply["usd"], reply["cached"])
    usage.seconds = time.perf_counter() - started
    return IndicationReading(
        fields=fields,
        model=model,
        passes=(response.get("usage") or {}).get("passes"),
        usage=usage,
        raw=answers,
    )
