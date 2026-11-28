"""The second stage, in code: who the reader reads (the shortlist) and how its answers join stage one's (the merge).

Stage one is unchanged: the hard rules, Clef-flash on every remaining buyer, then the rules. With
`JUDGE_READER=claude`, Claude then reads the full notes of a shortlist of buyers and answers the same six questions
with the same options, a stated confidence (high, medium, low) and a quote. This module holds the two pure steps
around that call; the call itself is `app/runs/reader.py`.

- `shortlist()` decides, from stage one's routing, which buyers are read, and records why or why not for every one.
- `merge()` checks every quote word for word against that buyer's notes and puts each checked answer in place of
  stage one's, with `source="reader"`. An answer whose quote is not in the notes is dropped and stage one's stays.
  The rules, the score and the split then run on the merged answers exactly as before. Nothing here sets a status
  or a score.
"""

from __future__ import annotations

from typing import Any

from app.models import (
    PRICE_FIT_OPTIONS,
    QUESTION_TYPES,
    READINESS_LEVELS,
    STRUCTURE_FIT_OPTIONS,
    BuyerAccount,
    BuyerAnswers,
    BuyerEvaluation,
    ClefAnswer,
)
from app.rules.config import DEFAULT_CONFIG, READER_CONFIG, ReaderConfig, RulesConfig
from app.rules.routing import TICKET_BELOW_PIECE, is_large

NOT_STATED = "not stated"
MIN_QUOTE = 8  # the same floor as the agent's read_from_notes
LEVELS = ("high", "medium", "low")

# The options the reader picks from, per question: the same values Clef-flash's criteria use.
OPTIONS: dict[str, list[str]] = {
    "issuer_interest": ["yes", "no"],
    "structure_fit": list(STRUCTURE_FIT_OPTIONS),
    "share_type_fit": ["yes", "no"],
    "price_fit": list(PRICE_FIT_OPTIONS),
    "ticket_fit": ["yes", "no"],
    "readiness": list(READINESS_LEVELS),
}
assert set(OPTIONS) == set(QUESTION_TYPES)


# ---------------------------------------------------------------------------
# the shortlist
# ---------------------------------------------------------------------------


def shortlist(
    items: list[tuple[str, BuyerEvaluation, BuyerAccount]],
    config: RulesConfig = DEFAULT_CONFIG,
    reader: ReaderConfig = READER_CONFIG,
) -> dict[str, dict[str, Any]]:
    """key -> {"read": bool, "why": str} for every item, from stage one's routing.

    An item is one buyer on one sell indication: (key, stage one's evaluation, the buyer). The key is the account
    id when a run starts from a seller, and the indication id when it starts from a buyer.
    Read: every suggested or needs-a-look item; one within `reader.score_margin` of the score bar; a large buyer
    with at least `reader.large_min_interest` issuer interest. Never: an item a hard rule excluded, one with no
    stage-one answers, or one whose record's top ticket rules it out (no answer can change that).
    At most `reader.max_buyers`, best placed first; the rest are recorded as over the cap.
    """
    bar = config.suggest_min_score
    out: dict[str, dict[str, Any]] = {}
    wanted: list[tuple[tuple, str, str]] = []
    order = {"suggested": 0, "needs_look": 1, "not_a_fit": 2}
    for key, e, buyer in items:
        if e.status == "excluded":
            out[key] = {"read": False, "why": "a hard rule excluded this buyer"}
            continue
        if not e.answers:
            out[key] = {"read": False, "why": "no stage-one answers to check"}
            continue
        if TICKET_BELOW_PIECE in e.flags:
            out[key] = {"read": False, "why": "the record's top ticket is below the smallest piece; "
                                              "no answer changes that"}
            continue
        score = e.score or 0.0
        interest = e.answers["issuer_interest"].p("yes")
        if e.status == "suggested":
            why = "suggested after the filter"
        elif e.status == "needs_look":
            why = "needs a human look after the filter"
        elif score >= bar - reader.score_margin:
            why = f"score {score:.0f}, within {reader.score_margin:.0f} of the bar of {bar:.0f}"
        elif is_large(buyer, config) and interest >= reader.large_min_interest:
            why = f"large buyer with issuer interest {interest:.2f}"
        else:
            out[key] = {"read": False, "why": f"not a fit after the filter (score {score:.0f}), not near "
                                              "the bar and not a large buyer with some interest"}
            continue
        wanted.append(((order[e.status], -score, key), key, why))
    wanted.sort()
    for i, (_key, account_id, why) in enumerate(wanted):
        if i < reader.max_buyers:
            out[account_id] = {"read": True, "why": why}
        else:
            out[account_id] = {"read": False, "why": f"{why}, but over the cap of {reader.max_buyers} buyers per read"}
    return out


