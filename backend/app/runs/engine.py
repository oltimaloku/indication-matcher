"""The run engine: starts runs as background tasks, takes the rep's answers and actions, bounds the work.

A run works in segments: from the start to its first question (or to the end), then from each round of answers
to the next question or the end. Each segment is driven by System Two, the agent or the scripted driver. The
time limit counts working time only, never time spent waiting for the rep.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from app import db
from app.models import SellIndication
from app.rules.data import load_scenarios
from app.runs import scripted
from app.runs.providers import Provider, scenario_for_message
from app.runs.state import Run

logger = logging.getLogger(__name__)

RUNS: dict[str, Run] = {}
_tasks: set[asyncio.Task] = set()


def time_limit() -> float:
    return float(os.environ.get("RUN_TIME_LIMIT_SECONDS", "480"))


def message_time_limit() -> float:
    """Each rep message gets its own working time, so a run that is talked to often does not run out."""
    return float(os.environ.get("MESSAGE_TIME_LIMIT_SECONDS", "300"))


def default_modes() -> tuple[str, str]:
    return (os.environ.get("SYSTEM_ONE_MODE", "live"), os.environ.get("SYSTEM_TWO_MODE", "agent"))


class RunError(ValueError):
    """A request the engine refuses (bad input, wrong state)."""


class Busy(RunError):
    """The agent is working on this run; the interface holds the message and sends it when the run next stops."""


class PlainStop(RuntimeError):
    """A stop whose reason is already in plain words for the rep (a fatal tool refusal, an unfinished job)."""


GENERIC_FAILURE = ("Something went wrong on our side while I was working, so this run stopped. Nothing was sent. "
                   "The details are in the audit log; you can start again.")
TIMEOUT_FAILURE = ("This took longer than the time allowed, so I stopped. Nothing was sent. You can send me a "
                   "message to pick it up, or start again.")


def create_run(*, scenario_id: str | None = None, message: str | None = None, indication: dict | None = None,
               excluded_account_ids: list[str] | None = None, requires_qualified_purchaser: bool | None = None,
               system_one: str | None = None, system_two: str | None = None, opening: str | None = None,
               mode: str | None = None) -> Run:
    one, two = default_modes()
    one, two = system_one or one, system_two or two
    if one not in ("live", "canned") or two not in ("agent", "scripted"):
        raise RunError("system_one is live or canned; system_two is agent or scripted")
    scenario = None
    structured = None
    extras: dict[str, Any] = {}
    mode = mode or "interactive"
    if mode not in ("interactive", "auto"):
        raise RunError("mode is interactive or auto")
    if opening is not None and not opening.strip():
        raise RunError("Give the rep's message")
    if mode == "auto" and not opening:
        raise RunError("Full auto is for runs started from the rep's own words (opening)")
    if opening and two != "agent":
        raise RunError("A run from the rep's own words needs the agent (system_two: agent)")
    if opening:
        message = None  # search_crm finds the client and sets the seller message, scenario and its facts
    elif scenario_id:
        scenario = load_scenarios().get(scenario_id)
        if scenario is None:
            raise RunError(f"No scenario {scenario_id}")
        message = scenario.raw_message
    elif indication:
        try:
            structured = SellIndication(**indication)
        except Exception as error:
            raise RunError(f"Invalid indication: {error}") from error
    elif not (message and message.strip()):
        raise RunError("Give a scenario_id, a message or an indication")
    else:
        # A pasted message that is one of the scenarios carries that scenario's extras and date.
        scenario = scenario_for_message(message)
    if scenario is not None:
        ind = scenario.indication
        # Facts the seller's message does not carry as typed fields: they come with the scenario.
        extras = {"requires_qualified_purchaser": ind.requires_qualified_purchaser,
                  "excluded_account_ids": list(ind.excluded_account_ids), "last_round_pps": ind.last_round_pps}
    if not scenario and not structured and not opening:
        extras = {"requires_qualified_purchaser": bool(requires_qualified_purchaser),
                  "excluded_account_ids": list(excluded_account_ids or [])}
    elif structured is not None and excluded_account_ids:
        structured = structured.model_copy(update={"excluded_account_ids": list(excluded_account_ids)})
    run = Run(scenario=scenario, message=message, system_one_mode=one, system_two_mode=two, extras=extras,
              structured=structured, opening=opening.strip() if opening else None, mode=mode)
    RUNS[run.run_id] = run
    db.append(run.run_id, "run_started", {"scenario_id": scenario.id if scenario else None, "message": message, "indication": indication,
                                          "extras": extras, "system_one": one, "system_two": two,
                                          "opening": run.opening, "mode": mode})
    run.set_status("reading")
    persist(run)
    return run


def restore() -> int:
    """Load the stored runs into memory at start-up. Returns how many were restored."""
    from app.runs import store  # noqa: PLC0415

    n = 0
    for run in store.load_all():
        if run.run_id not in RUNS:
            RUNS[run.run_id] = run
            n += 1
    return n


def listing() -> list[dict]:
    """`GET /api/runs`: every run, newest first, with what the rep needs to pick one up."""
    out = []
    for run in RUNS.values():
        ind = run.indication
        if run.direction == "buyer":
            suggested = sum(1 for i in run.open_indications if i["status"] == "suggested")
            needs_look = sum(1 for i in run.open_indications if i["status"] == "needs_look")
        else:
            passed = run.passed()
            suggested = sum(1 for e in run.evaluations if e.status == "suggested" and e.account_id not in passed)
            needs_look = sum(1 for e in run.evaluations if e.status == "needs_look")
        out.append({
            "run_id": run.run_id, "direction": run.direction,
            "client": {"id": run.client["id"], "name": run.client["name"]} if run.client else None,
            "buyer": ({"account_id": run.buyer_record["account_id"], "account_name": run.buyer_record["account_name"]}
                      if run.buyer_record else None),
            "issuer": ind.issuer if ind is not None and run.direction == "seller" else
            (run.scenario.indication.issuer if run.scenario else None),
            "scenario_id": run.scenario.id if run.scenario else None,
            "mode": run.mode, "status": run.status, "created_at": run.created_at, "updated_at": run.updated_at,
            "suggested": suggested, "needs_look": needs_look, "open_questions": len(run.open_questions()),
            "expiry_date": ind.expiry_date.isoformat() if ind is not None and ind.expiry_date
            and run.direction == "seller" else None,
            "reopened": run.reopened,
            "passed": len(run.passed()) if run.direction == "seller" else 0,
        })
    out.sort(key=lambda r: r["updated_at"], reverse=True)
    return out


def provider_for(run: Run) -> Provider:
    def note(text: str) -> None:
        if text not in run.notes:
            run.notes.append(text)
            run.event("note", text)

    if not hasattr(run, "_provider"):
        run._provider = Provider(run.system_one_mode, on_note=note)  # type: ignore[attr-defined]
    return run._provider  # type: ignore[attr-defined]


def spawn(coro) -> asyncio.Task:
    task = asyncio.get_running_loop().create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def run_segment(run: Run, kind: str, payload: dict | None = None) -> None:
    """One piece of work, bounded by the run's remaining working time. Never raises."""
    remaining = message_time_limit() if kind == "message" else time_limit() - run.working_seconds
    began = time.monotonic()
    nudged = False
    run.busy = True
    try:
        if remaining <= 0:
            raise TimeoutError
        await asyncio.wait_for(_drive(run, kind, payload or {}), timeout=remaining)
        _close(run)
        # The agent stopped. Code checks it finished the job, nudges once, or fails with the reason.
        if run.status not in ("failed", "done") and not run.open_questions() and not _stopped_well(run, kind):
            if run.system_two_mode == "agent" and not nudged:
                nudged = True
                run.event("note", "The agent stopped before finishing; asking it once to finish")
                left = remaining - (time.monotonic() - began)
                if left <= 0:
                    raise TimeoutError
                await asyncio.wait_for(_drive(run, "nudge", {}), timeout=left)
                _close(run)
            if run.status not in ("failed", "done") and not run.open_questions() and not _stopped_well(run, kind):
                raise PlainStop(_incomplete(run))
    except TimeoutError:
        fail(run, f"Time limit: the run used its {remaining:.0f} seconds of working time", TIMEOUT_FAILURE)
    except PlainStop as error:
        fail(run, str(error), str(error))
    except Exception as error:  # noqa: BLE001 - every failure becomes a visible `failed` state
        logger.exception("run %s failed", run.run_id)
        fail(run, f"{type(error).__name__}: {error}", GENERIC_FAILURE)
    finally:
        run.working_seconds += time.monotonic() - began
        run.busy = False
        run.replying_to = None
    if run.status == "done":
        finished(run)
    elif run.open_questions() and run.status != "failed":
        run.set_status("asking")
    persist(run)


