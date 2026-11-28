"use client";

// Start from a buyer (docs/conversation-contract.md, "Buyer direction"): the same judgements and
// rules, run across the open sell indications. The thread and report read the other way round:
// the buyer at the top, then the sell indications ranked. Reuses the ranked table and badges.

import { useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui";
import { formatPps, formatUsdCompact } from "@/lib/format";
import type { ApiBuyerRecord, ApiIndicationMatch, ApiRun } from "@/lib/api";
import type { BuyerProfile } from "@/lib/types";
import { InShortBlock } from "./Report";
import { StatusBadge } from "@/components/run/marks";
import { SEGMENT_LABEL, SHARE_TYPE_LABEL } from "@/components/run/words";
import { RankTable } from "./cards";

const ORDER = { suggested: 0, needs_look: 1, not_a_fit: 2, excluded: 3 } as const;

export function rankedMatches(run: ApiRun): ApiIndicationMatch[] {
  return [...(run.indications ?? [])].sort((a, b) => ORDER[a.status] - ORDER[b.status] || (b.score ?? -1) - (a.score ?? -1));
}

function describe(m: ApiIndicationMatch): string {
  const type = m.share_type && m.share_type in SHARE_TYPE_LABEL ? SHARE_TYPE_LABEL[m.share_type as keyof typeof SHARE_TYPE_LABEL] : m.share_type;
  return [type, m.transaction_type === "fund" ? "fund" : m.transaction_type ? "direct" : null, m.pps ? formatPps(m.pps) : null, m.expiry_date ? `until ${m.expiry_date}` : null]
    .filter(Boolean)
    .join(" · ");
}

/** The buyer the rep started from: who they are, their ticket, and their CRM notes. */
export function BuyerCard({ buyer, profile }: { buyer: ApiBuyerRecord; profile?: BuyerProfile }) {
  const p = profile ?? buyer;
  const notes = (p.crm_notes ?? "").split("\n").filter(Boolean);
  return (
    <section className="flex flex-col bg-background">
      <header className="flex flex-col gap-1.5 p-5">
        <p className="font-mono text-label text-muted-fg uppercase">Buyer · {buyer.account_id} · synthetic</p>
        <h3 className="text-section">{buyer.account_name}</h3>
        <p className="text-body text-muted-fg">
          {p.contact ? `${p.contact.name}, ${p.contact.title}` : ""}
          {buyer.segment && buyer.segment in SEGMENT_LABEL ? ` · ${SEGMENT_LABEL[buyer.segment as keyof typeof SEGMENT_LABEL]}` : ""}
        </p>
        {p.ticket_min_usd != null ? (
          <p className="font-mono text-label tabular">
            Ticket {formatUsdCompact(p.ticket_min_usd)}–{formatUsdCompact(p.ticket_max_usd)}
          </p>
        ) : null}
      </header>
      {notes.length ? (
        <div className="flex flex-col gap-1.5 border-t border-zinc px-5 py-4">
          <h4 className="font-mono text-label text-muted-fg uppercase">CRM notes</h4>
          <ul className="flex flex-col gap-1.5">
            {notes.map((n) => (
              <li key={n} className="border-l-2 border-silver px-3 py-1 text-body text-muted-fg">
                {n}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

/** The open sell indications for this buyer, ranked, with status, score, reasons and the piece each could be. */
export function MatchesCard({ run }: { run: ApiRun }) {
  const [openId, setOpenId] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const ranked = rankedMatches(run);
  const show = all ? ranked : ranked.filter((m) => m.status === "suggested" || m.status === "needs_look");
  const n = (s: string) => ranked.filter((m) => m.status === s).length;
  const open = ranked.find((m) => m.indication_id === openId);
  let rank = 0;
  return (
    <section className="bg-background">
      <div className="px-4 pt-3.5 pb-2.5">
        <h4 className="text-[1.25rem] leading-tight font-semibold tracking-[-0.03em]">
          {n("suggested")} sell indication{n("suggested") === 1 ? "" : "s"} to show{n("needs_look") ? `, ${n("needs_look")} to check` : ""}
        </h4>
      </div>
      <RankTable
        name="Sell indication"
        size="Size"
        openId={openId}
        onOpen={(id) => setOpenId((c) => (c === id ? null : id))}
        rows={show.map((m) => ({
          id: m.indication_id,
          rank: m.status === "suggested" ? ++rank : null,
          name: `${m.issuer} · ${m.indication_id}`,
          sub: describe(m),
          note: m.reasons[0] ?? null,
          status: <StatusBadge status={m.status} short />,
          size: m.total_value_usd ? formatUsdCompact(m.total_value_usd) : "—",
          score: m.score,
          piece: m.piece_usd,
        }))}
      />
      <p className="px-4 py-2.5 text-fine-print text-muted-fg">
        <button type="button" className="cursor-pointer text-foreground underline" onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show all ${ranked.length}`}
        </button>{" "}
        · {n("not_a_fit")} not a fit · {n("excluded")} excluded
      </p>
      {open ? (
        <div className="flex flex-col gap-2 border-t border-zinc px-5 py-4">
          <p className="flex items-center gap-2">
            <StatusBadge status={open.status} />
            <span className="font-medium">
              {open.issuer} · {open.indication_id}
            </span>
          </p>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-body">
            {open.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          {open.piece_usd ? <p className="font-mono text-label tabular">Piece {formatUsdCompact(open.piece_usd)}</p> : null}
        </div>
      ) : null}
    </section>
  );
}

/** The buyer-first report: the buyer, then what to show them. Read-only, like the seller report. */
export function BuyerReport({ run, live, onBack, finalized = true }: { run: ApiRun; live: boolean; onBack: () => void; finalized?: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);
  const ranked = rankedMatches(run);
  const show = ranked.filter((m) => m.status === "suggested" || m.status === "needs_look");
  const others = ranked.length - show.length;
  const name = run.buyer?.account_name ?? "The buyer";
  return (
    <article className="flex flex-col gap-8 pb-10">
      <header className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="font-mono text-label text-muted-fg uppercase">Report · buyer first · {live ? "live agent · synthetic data" : "replay of a recorded run · synthetic data"}</p>
          <span className="flex items-center gap-3">
            {finalized ? <Badge tone="inverse">Finalized</Badge> : <Badge tone="outline">Not finalized</Badge>}
            <button type="button" onClick={onBack} className="cursor-pointer text-body underline underline-offset-2">
              Open the conversation
            </button>
          </span>
        </div>
        <h1 ref={heading} tabIndex={-1} className="text-h2 outline-none">
          {name}: {show.filter((m) => m.status === "suggested").length} sell indications to show
        </h1>
        {run.buyer ? <BuyerLine buyer={run.buyer} /> : null}
      </header>
      <InShortBlock
        summary={run.summary ?? null}
        rows={[
          ["Show", show.filter((m) => m.status === "suggested").map((m) => `${m.issuer} (${m.indication_id})`).join(", ") || "Nothing. No open sell indication passed the rules."],
          ["Check first", show.filter((m) => m.status === "needs_look").map((m) => `${m.issuer}: ${m.reasons[0] ?? "an open doubt"}`).join(". ") || "Nothing."],
          ["Next", "Read each draft. Approving is not on buyer-first drafts yet, so send the correct ones yourself. Nothing is sent by the tool."],
        ]}
      />
      <section className="flex flex-col gap-3 border-t border-rule pt-6">
        <h2 className="text-section">What to show them</h2>
        <div className="overflow-x-auto border border-rule">
          <table className="w-full min-w-[40rem] text-body">
            <thead className="bg-inverse text-inverse-fg">
              <tr className="font-mono text-label uppercase">
                <th className="py-2.5 pl-4 text-left font-medium">Sell indication</th>
                <th className="px-2 text-left font-medium">Status</th>
                <th className="px-2 text-right font-medium">Score</th>
                <th className="px-2 text-right font-medium">Piece</th>
                <th className="pr-4 pl-2 text-left font-medium">Introduction</th>
              </tr>
            </thead>
            <tbody>
              {show.map((m) => {
                return (
                  <tr key={m.indication_id} className="border-b border-silver last:border-0">
                    <td className="py-2.5 pl-4">
                      <span className="block font-medium">
                        {m.issuer} · {m.indication_id}
                      </span>
                      <span className="block text-fine-print text-muted-fg">{m.reasons[0] ?? describe(m)}</span>
                    </td>
                    <td className="px-2">
                      <StatusBadge status={m.status} short />
                    </td>
                    <td className="px-2 text-right font-mono tabular">{m.score == null ? "—" : m.score.toFixed(0)}</td>
                    <td className="px-2 text-right font-mono tabular">{m.piece_usd ? formatUsdCompact(m.piece_usd) : "—"}</td>
                    <td className="pr-4 pl-2">{run.drafts[m.indication_id] ? (run.drafts[m.indication_id].checks_pass ? "Drafted · checks pass" : "Drafted · a check fails") : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      <p className="border-t border-rule pt-6 text-body text-muted-fg">
        Everyone else: {others} sell indication{others === 1 ? "" : "s"} not a fit or excluded by hard rules. Every reason and action is in the audit log. Nothing was sent.
      </p>
    </article>
  );
}

function BuyerLine({ buyer }: { buyer: ApiBuyerRecord }) {
  return (
    <p className="text-data font-normal text-muted-fg">
      {buyer.contact ? `${buyer.contact.name}, ${buyer.contact.title}. ` : ""}
      {buyer.ticket_min_usd != null ? `Ticket ${formatUsdCompact(buyer.ticket_min_usd)}–${formatUsdCompact(buyer.ticket_max_usd)}.` : ""}
    </p>
  );
}
