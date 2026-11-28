"""Loaders for the synthetic data in backend/data/."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from app.models import BuyerAccount, BuyerAnswers, ClefAnswer, Scenario

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _read(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text())


@cache
def load_buyers() -> tuple[BuyerAccount, ...]:
    return tuple(BuyerAccount(**b) for b in _read("buyers.json")["buyers"])


@cache
def load_scenarios() -> dict[str, Scenario]:
    return {s["id"]: Scenario(**s) for s in _read("scenarios.json")["scenarios"]}


def load_canned_answers(scenario_id: str) -> dict[str, BuyerAnswers]:
    """Canned answers for one scenario, keyed by account_id. KeyError if the scenario has none."""
    raw = _read("canned_answers.json")["answers"][scenario_id]
    return {aid: {q: ClefAnswer(**a) for q, a in qs.items()} for aid, qs in raw.items()}


def canned_scenario_ids() -> list[str]:
    return list(_read("canned_answers.json")["answers"])