def _stopped_well(run: Run, kind: str) -> bool:
    """The agent may end a segment without finish_run in two cases. Code decides, and sets `done`:
    - a run from the rep's words that found no client or buyer: the agent's own message says what it can do;
    - a reply to a rep message on a run whose report is complete (an answer, a what-if, a re-plan redrafted)."""
    if run.opening and run.client is None and run.buyer_record is None and not run.evaluated():
        said = next((e["text"] for e in reversed(run.events) if e["step"] == "agent"
                     and not e["text"].startswith("System Two (")), None)
        run.summary = said or ("I could not tell who this is about. Tell me the name of a client who wants to sell, "
                               "or a buyer firm, and I will look them up.")
        db.append(run.run_id, "agent_message", {"text": run.summary, "why": "nothing to act on"}, actor="system_two")
        run.set_status("done")
        return True
    if kind in ("message", "nudge") and run.messages and run.summary and run.complete():
        run.set_status("done")
        return True
    return False


def _close(run: Run) -> None:
    if run.finish_requested and run.status not in ("failed", "done"):
        run.set_status("done")


def _name(run: Run, key: str) -> str:
    e = run.evaluation(key)
    if e is not None:
        return e.account_name
    ind = next((i for i in run.open_indications if i["indication_id"] == key), None)
    return f"the {ind['issuer']} sell indication" if ind else key


