"use client";

// The conversation's patterns from the five-gaps work (docs/conversation-contract.md), drawn with
// sample data so /design shows them as the desk does. Synthetic data.

import { useState } from "react";
import type { ApiOutcome, ApiRepFact, ApiRunRow, ApiWhatIf } from "@/lib/api";
import { RepSays, SidePanel } from "@/components/chat/pieces";
import { Chips, CrmMark, OutcomeBadge, OutcomeNote, OutgoingNote, RepFactNote, WhatIfCard } from "@/components/chat/talk";
import { InProgressList } from "@/components/chat/InProgress";
import { MatchesCard } from "@/components/chat/buyerFirst";
import type { ApiRun } from "@/lib/api";

const AT = "2026-11-27T21:40:00Z";

const whatIf: ApiWhatIf = {
  id: "W-1",
  asked: "What if the price were $468?",
  change: { field: "pps", from: 520, to: 468 },
  before: {
    suggested: [],
    needs_look: [],
    split: [
      { account_id: "SF-ACC-001", account_name: "Halvard Peak Partners", usd: 600_000 },
      { account_id: "SF-ACC-002", account_name: "Quillfeather Capital", usd: 400_000 },
    ],
  },
  after: {
    suggested: [],
    needs_look: [],
    split: [
      { account_id: "SF-ACC-001", account_name: "Halvard Peak Partners", usd: 500_000 },
      { account_id: "SF-ACC-002", account_name: "Quillfeather Capital", usd: 300_000 },
      { account_id: "SF-ACC-011", account_name: "Whitcombe Family Office", usd: 200_000 },
    ],
  },
  moved: [{ account_id: "SF-ACC-011", account_name: "Whitcombe Family Office", from: "not_a_fit", to: "suggested", reason: "Their notes cap the price at $480; $468 is inside it." }],
  note: null,
  at: AT,
};

const fact: ApiRepFact = {
  id: "F-1",
  account_id: "SF-ACC-014",
  account_name: "Duskfield Ventures",
  text: "They told me Tuesday they're back in at up to $320.",
  rep: "Jordan Reyes",
  at: AT,
  before: { status: "not_a_fit", score: 41 },
  after: { status: "suggested", score: 72 },
};

const outcome: ApiOutcome = {
  id: "C-1",
  account_id: "SF-ACC-001",
  account_name: "Halvard Peak Partners",
  outcome: "passed",
  amount_usd: null,
  note: "too rich",
  rep: "Jordan Reyes",
  at: AT,
  written_to_crm: true,
};

const NOW = Date.parse("2026-11-27T22:00:00Z");
const rows: ApiRunRow[] = [
  { run_id: "R-1", direction: "seller", client: { id: "S-0217", name: "Elena Varga" }, buyer: null, issuer: "OpenAI", mode: "interactive", status: "done", created_at: AT, updated_at: "2026-11-27T21:52:00Z", suggested: 3, needs_look: 1, open_questions: 0, expiry_date: "2026-12-15" },
  { run_id: "R-2", direction: "seller", client: { id: "S-0412", name: "Marta Lindqvist" }, buyer: null, issuer: "Anthropic", mode: "interactive", status: "asking", created_at: AT, updated_at: "2026-11-27T19:10:00Z", suggested: 2, needs_look: 0, open_questions: 1, expiry_date: "2026-12-31" },
  { run_id: "R-3", direction: "buyer", client: null, buyer: { account_id: "SF-ACC-001", account_name: "Halvard Peak Partners" }, issuer: null, mode: "interactive", status: "done", created_at: AT, updated_at: "2026-11-26T16:00:00Z", suggested: 2, needs_look: 0, open_questions: 0, expiry_date: null },
];

const m = (id: string, issuer: string, status: "suggested" | "needs_look" | "not_a_fit", score: number, total: number, piece: number | null, reason: string) => ({
  indication_id: id, issuer, share_type: "common", transaction_type: "direct", pps: 310, quantity: 5000, total_value_usd: total,
  partial_fill_allowed: true, expiry_date: "2027-01-31", answers: {}, score, status, reasons: [reason], flags: [], piece_usd: piece,
});

/** A buyer-first run, only as far as the ranked list reads it. */
const buyerRun = {
  indications: [
    m("SI-SC-01", "OpenAI", "suggested", 85, 1_550_000, 1_299_830, "Score 85 of 100 (threshold 70)"),
    m("SI-SC-04", "Databricks", "suggested", 75, 418_000, 418_000, "Score 75 of 100 (threshold 70)"),
    m("SI-SC-03", "Anthropic", "needs_look", 86, 2_200_000, null, "Open doubt: will they take preferred?"),
    m("SI-SC-07", "Stripe", "not_a_fit", 31, 900_000, null, "No interest in Stripe in the notes"),
  ],
} as unknown as ApiRun;

export function ConversationDemos() {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <div className="flex max-w-3xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">Chips after a report · a click fills the box</p>
        <Chips items={["What if the price were $468.00?", "Why isn't Duskfield Ventures on the list?", "Halvard Peak Partners passed on the call: too rich."]} onPick={setPicked} />
        {picked ? <p className="text-fine-print text-muted-fg">In the box: “{picked}”</p> : null}
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">A message held while the agent works</p>
        <div className="flex flex-col items-end gap-1.5 self-end">
          <RepSays>Also, Quillfeather wants the full $400k.</RepSays>
          <OutgoingNote o={{ id: "o", text: "", state: "held" }} failed={false} />
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">The rep&apos;s statement on a buyer, then the status before and after</p>
        <RepFactNote fact={fact} now={null} />
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">A call outcome · badges</p>
        <OutcomeNote o={outcome} />
        <p className="flex flex-wrap items-center gap-2">
          <OutcomeBadge o={outcome} /> <OutcomeBadge o={{ outcome: "wants_amount", amount_usd: 400_000 }} /> <OutcomeBadge o={{ outcome: "interested", amount_usd: null }} /> <CrmMark written />
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">What-if · closed behind a pill, opens in the side panel</p>
        <button type="button" onClick={() => setOpen(true)} className="inline-flex h-8 cursor-pointer items-center gap-2 self-start rounded-sm border border-zinc bg-background px-2.5 text-fine-print font-medium hover:border-onyx">
          What if <span className="font-mono text-muted-fg">PPS $520.00 → $468.00</span>
        </button>
        <div className="rounded-xs border border-zinc">
          <WhatIfCard w={whatIf} />
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">Buyer first · the same ranked table, sell indications as rows</p>
        <div className="rounded-xs border border-zinc">
          <MatchesCard run={buyerRun} />
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">Replay · one line per recording, with what it contains</p>
        <p className="self-start text-body underline decoration-zinc underline-offset-4">
          Elena Varga emailed, she wants to sell more of her OpenAI shares. Can you find me buyers?
          <span className="text-muted-fg"> · Interactive, then a what-if, a rep fact, call outcomes</span>
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-mono text-label text-muted-fg uppercase">On the desk&apos;s empty state, live only</p>
        <InProgressList rows={rows} now={NOW} onOpen={() => undefined} />
      </div>
      {open ? <SidePanel spec={{ id: "whatif", icon: "doc", label: "What if", title: "What if", subtitle: "Not the real terms.", content: <WhatIfCard w={whatIf} /> }} onClose={() => setOpen(false)} /> : null}
    </div>
  );
}
