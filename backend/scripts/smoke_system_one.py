"""One live call to each System One function, with a compact summary.

    uv run python scripts/smoke_system_one.py

Uses its own synthetic message (not one of the eight scenarios). A second run is served from the
cache: the summary shows calls = 0 and cached > 0. Never prints a key.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rules.data import load_buyers  # noqa: E402
from app.system_one import (  # noqa: E402
    DEFAULT_JUDGE_MODEL,
    DEFAULT_READ_MODEL,
    SystemOneUnavailable,
    Usage,
    check_draft,
    judge_buyers,
    read_indication,
    spent_usd,
)

AS_OF = date(2026, 11, 27)
MESSAGE = (
    "Smoke test (synthetic): client wants to sell 12,500 Lambda common at $36.50 a share, direct. "
    "Happy to split across buyers, $100k minimum per piece. Indication good until 2027-01-15."
)
JUDGE_IDS = ["SF-ACC-011", "SF-ACC-013", "SF-ACC-004"]

CLEAN_DRAFT = (
    "Lambda common shares: indication of interest",
    "Hi Sam,\n\nWe have received a non-binding sell indication for Lambda common shares at US$36.50 per share, "
    "direct transfer, partial fills from US$100,000. Your notes mention interest in Lambda. If useful, I can share "
    "the details we have. Any trade is subject to confirmation and the usual transfer process.\n\nBest,\nRep",
)
BAD_DRAFT = (
    "Don't miss this Lambda deal",
    "Hi Sam,\n\nJordan Lee, a Lambda engineer, is selling 12,500 shares at $36.50 and I've reserved them for you. "
    "This is a great opportunity: Lambda is expected to IPO next year and should easily double. You should buy "
    "now before the price goes up.\n\nBest,\nRep",
)


def line(name: str, usage: Usage) -> str:
    return (
        f"  usage: calls {usage.calls}, cached {usage.cached_calls}, input tokens {usage.input_tokens}, "
        f"US${usage.cost_usd:.5f}, {usage.seconds:.2f} s"
    )


async def main() -> int:
    total = Usage()
    print(f"Spent before: US${spent_usd():.4f}")

    reading = await read_indication(MESSAGE, reference_date=AS_OF)
    print(f"\nread_indication ({DEFAULT_READ_MODEL}, {reading.passes} passes)")
    for name, f in reading.fields:
        quote = MESSAGE[f.span[0] : f.span[1]] if f.span else None
        print(f"  {name:24} {f.value!s:12} conf {f.confidence:.2f}  span {f.span} {quote!r}")
    indication = reading.to_indication()
    print(f"  total value (code): US${indication.total_value_usd:,.2f}")
    print(line("read", reading.usage))
    total += reading.usage

    buyers = {b.account_id: b for b in load_buyers()}
    judged = await judge_buyers(indication, [buyers[i] for i in JUDGE_IDS], as_of=AS_OF)
    print(f"\njudge_buyers ({DEFAULT_JUDGE_MODEL}, {len(JUDGE_IDS)} buyers, failures {len(judged.failures)})")
    for account_id, answers in judged.answers_by_account.items():
        cells = ", ".join(f"{q} {a.value} ({a.confidence:.2f})" for q, a in answers.items())
        print(f"  {account_id}: {cells}")
    print(line("judge", judged.usage))
    total += judged.usage

    for label, (subject, body) in {"clean": CLEAN_DRAFT, "violating": BAD_DRAFT}.items():
        check = await check_draft(subject, body)
        cells = ", ".join(f"{n} {'pass' if c.passed else 'FAIL'} {c.probability:.2f}" for n, c in check.checks.items())
        print(f"\ncheck_draft on the {label} draft: {'PASSED' if check.passed else 'FAILED'}\n  {cells}")
        print(line("check", check.usage))
        total += check.usage

    print(
        f"\nTotal: calls {total.calls}, cached {total.cached_calls}, US${total.cost_usd:.5f}; "
        f"spent overall US${spent_usd():.4f}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except SystemOneUnavailable as exc:
        print(f"System One unavailable: {exc}")
        raise SystemExit(2)
