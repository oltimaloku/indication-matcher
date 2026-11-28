"""One run's whole state. `Run.public()` is the roadmap's `GET /api/runs/{run_id}` shape."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from app import db
from app.models import (
    AnswerEffect,
    BuyerAccount,
    BuyerAnswers,
    BuyerEvaluation,
    RepQuestion,
    Scenario,
    SellIndication,
)

STATUSES = ("reading", "judging", "ruling", "asking", "drafting", "done", "failed")
QUESTION_ORDER = ["issuer_interest", "structure_fit", "share_type_fit", "price_fit", "ticket_fit", "readiness"]


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    turns: int = 0

    def add(self, other: Any) -> None:
        """Add a `models.SystemUsage`, D's `Usage`, another `Usage` or a dict with the same names."""
        get = (lambda k: other.get(k, 0)) if isinstance(other, dict) else (lambda k: getattr(other, k, 0))
        self.calls += int(get("calls") or 0)
        self.input_tokens += int(get("input_tokens") or 0)
        self.output_tokens += int(get("output_tokens") or 0)
        self.cost_usd += float(get("cost_usd") or 0.0)
        self.seconds += float(get("seconds") or 0.0)
        self.turns += int(get("turns") or 0)

    def public(self) -> dict:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": round(self.cost_usd, 4),
            "seconds": round(self.seconds, 1),
            "turns": self.turns,
        }


@dataclass
class Draft:
    account_id: str
    for_status: str  # suggested or needs_look
    brief: list[str]
    subject: str
    body: str
    flags: list[str] = field(default_factory=list)  # e.g. a quote removed because it is not in the notes
    checks: dict[str, dict] = field(default_factory=dict)
    attempts: int = 1  # 2 after the one revision
    for_allocation_usd: float | None = None  # the piece the brief was written for
    stale: str | None = None  # why the draft no longer matches the buyer (a re-plan); it must be redrafted

    def public(self) -> dict:
        return {
            "brief": self.brief,
            "subject": self.subject,
            "body": self.body,
            "checks": self.checks,
            "for_status": self.for_status,
            "needs_look": self.for_status == "needs_look",
            "flags": self.flags,
            "attempts": self.attempts,
            "checks_pass": bool(self.checks) and all(c.get("pass") for c in self.checks.values()),
            "stale": self.stale,
        }


@dataclass
class _Need:
    """A draft the buyer direction needs: one per suggested or needs-look sell indication."""

    account_id: str  # the indication_id