def _incomplete(run: Run) -> str:
    parts = []
    if not run.evaluated():
        parts.append("no buyers were evaluated" if run.direction == "seller" else "no sell indication was evaluated")
    if run.missing_drafts():
        parts.append("no draft for " + ", ".join(_name(run, k) for k in run.missing_drafts()))
    if run.unchecked_drafts():
        parts.append("unchecked drafts for " + ", ".join(_name(run, k) for k in run.unchecked_drafts()))
    return "The agent stopped before finishing: " + ("; ".join(parts) or "it never wrote its summary")


async def _drive(run: Run, kind: str, payload: dict) -> None:
    provider = provider_for(run)
    if run.system_two_mode == "scripted":
        if kind == "start":
            await scripted.start(run, provider)
        else:
            await scripted.answers(run, provider)
        return
    from app.agent import runner  # noqa: PLC0415 - the SDK is imported only when the agent runs

    await runner.drive(run, provider, kind, payload)


def fail(run: Run, reason: str, plain: str | None = None) -> None:
    """`reason` (raw) goes to `error` and the audit log only; the rep sees `plain`."""
    run.error = reason
    run.failure_reason = plain or GENERIC_FAILURE
    run.event("failed", run.failure_reason)
    run.set_status("failed")
    db.append(run.run_id, "run_finished", {"status": "failed", "reason": reason, "plain": run.failure_reason,
                                           "usage": _usage(run)})


def persist(run: Run) -> None:
    """Store the run at a stop, so it survives a restart. Never raises."""
    if os.environ.get("RUNS_STORE", "on").lower() == "off":
        return  # the eval harness keeps its runs out of the rep's list
    try:
        from app.runs import store  # noqa: PLC0415
    except ImportError:
        return
    try:
        store.save(run)
    except Exception:  # noqa: BLE001 - a store failure must not stop the run
        logger.exception("could not store run %s", run.run_id)


def finished(run: Run) -> None:
    run.event("record", "Wrote inputs, answers, outcomes and drafts to the audit log")
    db.append(run.run_id, "run_finished", {"status": "done", "summary": run.summary, "usage": _usage(run),
                                           "working_seconds": round(run.working_seconds, 1)})


def _usage(run: Run) -> dict:
    out = {"system_one": run.usage_one.public(), "system_two": run.usage_two.public()}
    if run.usage_reader.calls:
        out["reader"] = run.usage_reader.public()
    return out


def start(run: Run) -> asyncio.Task:
    return spawn(run_segment(run, "start"))


def get(run_id: str) -> Run:
    run = RUNS.get(run_id)
    if run is None:
        raise KeyError(run_id)
    return run


