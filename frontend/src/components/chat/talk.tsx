"use client";

// What the rep can say at any time, and what comes back (docs/conversation-contract.md): the
// what-if card, the rep's statement on a buyer, a call outcome, a held message, and the three
// suggestion chips after a report. Synthetic data.

import type { ReactNode } from "react";
import { Badge } from "@/components/ui";
import { cx } from "@/components/ui/cx";
import { formatPps, formatShares, formatUsdCompact } from "@/lib/format";
import type { ApiOutcome, ApiRepFact, ApiRun, ApiWhatIf, StatusAt, WhatIfSide } from "@/lib/api";
import { StatusBadge } from "@/components/run/marks";
import type { Outgoing } from "./useRun";

const FIELD_WORD: Record<string, string> = {
  pps: "PPS",
  quantity: "Shares",
  total_value_usd: "Size",
  min_partial_usd: "Piece minimum",
  partial_fill_allowed: "Partial fills",
  share_type: "Share type",
  transaction_type: "Structure",
  expiry_date: "Expiry",
  requires_qualified_purchaser: "QP only",
};

function fieldValue(field: string, v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "number") {
    if (field === "pps") return formatPps(v);
    if (field === "quantity") return formatShares(v);
    return formatUsdCompact(v);
  }
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return String(v);
}

/** "PPS $520.00 → $480.00": the change a what-if tries, in one line. */
export function whatIfLine(w: ApiWhatIf): string {
  const f = w.change.field;
  return `${FIELD_WORD[f] ?? f.replace(/_/g, " ")} ${fieldValue(f, w.change.from)} → ${fieldValue(f, w.change.to)}`;
}

/** Status words for a buyer's call outcome. */
export function outcomeWord(o: Pick<ApiOutcome, "outcome" | "amount_usd">): string {
  if (o.outcome === "passed") return "Passed";
  if (o.outcome === "wants_amount") return o.amount_usd ? `Wants ${formatUsdCompact(o.amount_usd)}` : "Wants an amount";
  return "Interested";
}

/** A call outcome as a badge: passed reads plainly as out of this sell indication. */
export function OutcomeBadge({ o }: { o: Pick<ApiOutcome, "outcome" | "amount_usd"> }) {
  return o.outcome === "passed" ? (
    <Badge tone="neutral" icon="✕" className="px-2">
      Passed
    </Badge>
  ) : (
    <Badge tone="outline" icon="☎" className="px-2">
      {outcomeWord(o)}
    </Badge>
  );
}

/** The small "written to the CRM" mark. */
export function CrmMark({ written }: { written: boolean }) {
  return written ? <span className="font-mono text-label text-muted-fg uppercase">✓ Written to CRM</span> : null;
}

/** The split on each side of a what-if, as one table. */
function SplitTable({ before, after }: { before: WhatIfSide; after: WhatIfSide }) {
  const ids = [...new Set([...before.split, ...after.split].map((p) => p.account_id))];
  const name = (id: string) => [...before.split, ...after.split].find((p) => p.account_id === id)?.account_name ?? id;
  const usd = (side: WhatIfSide, id: string) => side.split.find((p) => p.account_id === id)?.usd ?? 0;
  const total = (side: WhatIfSide) => side.split.reduce((s, p) => s + p.usd, 0);
  return (
    <table className="w-full text-body">
      <thead className="bg-inverse text-inverse-fg">
        <tr className="font-mono text-label uppercase">
          <th className="py-2 pl-4 text-left font-medium">Split</th>
          <th className="px-2 text-right font-medium">Now</th>
          <th className="pr-4 pl-2 text-right font-medium">What if</th>
        </tr>
      </thead>
      <tbody>
        {ids.map((id) => {
          const a = usd(before, id);
          const b = usd(after, id);
          return (
            <tr key={id} className="border-b border-silver">
              <td className="py-2 pl-4">{name(id)}</td>
              <td className="px-2 text-right font-mono tabular">{a ? formatUsdCompact(a) : "—"}</td>
              <td className={cx("pr-4 pl-2 text-right font-mono tabular", a !== b && "font-semibold")}>{b ? formatUsdCompact(b) : "—"}</td>
            </tr>
          );
        })}
        <tr>
          <td className="py-2 pl-4 font-mono text-label uppercase">Covered</td>
          <td className="px-2 text-right font-mono tabular">{formatUsdCompact(total(before))}</td>
          <td className="pr-4 pl-2 text-right font-mono tabular">{formatUsdCompact(total(after))}</td>
        </tr>
      </tbody>
    </table>
  );
}

