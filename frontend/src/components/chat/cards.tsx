"use client";

// The cards the chat opens from its pills: the sell indication and the buyer list.

import { useState, type ReactNode } from "react";
import { CoverageBar, Term } from "@/components/ui";
import { formatPps, formatShares, formatUsdCompact } from "@/lib/format";
import type { Buyer, Indication } from "@/lib/types";
import { StatusBadge } from "@/components/run/marks";
import { SEGMENT_LABEL, SHARE_TYPE_LABEL } from "@/components/run/words";
import { cx } from "@/components/ui/cx";
import { CrmMark, OutcomeBadge } from "./talk";

export function CardFrame({ title, aside, children, className }: { title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-xs border border-zinc bg-background", className)}>
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc px-4 py-2.5">
        <h3 className="font-mono text-label uppercase">{title}</h3>
        {aside}
      </header>
      {children}
    </section>
  );
}

const FIELDS: { label: string; term?: string; show: (i: Indication) => string; doubt?: (i: Indication) => boolean }[] = [
  { label: "Issuer", show: (i) => i.issuer.value ?? "—" },
  { label: "Shares", show: (i) => formatShares(i.quantity.value ?? 0) },
  { label: "PPS", term: "pps", show: (i) => formatPps(i.pps.value ?? 0) },
  {
    label: "Share type",
    show: (i) => (i.share_type.value ? SHARE_TYPE_LABEL[i.share_type.value] : "—"),
    doubt: (i) => i.share_type.confidence < 0.7,
  },
  { label: "Structure", term: "fund", show: (i) => (i.transaction_type.value === "fund" ? "Fund investment" : "Direct investment") },
  {
    label: "Cashless exercise",
    term: "cashless",
    show: (i) => (i.needs_cashless_exercise.value == null ? "Not stated" : i.needs_cashless_exercise.value ? "Needed" : "Not needed"),
    doubt: (i) => i.needs_cashless_exercise.confidence < 0.7,
  },
  { label: "Partial fills", show: (i) => (i.partial_fill_allowed.value ? `Yes, ≥ ${formatUsdCompact(i.min_partial_usd.value ?? 25000)}` : "No") },
  { label: "Expiry", show: (i) => i.expiry_date.value ?? "—" },
  { label: "Eligibility", term: "qp", show: (i) => (i.requires_qualified_purchaser.value ? "QP only" : "Accredited") },
  { label: "Total", show: (i) => formatUsdCompact(i.total_value_usd) },
];

export function IndicationCard({ indication, bare = false }: { indication: Indication; bare?: boolean }) {
  const fields = (
      <dl className="grid grid-cols-2 gap-x-5 gap-y-3 px-5 py-4 sm:grid-cols-3">
        {FIELDS.map((f) => {
          const doubt = f.doubt?.(indication) ?? false;
          return (
            <div key={f.label}>
              <dt className="font-mono text-label text-muted-fg uppercase">{f.term ? <Term k={f.term}>{f.label}</Term> : f.label}</dt>
              <dd className={cx("font-mono text-body font-medium tabular", doubt && "text-warning-fg")}>
                {doubt ? "? " : ""}
                {f.show(indication)}
              </dd>
            </div>
          );
        })}
      </dl>
  );
  // In the side panel the panel's title says what it is, so the card drops its own header.
  return bare ? fields : <CardFrame title="Sell indication">{fields}</CardFrame>;
}

const STATUS_ORDER = { suggested: 0, needs_look: 1, not_a_fit: 2, excluded: 3 } as const;