def to_read(decisions: dict[str, dict[str, Any]]) -> list[str]:
    return [aid for aid, d in decisions.items() if d["read"]]


# ---------------------------------------------------------------------------
# the merge
# ---------------------------------------------------------------------------


def _norm(text: str) -> str:
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return " ".join(text.split())


def quote_found(quote: str, notes: str) -> bool:
    """The quote is in the notes word for word (whitespace and quote marks normalised), at least MIN_QUOTE long."""
    q = _norm(quote or "").strip().strip('"').strip()
    return len(q) >= MIN_QUOTE and q in _norm(notes)


def reader_answer(question: str, option: str, level: str, quote: str, stage_one: ClefAnswer | None,
                  reader: ReaderConfig = READER_CONFIG) -> ClefAnswer:
    """The reader's answer in the shape the rules read. The chosen option gets the weight its stated confidence
    maps to; the rest is spread over the other options in proportion to stage one's answer (evenly if none)."""
    weight = reader.confidence_weight[level]
    options = OPTIONS[question]
    keys = {"readiness": [str(i) for i in range(len(READINESS_LEVELS))],
            "issuer_interest": ["yes", "no"], "share_type_fit": ["yes", "no"],
            "ticket_fit": ["yes", "no"]}.get(question, options)
    chosen = keys[options.index(option)]
    others = [k for k in keys if k != chosen]
    base = {k: (stage_one.p(k) if stage_one is not None else 0.0) for k in others}
    total = sum(base.values())
    probs = {chosen: weight}
    for k in others:
        probs[k] = (1 - weight) * (base[k] / total if total > 0 else 1 / len(others))
    probs = {k: round(v, 6) for k, v in probs.items()}
    kind = QUESTION_TYPES[question]
    if kind == "noul":
        made = ClefAnswer.from_noul(probs["yes"])
    elif kind == "choice":
        made = ClefAnswer.from_choice(probs, weight)
    else:
        made = ClefAnswer.from_score(probs, weight)
    return made.model_copy(update={"source": "reader", "stated_confidence": level, "quote": quote})


def merge(
    stage_one: dict[str, BuyerAnswers],
    replies: dict[str, dict[str, Any]],
    notes: dict[str, str],
    reader: ReaderConfig = READER_CONFIG,
) -> tuple[dict[str, BuyerAnswers], dict[str, dict[str, dict[str, Any]]]]:
    """Merge the reader's replies into stage one's answers.

    `replies`: key -> question -> {"option", "confidence", "quote"} as the reader returned them.
    `notes`: key -> the notes the reader was given for that key (the buyer's notes, rep notes included).
    Returns (merged answers, trail). Every key in `stage_one` is kept; only checked reader answers replace an
    answer. The trail, per key and question: {"used": bool, "why": str, "reader": {...} | None,
    "stage_one": dumped stage-one answer}.
    """
    merged = {k: dict(v) for k, v in stage_one.items()}
    trail: dict[str, dict[str, dict[str, Any]]] = {}
    for key, reply in replies.items():
        if key not in merged:
            continue
        rows: dict[str, dict[str, Any]] = {}
        for question in QUESTION_TYPES:
            before = merged[key].get(question)
            got = (reply or {}).get(question)
            row: dict[str, Any] = {"used": False, "reader": got if isinstance(got, dict) else None,
                                   "stage_one": before.model_dump(mode="json") if before is not None else None}
            if not isinstance(got, dict):
                row["why"] = "no answer from the reader"
            elif got.get("option") not in OPTIONS[question]:
                row["why"] = f"option {got.get('option')!r} is not one of the fixed options"
            elif got.get("confidence") not in LEVELS:
                row["why"] = f"stated confidence {got.get('confidence')!r} is not high, medium or low"
            else:
                quote = str(got.get("quote") or "").strip()
                if quote.lower().strip(' ."') == NOT_STATED:
                    if got["option"] in reader.not_stated_options:
                        row["used"], row["why"] = True, "not stated, and the option means the notes are silent"
                        quote = NOT_STATED
                    else:
                        row["why"] = "not stated: no quote to check, so stage one's answer stays"
                elif quote_found(quote, notes.get(key, "")):
                    row["used"], row["why"] = True, "quote found in the notes word for word"
                else:
                    row["why"] = "quote not found in the notes word for word; dropped, stage one's answer stays"
                if row["used"]:
                    merged[key][question] = reader_answer(question, got["option"], got["confidence"], quote,
                                                          before, reader)
            rows[question] = row
        trail[key] = rows
    return merged, trail
