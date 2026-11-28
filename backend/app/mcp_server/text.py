"""Turns the API's run state into short plain text for the calling model. Reads only; changes nothing."""

from __future__ import annotations

from typing import Any

FOOTER = ("Sell Indication Matcher: an internal rep tool on SYNTHETIC data. It suggests buyers to a rep and is not "
          "investment advice. Nothing is ever sent to a buyer or seller, and the seller is never named in a draft.")

LOW = 0.7  # below this, a read field is shown as uncertain
FIELDS = ("issuer", "share_type", "transaction_type", "quantity", "pps", "partial_fill_allowed", "min_partial_usd",
          "expiry_date", "total_value_usd")


def usd(v: Any) -> str:
    return "none" if v is None else f"US${float(v):,.0f}"


def done(lines: list[str]) -> str:
    return "\n".join([*lines, "", FOOTER])


def _last(reasons: list[str] | None) -> str:
    return (reasons or [""])[-1]


def header(st: dict, stopped: bool = True) -> list[str]:
    who = (st.get("client") or {}).get("name") or (st.get("buyer") or {}).get("account_name") or "not found yet"
    out = [f"Run {st['run_id']} · direction {st.get('direction')} · {who} · mode {st.get('mode')} · "
           f"status {st['status']}"]
    if not stopped:
        out.append(f"Still working. Call get_report(\"{st['run_id']}\") in a minute to see where it stands.")
    if st.get("failure"):
        out.append(f"The run failed: {st['failure'].get('reason')}. Start a new run.")
    return out


def indication(st: dict) -> list[str]:
    ind = st.get("indication") or {}
    if not ind:
        return []
    parts, unsure = [], []
    for f in FIELDS:
        r = ind.get(f)
        if not isinstance(r, dict) or r.get("value") is None:
            continue
        v = r["value"]
        parts.append(f"{f}={usd(v) if f in ('pps', 'min_partial_usd', 'total_value_usd') else v}"
                     f"{' (from the rep)' if r.get('from_rep') else ''}")
        if (r.get("confidence") or 1) < LOW and not r.get("from_rep"):
            unsure.append(f"{f} (confidence {r['confidence']:.2f})")
    out = ["", "Sell indication as read: " + ", ".join(parts)]
    if unsure:
        out.append("Read with low confidence: " + ", ".join(unsure))
    return out


def buyers(st: dict) -> list[str]:
    bs = st.get("buyers") or []
    sug = [b for b in bs if b["status"] == "suggested" and "passed" not in (b.get("flags") or [])]
    look = [b for b in bs if b["status"] == "needs_look" and "passed" not in (b.get("flags") or [])]
    passed = [b for b in bs if "passed" in (b.get("flags") or [])]
    out = ["", f"Suggested buyers ({len(sug)}):"]
    for b in sug:
        piece = (f"piece {b['allocation_shares']:,} shares, {usd(b['allocation_usd'])}" if b.get("allocation_usd")
                 else "no piece in the split")
        out.append(f"- {b['account_name']} ({b['account_id']}): score {b['score']:.0f}, {piece}. "
                   f"{'; '.join(b.get('reasons') or [])}")
    out.append(f"Needs a human look ({len(look)}):")
    out += [f"- {b['account_name']} ({b['account_id']}): score {b['score']:.0f}. Doubt: {_last(b.get('reasons'))}"
            for b in look] or ["- none"]
    if passed:
        out.append("Passed on a call: " + ", ".join(b["account_name"] for b in passed))
    split = [b for b in sug if b.get("allocation_usd")]
    if split:
        out.append("Split: " + " · ".join(f"{b['account_name']} {usd(b['allocation_usd'])}" for b in split))
    return out


def indications(st: dict) -> list[str]:
    """The buyer direction: one line per open sell indication worth the rep's time."""
    rows = st.get("indications") or []
    sug = [i for i in rows if i["status"] == "suggested"]
    look = [i for i in rows if i["status"] == "needs_look"]
    out = ["", f"Open sell indications that fit ({len(sug)}):"]
    for i in sug:
        out.append(f"- {i['indication_id']} {i['issuer']} {i['share_type']} {i['transaction_type']} at {usd(i['pps'])}, "
                   f"{usd(i['total_value_usd'])} in all: score {i['score']:.0f}, the piece this buyer could take "
                   f"{usd(i.get('piece_usd'))}. {_last(i.get('reasons'))}")
    out.append(f"Needs a human look ({len(look)}):")
    out += [f"- {i['indication_id']} {i['issuer']}: score {i['score']:.0f}. Doubt: {_last(i.get('reasons'))}"
            for i in look] or ["- none"]
    out.append(f"Not a fit or excluded: {len(rows) - len(sug) - len(look)}")
    return out


def asks(st: dict) -> list[str]:
    out = []
    open_q = [q for q in st.get("questions") or [] if q.get("answer") is None]
    if open_q:
        out += ["", "Open questions for the rep (answer with answer_question):"]
        out += [f"- {q['id']}: {q['text']} Options: {' | '.join(q.get('options') or [])}" for q in open_q]
    if st.get("assumptions"):
        out += ["", "Assumptions taken in full auto (the rep should confirm or change them):"]
        out += [f"- {a['would_have_asked']} Default taken: {a['default']}" for a in st["assumptions"]]
    return out


def drafts(st: dict) -> list[str]:
    ds = st.get("drafts") or {}
    if not ds:
        return []
    out = ["", "Drafts (read one with get_draft; approving is done by the rep in the interface):"]
    for key, d in ds.items():
        state = "checks pass" if d.get("checks_pass") else "checks FAIL"
        out.append(f"- {key}: {state}{', out of date: ' + d['stale'] if d.get('stale') else ''}")
    return out