/** One what-if: the change, who moves and why, and the split before and after. The real terms stay. */
export function WhatIfCard({ w }: { w: ApiWhatIf }) {
  return (
    <section aria-label={`What if: ${whatIfLine(w)}`} className="flex flex-col bg-background">
      <div className="flex flex-col gap-2 px-5 pt-4 pb-4">
        <p className="font-mono text-label text-muted-fg uppercase">What-if · not the real terms</p>
        <p className="text-section">{whatIfLine(w)}</p>
        <p className="border-l-2 border-onyx bg-parchment px-3 py-1.5 text-fine-print">The sell indication did not change. Only this card uses the new value.</p>
        {w.asked ? <p className="text-fine-print text-muted-fg">You asked: “{w.asked}”</p> : null}
      </div>
      <div className="flex flex-col gap-2 border-t border-zinc px-5 py-4">
        <h4 className="font-mono text-label text-muted-fg uppercase">Who moves</h4>
        {w.moved.length ? (
          <ul className="flex flex-col">
            {w.moved.map((m) => (
              <li key={m.account_id} className="flex flex-col gap-1 border-b border-silver py-2 last:border-0">
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium">{m.account_name}</span>
                  <StatusBadge status={m.from} short /> <span aria-hidden="true">→</span>
                  <span className="sr-only">to</span>
                  <StatusBadge status={m.to} short />
                </span>
                <span className="text-fine-print text-muted-fg">{m.reason}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-body text-muted-fg">Nobody. Every buyer keeps their status.</p>
        )}
      </div>
      <div className="border-t border-zinc">
        <SplitTable before={w.before} after={w.after} />
      </div>
      {w.note ? <p className="px-5 py-3 text-fine-print text-muted-fg">{w.note.split(/\s*System One:/)[0]}</p> : null}
    </section>
  );
}

/** A status change: "Not a fit → Suggested · score 41 → 72", or the status as it stands. */
function Change({ before, after }: { before?: StatusAt | null; after?: StatusAt | null }) {
  if (!after) return null;
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {before && before.status !== after.status ? (
        <>
          <StatusBadge status={before.status} short /> <span aria-hidden="true">→</span>
          <span className="sr-only">now</span>
        </>
      ) : before ? (
        <span className="text-fine-print text-muted-fg">stays</span>
      ) : null}
      <StatusBadge status={after.status} short />
      {before?.score != null && after.score != null && before.score !== after.score ? (
        <span className="font-mono text-label tabular">
          score {before.score.toFixed(0)} → {after.score.toFixed(0)}
        </span>
      ) : after.score != null ? (
        <span className="font-mono text-label tabular">score {after.score.toFixed(0)}</span>
      ) : null}
    </span>
  );
}

function Note({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section aria-label={label} className="flex max-w-[42.5rem] flex-col gap-1.5 border-l-2 border-onyx py-0.5 pl-3">
      <p className="font-mono text-label text-muted-fg uppercase">{label}</p>
      {children}
    </section>
  );
}

/** The rep's statement on a buyer, then the buyer's status before and after it was judged again. */
export function RepFactNote({ fact, now }: { fact: ApiRepFact; now: StatusAt | null }) {
  const after = fact.after ?? now;
  return (
    <Note label={`Your statement · ${fact.account_name}`}>
      <p className="text-body">“{fact.text}”</p>
      <Change before={fact.before} after={after} />
      <p className="text-fine-print text-muted-fg">On record as the rep&apos;s word, not a CRM note. The buyer was judged again with it.</p>
    </Note>
  );
}

/** A call outcome: what the buyer said, and what it did to the split. */
export function OutcomeNote({ o }: { o: ApiOutcome }) {
  return (
    <Note label={`Call outcome · ${o.account_name}`}>
      <p className="flex flex-wrap items-center gap-2 text-body">
        <OutcomeBadge o={o} />
        {o.note ? <span>“{o.note}”</span> : null}
        <CrmMark written={o.written_to_crm} />
      </p>
      <p className="text-fine-print text-muted-fg">
        {o.outcome === "passed"
          ? `${o.account_name} is out of the split; the split was planned again.`
          : o.outcome === "wants_amount"
            ? "The split was planned again with that amount."
            : "Kept in the split."}
      </p>
    </Note>
  );
}

/** A message the rep typed that has not reached the agent yet. */
export function OutgoingNote({ o, failed }: { o: Outgoing; failed: boolean }) {
  return (
    <span className="text-fine-print text-muted-fg">
      {o.state === "failed" ? "Not sent. Copy it and try again." : failed ? "Not sent: the run stopped." : o.state === "held" ? "Waiting · sends when I stop" : o.state === "sending" ? "Sending…" : "Sent"}
    </span>
  );
}

/** Three things to try after a report: a what-if on price, a buyer left off the list, a call outcome. */
export function suggestions(run: ApiRun): string[] {
  const out: string[] = [];
  const pps = run.indication?.pps.value;
  if (pps) out.push(`What if the price were ${formatPps(Math.round(pps * 0.9))}?`);
  const off = [...run.buyers]
    .filter((b) => b.status === "not_a_fit" || b.status === "needs_look")
    .sort((a, b) => (b.score ?? -1) - (a.score ?? -1))[0];
  if (off) out.push(`Why isn't ${off.account_name} on the list?`);
  const top = run.buyers.find((b) => b.status === "suggested" && !b.outcome);
  if (top) out.push(`${top.account_name} passed on the call: too rich.`);
  return out;
}

/** Quiet chips: a click puts the words in the box, for the rep to edit or send. */
export function Chips({ items, onPick }: { items: string[]; onPick: (text: string) => void }) {
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5" aria-label="Things to try">
      {items.map((t) => (
        <button
          key={t}
          type="button"
          onClick={() => onPick(t)}
          className="inline-flex h-7 cursor-pointer items-center rounded-sm border border-zinc bg-background px-2.5 text-fine-print text-muted-fg hover:border-onyx hover:text-foreground"
        >
          {t}
        </button>
      ))}
    </div>
  );
}