@dataclass
class Run:
    scenario: Scenario | None
    message: str | None
    system_one_mode: str  # "live" or "canned"
    system_two_mode: str  # "agent" or "scripted"
    extras: dict = field(default_factory=dict)  # requires_qualified_purchaser, excluded_account_ids, last_round_pps
    structured: SellIndication | None = None  # when the rep typed the indication in a form
    # The chat-first desk: the rep's own opening words, the agent mode, and what search_crm found.
    opening: str | None = None
    mode: str = "interactive"  # "interactive" (asks and waits) or "auto" (never stops; records assumptions)
    client: dict | None = None
    crm_misses: int = 0
    assumptions: list[dict] = field(default_factory=list)
    run_id: str = field(default_factory=lambda: "run-" + uuid.uuid4().hex[:10])
    status: str = "reading"
    error: str | None = None
    created_at: str = field(default_factory=db.now)
    started: float = field(default_factory=time.monotonic)
    working_seconds: float = 0.0  # time spent working, not waiting for the rep

    # what was read
    reading: dict | None = None  # field -> {value, confidence, span}, the public shape
    indication: SellIndication | None = None
    missing_fields: list[str] = field(default_factory=list)

    # what was judged and ruled
    buyers_all: list[BuyerAccount] = field(default_factory=list)
    model_answers: dict[str, BuyerAnswers] = field(default_factory=dict)  # as System One gave them
    judge_failures: dict[str, str] = field(default_factory=dict)
    judged_for: str | None = None  # the indication the answers were judged on
    overrides: list[tuple[str, AnswerEffect, str]] = field(default_factory=list)  # (account_id, effect, question_id)
    evaluations: list[BuyerEvaluation] = field(default_factory=list)
    proposed: list[RepQuestion] = field(default_factory=list)  # the rules' own proposals, latest route
    open_doubts: list[RepQuestion] = field(default_factory=list)  # every status-changing doubt, uncapped
    doubts_settled: bool = False  # drafting started: open doubts on suggested buyers became needs_look
    agent_readings: list[dict] = field(default_factory=list)  # doubts the agent settled by quoting the notes
    answer_log: list[dict] = field(default_factory=list)  # what the rep sent, in order, with t (for replays)

    # the conversation after the first stop (docs/conversation-contract.md)
    direction: str = "seller"  # "seller" (a sell indication, as before) or "buyer" (start from a buyer)
    messages: list[dict] = field(default_factory=list)  # {id, from: rep|agent, text, at, t}
    what_ifs: list[dict] = field(default_factory=list)
    rep_facts: list[dict] = field(default_factory=list)
    outcomes: list[dict] = field(default_factory=list)
    rejudged: dict[str, str] = field(default_factory=dict)  # account_id (or indication_id) -> when
    reopened: int = 0
    updated_at: str = field(default_factory=db.now)
    failure_reason: str | None = None  # plain words for the rep; `error` keeps the raw text for the audit log
    busy: bool = False  # a segment is running; a message now gets 409 busy
    replying_to: str | None = None  # the rep message the current segment answers
    # the buyer direction
    buyer_record: dict | None = None  # the buyer's record, as GET /api/buyers shows it
    open_indications: list[dict] = field(default_factory=list)  # one per open sell indication, with its routing

    # the conversation with the rep
    questions: list[RepQuestion] = field(default_factory=list)
    question_meta: dict[str, dict] = field(default_factory=dict)  # id -> {kind, field, reasks, free_text}
    drafts: dict[str, Draft] = field(default_factory=dict)
    actions: dict[str, dict] = field(default_factory=dict)
    finish_requested: bool = False  # finish_run passed its checks
    summary: str | None = None  # the agent's closing statement: what it knows and does not know

    events: list[dict] = field(default_factory=list)
    snapshots: list[dict] = field(default_factory=list)  # for the replay: state at each status change
    usage_one: Usage = field(default_factory=Usage)
    usage_two: Usage = field(default_factory=Usage)
    # The second-stage reader (JUDGE_READER=claude): its own usage, and one entry per read. Shown only when used.
    usage_reader: Usage = field(default_factory=Usage)
    reader_reads: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # provider fallbacks etc., also shown as events

    # ---- events and status -----------------------------------------------------------------------------------
    def event(self, step: str, text: str, account_id: str | None = None) -> None:
        self.updated_at = db.now()
        ev = {"at": self.updated_at, "t": round(time.monotonic() - self.started, 3), "step": step, "text": text}
        if account_id:
            ev["account_id"] = account_id
        self.events.append(ev)

    def say(self, who: str, text: str) -> dict:
        """One message in the conversation: the rep's words, or the agent's reply to them."""
        self.updated_at = db.now()
        msg = {"id": f"M-{len(self.messages) + 1}", "from": who, "text": text, "at": self.updated_at,
               "t": round(time.monotonic() - self.started, 3)}
        self.messages.append(msg)
        return msg

    def set_status(self, status: str) -> None:
        assert status in STATUSES, status
        if status != self.status:
            self.updated_at = db.now()
            self.status = status
            self.snapshots.append({"t": round(time.monotonic() - self.started, 3), "status": status,
                                   "state": self.public(with_events=False)})

    # ---- lookups -----------------------------------------------------------------------------------------------
    def buyer(self, account_id: str) -> BuyerAccount | None:
        return next((b for b in self.buyers_all if b.account_id == account_id), None)

    def evaluation(self, account_id: str) -> BuyerEvaluation | None:
        return next((e for e in self.evaluations if e.account_id == account_id), None)

    def open_questions(self) -> list[RepQuestion]:
        return [q for q in self.questions if q.answer is None]

    def outcome_of(self, account_id: str) -> dict | None:
        return next((o for o in reversed(self.outcomes) if o["account_id"] == account_id), None)

    def passed(self) -> set[str]:
        return {aid for aid in {o["account_id"] for o in self.outcomes}
                if (self.outcome_of(aid) or {}).get("outcome") == "passed"}

    def stated_amounts(self) -> dict[str, float]:
        out = {}
        for aid in {o["account_id"] for o in self.outcomes}:
            o = self.outcome_of(aid)
            if o and o["outcome"] == "wants_amount" and o.get("amount_usd"):
                out[aid] = float(o["amount_usd"])
        return out

    def needs_drafts(self) -> list:
        if self.direction == "buyer":
            return [_Need(i["indication_id"]) for i in self.open_indications if i["status"] in ("suggested", "needs_look")]
        passed = self.passed()
        return [e for e in self.evaluations if e.status in ("suggested", "needs_look") and e.account_id not in passed]

    def missing_drafts(self) -> list[str]:
        return [e.account_id for e in self.needs_drafts()
                if e.account_id not in self.drafts or self.drafts[e.account_id].stale]

    def evaluated(self) -> bool:
        return bool(self.open_indications) if self.direction == "buyer" else bool(self.evaluations)

    def complete(self) -> bool:
        """Everything the report needs is there: buyers evaluated, every needed draft written and checked."""
        return self.evaluated() and not self.missing_drafts() and not self.unchecked_drafts() and not self.open_questions()

    def unchecked_drafts(self) -> list[str]:
        return [aid for aid, d in self.drafts.items() if not d.checks]

    # ---- public shape ------------------------------------------------------------------------------------------
    def public(self, with_events: bool = True) -> dict:
        indication = None
        if self.reading is not None:
            indication = dict(self.reading)
            if self.indication is not None:
                indication["total_value_usd"] = self.indication.total_value_usd
                for name in ("requires_qualified_purchaser", "excluded_account_ids"):
                    indication.setdefault(
                        name, {"value": getattr(self.indication, name), "confidence": 1.0, "span": None}
                    )
            else:
                indication["total_value_usd"] = None
            indication["missing"] = list(self.missing_fields)
        buyers = []
        for e in self.evaluations:
            d = e.model_dump(mode="json")
            d["answers"] = {q: d["answers"][q] for q in QUESTION_ORDER if q in d["answers"]}
            for a in d["answers"].values():
                # Both values, for the interface and the eval: Clef's own `confidence` (kept as the rules
                # read it) and the top probability, which for choice and score answers sits well above it.
                a["top_probability"] = round(max(a["probabilities"].values()), 4) if a["probabilities"] else None
            if e.account_id in self.judge_failures:
                d["flags"] = d["flags"] + ["judge_failed"]
            d["rep_action"] = self.actions.get(e.account_id)
            outcome = self.outcome_of(e.account_id)
            d["outcome"] = outcome["outcome"] if outcome else None
            d["rejudged_at"] = self.rejudged.get(e.account_id)
            buyers.append(d)
        questions = []
        for q in self.questions:
            d = q.model_dump(mode="json")
            d.pop("effects", None)
            meta = self.question_meta.get(q.id, {})
            d["asked_by"] = meta.get("asked_by", "rules")
            d["mapped_to"] = meta.get("mapped_to")
            d["kind"] = meta.get("kind", "buyer")
            d["outcomes"] = meta.get("outcomes")
            if self.direction == "buyer":
                d["indication_id"] = q.account_id
            questions.append(d)
        out = {
            "run_id": self.run_id,
            "scenario_id": self.scenario.id if self.scenario else None,
            "message": self.message,
            "opening": self.opening,
            "mode": self.mode,
            "client": self.client,
            "assumptions": list(self.assumptions),
            "agent_readings": list(self.agent_readings),
            "doubts_settled": self.doubts_settled,
            "status": self.status,
            "error": self.error,
            "created_at": self.created_at,
            "modes": {"system_one": self.system_one_mode, "system_two": self.system_two_mode},
            "indication": indication,
            "buyers": buyers,
            "questions": questions,
            "drafts": {aid: d.public() for aid, d in self.drafts.items()},
            "summary": self.summary,
            "usage": {"system_one": self.usage_one.public(), "system_two": self.usage_two.public()},
            "notes": self.notes,
            "direction": self.direction,
            "messages": list(self.messages),
            "what_ifs": list(self.what_ifs),
            "rep_facts": list(self.rep_facts),
            "outcomes": list(self.outcomes),
            "reopened": self.reopened,
            "updated_at": self.updated_at,
            "failure": {"reason": self.failure_reason or "The run stopped on an error. The details are in the audit log."}
            if self.status == "failed" else None,
        }
        if self.usage_reader.calls:
            out["usage"]["reader"] = self.usage_reader.public()
        if self.reader_reads:
            out["reader_reads"] = list(self.reader_reads)
        if self.direction == "buyer":
            out["buyer"] = self.buyer_record
            out["indications"] = [dict(i) for i in self.open_indications]
        if with_events:
            out["events"] = list(self.events)
        return out