def last_agent(st: dict) -> list[str]:
    msg = next((m for m in reversed(st.get("messages") or []) if m["from"] == "agent"), None)
    text = msg["text"] if msg else st.get("summary")
    return ["", "The agent says: " + text] if text else []


def result(st: dict, stopped: bool) -> str:
    body = indications(st) if st.get("direction") == "buyer" else indication(st) + buyers(st)
    return done([*header(st, stopped), *body, *asks(st), *last_agent(st)])


def report(st: dict) -> str:
    out = [*header(st), *(indications(st) if st.get("direction") == "buyer" else indication(st) + buyers(st)),
           *asks(st), *drafts(st)]
    for w in st.get("what_ifs") or []:
        out += ["", *what_if(w)]
    if st.get("rep_facts"):
        out += ["", "Facts the rep stated:"] + [f"- {f['account_name']}: \"{f['text']}\" ({f['rep'] or 'rep'})"
                                                 for f in st["rep_facts"]]
    if st.get("outcomes"):
        out += ["", "Call outcomes:"] + [outcome(o) for o in st["outcomes"]]
    if st.get("summary"):
        out += ["", "Summary: " + st["summary"]]
    return done(out)


def what_if(w: dict) -> list[str]:
    c = w["change"]
    out = [f"What-if {w['id']}: {c['field']} {c['from']} -> {c['to']} (on a copy; the real terms are unchanged)"]
    out += [f"- {m['account_name']} moves {m['from']} -> {m['to']}: {m['reason']}" for m in w.get("moved") or []] \
        or ["- no buyer changes status"]
    for side in ("before", "after"):
        split = w[side].get("split") or []
        out.append(f"- split {side}: " + (" · ".join(f"{s['account_name']} {usd(s['usd'])}" for s in split) or "none"))
    return out


def outcome(o: dict) -> str:
    amount = f" {usd(o['amount_usd'])}" if o.get("amount_usd") else ""
    crm = "written to the local CRM overlay" if o.get("written_to_crm") else "not written to the CRM"
    return f"- {o['account_name']}: {o['outcome']}{amount}, \"{o['note']}\" ({crm})"


def changes(before: dict, after: dict, stopped: bool) -> str:
    """After a rep message: the agent's reply and what the message changed."""
    n = lambda k: len(before.get(k) or [])  # noqa: E731
    out = header(after, stopped)
    replies = [m["text"] for m in (after.get("messages") or [])[n("messages"):] if m["from"] == "agent"]
    out += ["", "The agent replies: " + "\n".join(replies)] if replies else ["", "No reply from the agent yet."]
    for w in (after.get("what_ifs") or [])[n("what_ifs"):]:
        out += ["", *what_if(w)]
    for f in (after.get("rep_facts") or [])[n("rep_facts"):]:
        out += ["", f"Fact recorded for {f['account_name']} as the rep's statement: \"{f['text']}\". Before "
                    f"{f['before']['status']} ({f['before']['score']:.0f}), after re-judging {f['after']['status']} "
                    f"({f['after']['score']:.0f})."]
    new_outcomes = (after.get("outcomes") or [])[n("outcomes"):]
    if new_outcomes:
        out += ["", "Call outcomes recorded:", *[outcome(o) for o in new_outcomes]]
    old = {b["account_id"]: b for b in before.get("buyers") or []}
    moved = [f"- {b['account_name']}: {old[b['account_id']]['status']} -> {b['status']}"
             for b in after.get("buyers") or [] if b["account_id"] in old and old[b["account_id"]]["status"] != b["status"]]
    if moved:
        out += ["", "Status changes on the real terms:", *moved]
    split_of = lambda s: [(b["account_name"], b.get("allocation_usd")) for b in s.get("buyers") or []  # noqa: E731
                          if b.get("allocation_usd")]
    if split_of(before) != split_of(after) and after.get("direction") != "buyer":
        out += ["", "New split: " + (" · ".join(f"{a} {usd(v)}" for a, v in split_of(after)) or "none")]
    out += asks(after)
    return done(out)


def draft(key: str, d: dict) -> str:
    checks = d.get("checks") or {}
    failed = [k for k, c in checks.items() if not c.get("pass")]
    out = [f"Draft for {key} (for status {d.get('for_status')}, attempt {d.get('attempts')}). NOT SENT: the rep "
           "reviews and approves it in the interface.",
           f"Checks: {len(checks) - len(failed)} of {len(checks)} pass" + (f"; failing: {', '.join(failed)}" if failed
                                                                          else f" ({', '.join(checks)})")]
    if d.get("stale"):
        out.append(f"Out of date: {d['stale']}")
    out += ["", "Brief for the rep:", *[f"- {b}" for b in d.get("brief") or []],
            "", f"Subject: {d.get('subject')}", "", d.get("body") or ""]
    return done(out)


def runs(items: list[dict]) -> str:
    if not items:
        return done(["No runs yet."])
    out = [f"{len(items)} runs, newest first:"]
    for r in items:
        who = (r.get("client") or {}).get("name") or (r.get("buyer") or {}).get("account_name") or "-"
        out.append(f"- {r['run_id']} · {r['direction']} · {who} · {r.get('issuer') or '-'} · {r['status']} · "
                   f"suggested {r.get('suggested')}, needs a look {r.get('needs_look')}, passed {r.get('passed', 0)}, "
                   f"open questions {r.get('open_questions')} · updated {(r.get('updated_at') or '')[:16]}")
    return done(out)
