"""System Two scripted: the same operations as the agent, in a fixed order, with template drafts.

Used for `--canned` runs, for keyless demos and as the fallback when the agent cannot run. It asks only the
rules' own questions, maps a free-text answer only when it names an option, and writes drafts from a template
that states the terms, quotes the notes verbatim and carries the non-binding and risk lines.
"""

from __future__ import annotations

from app.agent import operations as ops
from app.rules.questions import best_quote
from app.runs.providers import Provider
from app.runs.state import Run

SHARE_WORDS = {"common": "common stock", "preferred": "preferred stock", "vested_options": "vested options",
               "rsu": "RSUs"}
RISK_LINE = ("Private securities are speculative and illiquid, information about them is limited, and an investor "
             "can lose the whole amount. Transfers may need issuer approval and may be subject to a right of first "
             "refusal.")


def usd(x: float) -> str:
    return f"US${x:,.0f}"


def template_draft(run: Run, account_id: str) -> dict:
    ind = run.indication
    e = run.evaluation(account_id)
    b = run.buyer(account_id)
    quote = best_quote(b.crm_notes, "issuer_interest", ind.issuer)
    if e.status == "needs_look":
        first = {"line": f"Needs a human look before any introduction: {e.reasons[0]}."}
    else:
        first = {"line": f"Suggested #{e.rank}: score {e.score:.0f} of 100, lowest confidence {e.min_confidence:.2f}."}
    alloc = (f"Proposed piece in the split: {usd(e.allocation_usd)} ({e.allocation_shares:,} shares)."
             if e.allocation_usd else
             f"Not in the split. Ticket range {usd(b.ticket_min_usd)} to {usd(b.ticket_max_usd)}.")
    brief = [first, {"line": "From the CRM notes:", "quote": quote}, {"line": alloc}]
    structure = (f"an interest equal to {ind.quantity:,} {ind.issuer} shares through a Clarity fund"
                 if ind.transaction_type == "fund" else
                 f"{ind.quantity:,} shares of {ind.issuer} {SHARE_WORDS[ind.share_type]}, as a direct investment")
    partial = (f" Partial fills are possible, with a minimum of {usd(max(ind.min_partial_usd or 0, 25000))} per buyer."
               if ind.partial_fill_allowed else " The seller prefers one buyer for the whole amount.")
    cashless = " The seller needs the buyer to fund a cashless exercise." if ind.needs_cashless_exercise else ""
    qp = " The indication is limited to qualified purchasers." if ind.requires_qualified_purchaser else ""
    expiry = f" The indication is open until {ind.expiry_date:%-d %B %Y}." if ind.expiry_date else ""
    first_name = b.contact.name.split()[0]
    body = (
        f"Hi {first_name},\n\n"
        f"A seller on Clarity has placed a sell indication for {structure}, at US${ind.pps:,.2f} per share "
        f"({usd(ind.total_value_usd)} in total).{partial}{cashless}{qp}{expiry}\n\n"
        f"You told us you follow {ind.issuer}, so I am sharing the terms. If you would like more detail, reply "
        "and I will send it.\n\n"
        "This is a non-binding indication of interest; agreeing terms does not guarantee a completed transaction. "
        f"{RISK_LINE} Nothing in this message is a recommendation or investment, tax or legal advice.\n\n"
        "[Rep name]\nClarity"
    )
    subject = (f"{ind.issuer} {'fund investment' if ind.transaction_type == 'fund' else 'direct investment'}: "
               f"{ind.quantity:,} shares at US${ind.pps:,.2f} (indication of interest)")
    return {"brief": brief, "subject": subject, "body": body}


async def start(run: Run, provider: Provider) -> None:
    result = await ops.read_sell_indication(run, provider)
    if not result.get("ok"):
        raise RuntimeError(result["why"])
    if run.indication is None:
        raise RuntimeError("Scripted mode cannot ask about an incomplete sell indication (missing "
                           + ", ".join(run.missing_fields) + "); use the agent")
    await ops.evaluate_buyers(run, provider)
    if run.proposed:
        await ops.ask_rep(run, [{"use": q.id} for q in run.proposed])
        return
    run.event("ask", "No question for the rep: no missing fact would change who is suggested")
    await _draft_all(run, provider)


async def answers(run: Run, provider: Provider) -> None:
    for q in run.questions:
        meta = run.question_meta.get(q.id, {})
        if q.answer is None or meta.get("mapped_to"):
            continue
        match = next((o for o in q.effects if o.lower() == q.answer.strip().lower()), None)
        if match:
            ops.apply_option(run, q, match, actor="system")
        else:
            await ops.record_rep_answer(run, q.id, no_change="scripted mode does not read free text")
    await ops.evaluate_buyers(run, provider)
    await _draft_all(run, provider)


async def _draft_all(run: Run, provider: Provider) -> None:
    ops.settle_doubts(run)  # the questions are over: open doubts go to needs a human look before any draft
    for e in run.needs_drafts():
        d = template_draft(run, e.account_id)
        await ops.draft_introduction(run, e.account_id, d["brief"], d["subject"], d["body"])
        await ops.check_draft(run, provider, e.account_id)
    s = [e.account_name for e in run.evaluations if e.status == "suggested"]
    look = [e.account_name for e in run.evaluations if e.status == "needs_look"]
    failing = [aid for aid, d in run.drafts.items() if not all(c.get("pass") for c in d.checks.values())]
    summary = (f"Scripted run (no agent). {len(s)} suggested: {', '.join(s) or 'none'}. "
               f"{len(look)} need a human look: {', '.join(look) or 'none'}. "
               + (f"Drafts with a failing check: {', '.join(failing)}." if failing else "Every draft passed its checks."))
    await ops.finish_run(run, summary)
