"""System One: Cloudflare Workers AI models read the sell indication and judge each buyer.

The interface F imports (all async):

- `read_indication(message, *, reference_date=None, model=DEFAULT_READ_MODEL) -> IndicationReading`
- `judge_buyers(indication, buyers, *, model=DEFAULT_JUDGE_MODEL, as_of=None) -> JudgeResult`
- `check_draft(subject, body) -> DraftCheck`
- `Usage`, `SystemOneUnavailable` (no keys and no cached answer, or the budget is spent)

Every call goes through a disk cache in `backend/data/system_one_cache/`, so a rerun or the keyless
replay makes no network call. See `docs/handovers/d-system-one.md`.
"""

from app.system_one.clairic import DEFAULT_READ_MODEL, FIELDS, IndicationReading, read_indication
from app.system_one.clef import (
    DEFAULT_JUDGE_MODEL,
    DRAFT_CHECKS,
    CheckResult,
    DraftCheck,
    JudgeResult,
    check_draft,
    fit_questions,
    judge_buyers,
)
from app.system_one.client import (
    SystemOneError,
    SystemOneUnavailable,
    Usage,
    available,
    budget_usd,
    spent_usd,
)

__all__ = [
    "DEFAULT_JUDGE_MODEL",
    "DEFAULT_READ_MODEL",
    "DRAFT_CHECKS",
    "FIELDS",
    "CheckResult",
    "DraftCheck",
    "IndicationReading",
    "JudgeResult",
    "SystemOneError",
    "SystemOneUnavailable",
    "Usage",
    "available",
    "budget_usd",
    "check_draft",
    "fit_questions",
    "judge_buyers",
    "read_indication",
    "spent_usd",
]
