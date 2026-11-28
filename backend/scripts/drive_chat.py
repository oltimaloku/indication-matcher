"""Drive one chat run through the HTTP API, as a rep would, and print what happened.

    uv run python scripts/drive_chat.py --opening "Elena Varga emailed ..." [--mode interactive] \
        [--answer "Q-TERMS=Yes, use them"] [--answer-first] --say "What if she drops to $290 a share?" \
        --say "..." [--replay chat-elena-varga-interactive-followups] [--clear-overlay]

Each --say is sent at the next stop (asking or done). Questions are answered with --answer (id=text) or, with
--answer-first, the first option. A live run: System One live, the agent live, one at a time.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import httpx

REP = "Jordan Reyes"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8107/api")
    p.add_argument("--opening", required=True)
    p.add_argument("--mode", default="interactive")
    p.add_argument("--answer", action="append", default=[])
    p.add_argument("--answer-first", action="store_true")
    p.add_argument("--say", action="append", default=[])
    p.add_argument("--say-while-asking", action="store_true", help="send the first --say at the first asking stop")
    p.add_argument("--replay")
    p.add_argument("--clear-overlay", action="store_true")
    p.add_argument("--out", help="write the final state here")
    a = p.parse_args()
    answers = dict(x.split("=", 1) for x in a.answer)
    c = httpx.Client(base_url=a.base, timeout=60)
    if a.clear_overlay:
        print("overlay cleared:", c.delete("/crm/overlay").json())
    run_id = c.post("/runs", json={"opening": a.opening, "mode": a.mode}).json()["run_id"]
    print("run", run_id, flush=True)
    says = list(a.say)
    seen_events = 0
    started = time.monotonic()
    while True:
        st = c.get(f"/runs/{run_id}").json()
        for ev in st["events"][seen_events:]:
            if ev["step"] in ("agent", "ask", "failed", "note") or "What-if" in ev["text"] or "Recorded" in ev["text"]:
                print(f"  [{ev['t']:6.1f} {ev['step']}] {ev['text'][:300]}", flush=True)
        seen_events = len(st["events"])
        if st["status"] == "failed":
            print("FAILED:", st["failure"], "| error:", st["error"])
            break
        if st["status"] == "asking":
            if says and a.say_while_asking:
                a.say_while_asking = False
                text = says.pop(0)
                print(f"REP (while asking) > {text}")
                print("  ->", c.post(f"/runs/{run_id}/messages", json={"text": text, "rep": REP}).json())
                time.sleep(2)
                continue
            for q in [q for q in st["questions"] if q["answer"] is None]:
                ans = answers.get(q["id"]) or (q["options"][0] if a.answer_first or q["kind"] == "terms" else None)
                if ans is None:
                    print("open question with no answer given:", q["id"], q["text"])
                    return 1
                print(f"REP answers {q['id']} ({q['text'][:120]}) > {ans}")
                c.post(f"/runs/{run_id}/answers", json={"question_id": q["id"], "answer": ans, "rep": REP})
        elif st["status"] == "done":
            if not says:
                break
            text = says.pop(0)
            print(f"REP > {text}")
            print("  ->", c.post(f"/runs/{run_id}/messages", json={"text": text, "rep": REP}).json())
        if time.monotonic() - started > 1500:
            print("gave up waiting")
            break
        time.sleep(1.5)
    st = c.get(f"/runs/{run_id}").json()
    print("STATUS", st["status"], "reopened", st["reopened"], "direction", st["direction"])
    for b in st["buyers"]:
        if b["status"] in ("suggested", "needs_look") or b.get("outcome") or b.get("rejudged_at"):
            print(f"  {b['account_id']} {b['account_name'][:28]:28} {b['status']:10} {b['score'] or 0:5.1f} "
                  f"alloc {b['allocation_usd']} outcome {b['outcome']} rejudged {bool(b['rejudged_at'])} | "
                  f"{(b['reasons'] or [''])[-1][:110]}")
    for i in st.get("indications") or []:
        print(f"  {i['indication_id']} {i['issuer']:10} {i['status']:10} {i['score'] or 0:5.1f} piece {i['piece_usd']} | "
              f"{(i['reasons'] or [''])[0][:110]}")
    if st["indication"]:
        print("  indication pps", st["indication"]["pps"]["value"])
    for w in st["what_ifs"]:
        print("  WHAT-IF", w["change"], "moved", [(m["account_name"], m["from"], m["to"]) for m in w["moved"]],
              "| split after", [(s["account_name"], s["usd"]) for s in w["after"]["split"]], "|", w["note"])
    for f in st["rep_facts"]:
        print("  REP FACT", f["account_name"], f["rep"], f["text"])
    for o in st["outcomes"]:
        print("  OUTCOME", o["account_name"], o["outcome"], o["amount_usd"], "crm", o["written_to_crm"])
    for m in st["messages"]:
        print(f"  MSG {m['from']}: {m['text'][:400]}")
    print("  drafts", {k: (d["checks_pass"], d["attempts"], d["stale"]) for k, d in st["drafts"].items()})
    print("  usage", st["usage"])
    if a.replay and st["status"] == "done":
        print("replay", c.post(f"/runs/{run_id}/replay", params={"name": a.replay}).json())
    if a.out:
        open(a.out, "w").write(json.dumps(st, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
