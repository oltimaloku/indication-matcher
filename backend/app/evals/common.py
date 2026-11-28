"""Small shared helpers for the eval."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from app.models import Scenario
from app.rules.config import DEFAULT_CONFIG

BACKEND = Path(__file__).resolve().parents[2]
DATA = BACKEND / "data"
RUNS_DIR = DATA / "eval_runs"
RESULTS_PATH = DATA / "eval_results.json"

STATUSES = ("suggested", "needs_look", "not_a_fit", "excluded")


def expected_status(scenario: Scenario, account_id: str) -> str:
    if account_id in scenario.expected_suggested:
        return "suggested"
    if account_id in scenario.expected_needs_look:
        return "needs_look"
    if account_id in scenario.expected_excluded:
        return "excluded"
    return "not_a_fit"


def config_hash() -> str:
    """A short hash of the rules config in force, stamped into every raw run."""
    dump = json.dumps(DEFAULT_CONFIG.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(dump.encode()).hexdigest()[:12]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=BACKEND, capture_output=True, text=True).stdout.strip()


def git_head() -> str:
    return git("rev-parse", "HEAD")


def tree_dirty(paths: list[str] | None = None) -> bool:
    """True when tracked files that affect a run have uncommitted changes (the eval's own outputs excluded)."""
    out = git("status", "--porcelain", "--", *(paths or ["app", "data/scenarios.json", "data/buyers.json", "scripts"]))
    return bool(out)
