"""The HTTP API (roadmap "API shape"). The interface polls `GET /api/runs/{run_id}`; nothing streams."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app import db
from app.api import hosting
from app.rules.data import load_scenarios
from app.runs import engine, replay

router = APIRouter(prefix="/api")
EVAL_PATH = Path(__file__).resolve().parents[2] / "data" / "eval_results.json"


class StartRun(BaseModel):
    opening: str | None = Field(default=None, description="The rep's own words; the agent finds the client in the CRM")
    mode: Literal["interactive", "auto"] | None = None
    scenario_id: str | None = None
    message: str | None = None
    indication: dict | None = Field(default=None, description="A structured sell indication (the form)")
    excluded_account_ids: list[str] | None = None
    requires_qualified_purchaser: bool | None = None
    system_one: Literal["live", "canned"] | None = None
    system_two: Literal["agent", "scripted"] | None = None


class Answer(BaseModel):
    question_id: str
    answer: str
    rep: str | None = None


class Message(BaseModel):
    text: str
    rep: str | None = None


class Action(BaseModel):
    action: Literal["approve", "flag", "dismiss"]
    rep: str
    note: str | None = None


def _run(run_id: str):
    try:
        return engine.get(run_id)
    except KeyError:
        raise HTTPException(404, f"No run {run_id}") from None


@router.get("/health")
def health() -> dict:
    one, two = engine.default_modes()
    try:
        import app.system_one as s1  # noqa: PLC0415

        live = s1.available()
    except Exception:  # noqa: BLE001
        live = False
    return {"ok": True, "system_one_default": one, "system_two_default": two, "system_one_keys": live,
            "runs_in_memory": len(engine.RUNS), **hosting.health_fields()}


@router.post("/runs")
async def start_run(body: StartRun, request: Request) -> dict:
    sid = hosting.admit(request, counts=True)  # hosted only: the daily cap and the concurrency limits
    try:
        run = engine.create_run(**body.model_dump())
    except engine.RunError as error:
        raise HTTPException(400, str(error)) from None
    hosting.own(run.run_id, sid)
    hosting.count("new", run.run_id)
    engine.start(run)
    return {"run_id": run.run_id, "status": run.status}


@router.get("/runs")
def list_runs() -> dict:
    """Every run (stored in SQLite, restored at start-up), newest first."""
    return {"runs": engine.listing()}


@router.get("/runs/{run_id}")
async def get_run(run_id: str) -> dict:
    return _run(run_id).public()


@router.post("/runs/{run_id}/answers")
async def post_answer(run_id: str, body: Answer) -> dict:
    run = _run(run_id)
    try:
        return engine.answer(run, body.question_id, body.answer, rep=body.rep)
    except engine.RunError as error:
        raise HTTPException(409, str(error)) from None


@router.post("/runs/{run_id}/messages")
async def post_message(run_id: str, body: Message, request: Request) -> dict:
    """The rep writes at any stop (`asking` or `done`). A message on a done run reopens it. 409 busy while working.
    Hosted, a message that reopens a done run counts against the daily cap."""
    run = _run(run_id)
    reopens = run.status == "done" and not run.busy
    if not run.busy and run.status in ("asking", "done"):
        sid = hosting.admit(request, counts=reopens)
        hosting.own(run.run_id, sid)
    try:
        out = engine.message(run, body.text, rep=body.rep)
        if reopens:
            hosting.count("reopen", run.run_id)
        return out
    except engine.Busy:
        raise HTTPException(409, "busy") from None
    except engine.RunError as error:
        raise HTTPException(409, str(error)) from None


@router.post("/runs/{run_id}/buyers/{account_id}/action")
async def post_action(run_id: str, account_id: str, body: Action) -> dict:
    run = _run(run_id)
    try:
        return engine.act(run, account_id, body.action, body.rep, body.note)
    except engine.RunError as error:
        raise HTTPException(409, str(error)) from None


@router.get("/runs/{run_id}/audit")
def get_audit(run_id: str) -> dict:
    rows = db.rows(run_id)
    if not rows and run_id not in engine.RUNS:
        raise HTTPException(404, f"No audit rows for {run_id}")
    return {"run_id": run_id, "rows": rows}


@router.post("/runs/{run_id}/replay")
def save_replay(run_id: str, name: str | None = None) -> dict:
    run = _run(run_id)
    try:
        path = replay.save(run, name)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    return {"ok": True, "scenario_id": run.scenario.id if run.scenario else None, "name": path.stem,
            "path": str(path.name)}


@router.get("/buyers")
def buyers() -> dict:
    """The buyers' CRM records (contact, ticket range, watchlist, notes) for the rep's screens. SYNTHETIC data.
    `crm_notes` is the record as written; `rep_notes[]` are the notes reps wrote back (the CRM overlay), each
    marked `{source: "rep", at, run_id}`; `crm_notes_merged` is what judging reads."""
    from app import crm_overlay  # noqa: PLC0415
    from app.rules.data import load_buyers  # noqa: PLC0415

    overlay = crm_overlay.load()
    out = {}
    for b in load_buyers():
        d = b.model_dump(mode="json")
        mine = [n for n in overlay if n["account_id"] == b.account_id]
        d["rep_notes"] = mine
        d["crm_notes_merged"] = "\n".join([b.crm_notes, *(n["text"] for n in mine)])
        out[b.account_id] = d
    return {"synthetic": True, "buyers": out}


@router.delete("/crm/overlay")
def clear_overlay() -> dict:
    """Clear the rep notes written back to the CRM (for demos and the eval). buyers.json is never touched."""
    from app import crm_overlay  # noqa: PLC0415

    n = crm_overlay.clear()
    db.append("crm", "crm_write", {"cleared": n}, actor="system")
    return {"ok": True, "cleared": n}


@router.get("/indications")
def indications() -> dict:
    """The open sell indications a buyer is matched against (the buyer direction). SYNTHETIC data."""
    from app.agent import buyer_direction  # noqa: PLC0415

    return buyer_direction.listing()


@router.get("/crm")
def crm_clients() -> dict:
    """The mock CRM's clients, for the start screen's examples. SYNTHETIC data."""
    from app.agent.crm import load_crm  # noqa: PLC0415

    return {"synthetic": True, "clients": [{"id": c["id"], "name": c["name"], "issuer": c["issuer"]}
                                           for c in load_crm()["clients"]]}


@router.get("/scenarios")
def scenarios() -> dict:
    # Only what the interface shows. The expected outcomes stay out: six of these are the held-out eval set.
    return {"scenarios": [
        {"id": s.id, "title": s.title, "split": s.split, "as_of": s.as_of.isoformat(), "raw_message": s.raw_message,
         "issuer": s.indication.issuer, "has_replay": replay.path_for(s.id).exists()}
        for s in load_scenarios().values()
    ]}


@router.get("/replays")
def list_replays() -> dict:
    """Every saved replay: scenario replays (mode null) and chat replays recorded from the rep's own words."""
    return {"synthetic": True, "replays": replay.listing()}


@router.get("/replays/{name}")
def get_replay(name: str) -> dict:
    try:
        data = replay.load(name)
    except ValueError:
        raise HTTPException(400, "Bad replay name") from None
    if data is None:
        raise HTTPException(404, f"No replay {name}")
    return data


@router.get("/eval/latest")
def eval_latest() -> dict:
    if not EVAL_PATH.exists():
        raise HTTPException(404, "No eval results yet (slice H writes backend/data/eval_results.json)")
    return json.loads(EVAL_PATH.read_text())