/** The buyer list as a card. Only the newest version is live; older ones fold to a line. */
export function BuyersCard({
  buyers,
  indication,
  ticket,
  changedId,
  openId,
  onOpen,
  children,
}: {
  buyers: Buyer[];
  indication: Indication;
  ticket: (b: Buyer) => string;
  changedId: string | null;
  openId: string | null;
  onOpen: (id: string) => void;
  /** The open buyer, shown under the list. */
  children?: ReactNode;
}) {
  const [all, setAll] = useState(false);
  const count = (s: Buyer["status"]) => buyers.filter((b) => b.status === s).length;
  const suggested = buyers.filter((b) => b.status === "suggested" && b.outcome?.outcome !== "passed");
  const look = count("needs_look");
  const sorted = [...buyers].sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || (b.score ?? -1) - (a.score ?? -1));
  const rows = all ? sorted : sorted.filter((b) => b.status === "suggested" || b.status === "needs_look" || b.outcome || b.account_id === changedId);
  const heading = `${suggested.length} buyer${suggested.length === 1 ? "" : "s"} to call${look ? `, ${look} to check` : ""}`;

  return (
    <section className="bg-background">
      <div className="flex flex-col gap-3 px-4 pt-3.5 pb-2.5">
        <h4 className="text-[1.25rem] leading-tight font-semibold tracking-[-0.03em]">{heading}</h4>
        {indication.partial_fill_allowed.value && suggested.some((b) => b.allocation_usd) ? (
          <CoverageBar
            label="Proposed split"
            target={indication.total_value_usd}
            segments={suggested.filter((b) => b.allocation_usd).map((b) => ({ label: b.account_name, value: b.allocation_usd ?? 0 }))}
          />
        ) : null}
      </div>
      <RankTable
        size="Ticket"
        openId={openId}
        onOpen={onOpen}
        rows={rows.map((b) => ({
          id: b.account_id,
          rank: b.rank,
          name: b.account_name,
          sub: (
            <>
              {SEGMENT_LABEL[b.segment]}
              {b.is_clarity_plus ? <> · ✓ <Term k="plus">ClarityPlus</Term></> : ""}
            </>
          ),
          note: b.outcome ? (
            <>
              {b.outcome.note ? <span>“{b.outcome.note}”</span> : null}
              <CrmMark written={b.outcome.written_to_crm} />
            </>
          ) : null,
          status: (
            <span className={cx("inline-flex flex-wrap gap-1", changedId === b.account_id && "outline-2 outline-offset-2 outline-onyx")}>
              {b.outcome?.outcome === "passed" ? <OutcomeBadge o={b.outcome} /> : <StatusBadge status={b.status} short />}
              {b.outcome && b.outcome.outcome !== "passed" ? <OutcomeBadge o={b.outcome} /> : null}
            </span>
          ),
          size: ticket(b),
          score: b.score,
          piece: b.allocation_usd,
        }))}
      />
      <p className="px-4 py-2.5 text-fine-print text-muted-fg">
        <button type="button" className="cursor-pointer text-foreground underline" onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show all ${buyers.length}`}
        </button>{" "}
        · {count("not_a_fit")} not a fit · {count("excluded")} excluded
      </p>
      {children ? <div className="border-t border-zinc">{children}</div> : null}
    </section>
  );
}

/** One row of a ranked list: a buyer for a sell indication, or a sell indication for a buyer. */
export interface RankRow {
  id: string;
  rank: number | null;
  name: string;
  sub: ReactNode;
  /** A line under the name, e.g. a call outcome's note. */
  note?: ReactNode;
  status: ReactNode;
  /** The ticket (buyers) or the size (sell indications). */
  size: string;
  score: number | null;
  piece: number | null;
}

/** The ranked table both directions use. Rows open on click or Enter. */
export function RankTable({ rows, size, openId, onOpen, name = "Buyer" }: { rows: RankRow[]; size: string; openId: string | null; onOpen: (id: string) => void; name?: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[28rem] text-body">
        <thead className="bg-inverse text-inverse-fg">
          <tr className="font-mono text-label uppercase">
            <th className="py-2.5 pl-4 text-left font-medium">#</th>
            <th className="px-2 text-left font-medium">{name}</th>
            <th className="px-2 text-left font-medium">Status</th>
            <th className="px-2 text-right font-medium">{size}</th>
            <th className="px-2 text-right font-medium">Score</th>
            <th className="pr-4 pl-2 text-right font-medium">Piece</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.id}
              tabIndex={0}
              aria-selected={openId === r.id}
              onClick={() => onOpen(r.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onOpen(r.id);
                }
              }}
              className={cx("cursor-pointer border-b border-silver hover:bg-input-hover", openId === r.id && "bg-input-hover shadow-[inset_2px_0_0_var(--cl-onyx)]")}
            >
              <td className="py-2 pl-4 font-mono tabular">{r.rank ?? ""}</td>
              <td className="px-2 py-2">
                <span className="block font-medium">{r.name}</span>
                <span className="block text-fine-print text-muted-fg">{r.sub}</span>
                {r.note ? <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-fine-print text-muted-fg">{r.note}</span> : null}
              </td>
              <td className="px-2">{r.status}</td>
              <td className="px-2 text-right font-mono tabular whitespace-nowrap">{r.size}</td>
              <td className="px-2 text-right font-mono tabular">{r.score == null ? "—" : r.score.toFixed(0)}</td>
              <td className="pr-4 pl-2 text-right font-mono tabular">{r.piece ? formatUsdCompact(r.piece) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
