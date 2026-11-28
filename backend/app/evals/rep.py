"""The scripted rep: answers each question from the scenario's ground truth, or says it does not know.

Truth sources, in order. Both were written by worker C, who also wrote the expected outcomes, so the
"after answers" stage is partly circular: it measures what the system does with a rep who knows what the
scenario's author knows. It never answers with "the option that gives the expected status", and never
with "the first option".

1. **Indication questions** (`Q-IND-<field>`): the true value is the scenario's structured indication
   (`scenarios.json` -> `indication`). The rep answers in words, e.g. "The share type is preferred.", and
   System Two maps the words as it would for a real rep.
2. **Buyer questions** (`Q-<account>-<question>`): the true value is C's hand-written answer key
   (`canned_answers.json`, written from the CRM notes before the rules were run). The key counts as
   determining the answer only when its top probability is at least `KEY_SURE` (0.80). The rep then picks
   the option whose value equals the key's value, by its exact label.
3. Otherwise the rep says it does not know (`DONT_KNOW`), which System Two maps to "no change". The eval
   counts that question as unanswered.

Follow-up questions (`…-again`) get the same answer as the question they follow up.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.models import RepQuestion, Scenario
from app.rules.data import load_canned_answers

KEY_SURE = 0.80
DONT_KNOW = "I don't know, and I can't confirm that from what I have."

FIELD_WORDS = {
    "pps": "price per share", "quantity": "number of shares", "share_type": "share type",
    "transaction_type": "structure", "partial_fill_allowed": "partial fills allowed",
    "min_partial_usd": "minimum piece in US dollars", "needs_cashless_exercise": "cashless exercise needed",
    "expiry_date": "expiry date",
}
VALUE_WORDS = {"common": "common stock", "preferred": "preferred stock", "vested_options": "vested options",
               "rsu": "RSUs", "direct": "a direct investment (the shares transfer to the buyer)",
               "fund": "a fund investment (the buyer gets an interest in a Clarity fund)"}


@lru_cache(maxsize=None)
def _key(scenario_id: str) -> dict:
    try:
        return load_canned_answers(scenario_id)
    except Exception:  # noqa: BLE001 - no key for this scenario
        return {}


def _words(field: str, value: Any) -> str:
    if isinstance(value, bool):
        return f"{FIELD_WORDS[field].capitalize()}: {'yes' if value else 'no'}."
    if value is None:
        return f"The seller did not give a {FIELD_WORDS[field]}."
    shown = VALUE_WORDS.get(value, value) if isinstance(value, str) else value
    if hasattr(value, "isoformat"):
        shown = value.isoformat()
    return f"The {FIELD_WORDS[field]} is {shown}."


def _key_value(scenario: Scenario, account_id: str, question: str) -> tuple[Any, float] | None:
    answers = _key(scenario.id).get(account_id)
    if not answers or question not in answers:
        return None
    a = answers[question]
    probs = a.probabilities if hasattr(a, "probabilities") else a["probabilities"]
    value = a.value if hasattr(a, "value") else a["value"]
    if question == "readiness":  # the agent's options are "Ready to buy now" (3) and "Still paused" (0)
        ready = sum(p for k, p in probs.items() if int(k) >= 3)
        paused = sum(p for k, p in probs.items() if int(k) <= 1)
        if ready >= KEY_SURE:
            return 3, ready
        if paused >= KEY_SURE:
            return 0, paused
        return None
    top = max(probs.values())
    return (value, top) if top >= KEY_SURE else None


def answer(question: RepQuestion, meta: dict, scenario: Scenario) -> dict:
    """{text, determined, source, why} for one open question."""
    root_id = meta.get("follow_up_of") or question.id
    if meta.get("kind") == "indication":
        field = meta["field"]
        value = getattr(scenario.indication, field)
        return {"text": _words(field, value), "determined": True, "source": "scenarios.json indication",
                "why": f"true {field} = {value}", "root": root_id}
    effects = question.effects or {}
    if not question.account_id or not effects:
        return {"text": DONT_KNOW, "determined": False, "source": None, "why": "no buyer or options", "root": root_id}
    q_name = next(iter(effects.values())).question
    truth = _key_value(scenario, question.account_id, q_name)
    if truth is None:
        return {"text": DONT_KNOW, "determined": False, "source": "canned_answers.json",
                "why": f"no sure key value for {question.account_id} {q_name}", "root": root_id}
    value, p = truth
    label = next((lbl for lbl, eff in effects.items() if eff.value == value), None)
    if label is None:
        return {"text": DONT_KNOW, "determined": False, "source": "canned_answers.json",
                "why": f"key value {value!r} is not one of the options", "root": root_id}
    return {"text": label, "determined": True, "source": "canned_answers.json",
            "why": f"key {q_name} = {value!r} (p {p:.2f})", "root": root_id}