def answer(run: Run, question_id: str, text: str, rep: str | None = None) -> dict:
    """Record the rep's answer. An option is applied at once; free text waits for System Two to map it.
    When no question is left open, the run continues in the background."""
    from app.agent import operations as ops  # noqa: PLC0415

    if run.status != "asking" or run.busy:
        raise RunError(f"The run is {run.status}, not asking")
    q = next((x for x in run.questions if x.id == question_id), None)
    if q is None:
        raise RunError(f"No question {question_id}")
    if q.answer is not None:
        raise RunError(f"{question_id} is already answered")
    text = (text or "").strip()
    if not text:
        raise RunError("Give an answer")
    q.answer = text
    run.answer_log.append({"t": round(time.monotonic() - run.started, 3), "question_id": q.id, "answer": text,
                           "rep": rep})
    actor = f"rep:{rep}" if rep else "rep"
    option = next((o for o in q.effects if o == text), None)
    meta = run.question_meta.get(q.id, {})
    if option:
        ops.apply_option(run, q, option, actor=actor)
    elif meta.get("kind") == "terms" and q.options and text == q.options[0]:
        ops.confirm_terms(run, q, actor=actor)  # "Yes, use them": nothing to map
    else:
        run.question_meta.setdefault(q.id, {})["free_text"] = True
        db.append(run.run_id, "answer", {"question_id": q.id, "answer": text, "mapped_to": None,
                                         "note": "free text; System Two maps it"}, actor=actor,
                  account_id=q.account_id)
        run.event("ask", f"The rep answered {q.id} in their own words: “{text}”", q.account_id)
    if run.open_questions():
        run.set_status("asking")  # a re-run of the rules does not end the asking
        persist(run)
    else:
        run.set_status("ruling")
        run.busy = True
        spawn(run_segment(run, "answers", {"answered": [question_id]}))
    return {"ok": True, "status": run.status, "open_questions": [x.id for x in run.open_questions()]}


def message(run: Run, text: str, rep: str | None = None) -> dict:
    """The rep writes at any stop, including after the report. The agent reads it and chooses what to do.
    A message on a done run reopens it; the run works, then stops at `asking` or `done` again."""
    text = (text or "").strip()
    if not text:
        raise RunError("Give the message")
    if run.busy or run.status not in ("asking", "done"):
        if run.status == "failed":
            raise RunError("This run stopped on an error; start a new one")
        raise Busy("busy")
    if run.system_two_mode != "agent":
        raise RunError("This run is scripted; only the agent reads messages")
    actor = f"rep:{rep}" if rep else "rep"
    if run.status == "done":
        run.reopened += 1
        run.finish_requested = False
        db.append(run.run_id, "run_reopened", {"times": run.reopened}, actor=actor)
    msg = run.say("rep", text)
    if rep:
        msg["rep"] = rep
    db.append(run.run_id, "rep_message", {"id": msg["id"], "text": text, "while": run.status}, actor=actor)
    run.replying_to = msg["id"]
    run.busy = True
    run.set_status("ruling")
    spawn(run_segment(run, "message", {"message_id": msg["id"]}))
    return {"ok": True, "status": run.status}


ACTIONS = ("approve", "flag", "dismiss")


def act(run: Run, account_id: str, action: str, rep: str, note: str | None = None) -> dict:
    if action not in ACTIONS:
        raise RunError(f"action is one of {', '.join(ACTIONS)}")
    if not rep or not rep.strip():
        raise RunError("The rep's name is required")
    e = run.evaluation(account_id)
    if e is None:
        raise RunError(f"{account_id} is not a buyer in this run")
    if run.status != "done":
        raise RunError(f"The run is {run.status}; act once it is done")
    draft = run.drafts.get(account_id)
    if action == "approve" and draft is None:
        raise RunError(f"No draft for {account_id} to approve")
    record = {"action": action, "rep": rep.strip(), "at": db.now(), "note": note}
    run.actions[account_id] = record
    db.append(run.run_id, "rep_action", {
        **record,
        "status": e.status, "score": e.score, "score_parts": e.score_parts, "reasons": e.reasons,
        "allocation_usd": e.allocation_usd, "allocation_shares": e.allocation_shares,
        "draft": draft.public() if draft else None,
        "sent": False, "match_created": False,  # the tool never sends and never creates a match
    }, actor=f"rep:{rep.strip()}", account_id=account_id)
    run.event("record", f"{rep.strip()} chose {action} for {e.account_name}", account_id)
    persist(run)
    return {"ok": True, "action": record}
