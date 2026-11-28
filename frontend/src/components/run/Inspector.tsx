"use client";

import { ClarityPlusBadge } from "@/components/ui";
import { formatUsdCompact } from "@/lib/format";
import type { Buyer, BuyerProfile } from "@/lib/types";
import { AnswerMarks, StatusBadge } from "./marks";
import type { DeskRun } from "./view";
import { ELIGIBILITY_LABEL, SEGMENT_LABEL, STATUS_LABEL } from "./words";

function Label({ children }: { children: string }) {
  return <h4 className="mb-2 font-mono text-label text-muted-fg uppercase">{children}</h4>;
}

/** A rep's statement or call outcome on this buyer, from this run (facts) or earlier runs (the CRM overlay). */
export interface RepLine {
  id: string;
  text: string;
  at: string;
  kind: "fact" | "outcome";
  /** True when it came from an earlier run, through the CRM overlay. */
  earlier?: boolean;
}

/** Notes the rep wrote back to the CRM, as GET /api/buyers marks them. */
type Overlay = { text: string; source?: string; kind?: string; at?: string; run_id?: string };

function day(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("en-US", { day: "numeric", month: "short" });
}

/** One line of the trail, with who said it. */
function TrailLine({ who, children, strong = false }: { who: string; children: React.ReactNode; strong?: boolean }) {
  return (
    <li className={strong ? "grid grid-cols-[7.5rem_1fr] gap-x-3 border-l-2 border-onyx bg-parchment px-3 py-1.5" : "grid grid-cols-[7.5rem_1fr] gap-x-3 border-l-2 border-silver px-3 py-1"}>
      <span className="pt-0.5 font-mono text-label text-muted-fg uppercase">{who}</span>
      <span className={strong ? "text-body" : "text-body text-muted-fg"}>{children}</span>
    </li>
  );
}

/** One buyer: who they are, why this status, and the CRM notes behind it. The draft lives in its own pill. */
export function Inspector({ run, buyer, repLines = [], runId = null }: { run: DeskRun; buyer: Buyer; repLines?: RepLine[]; runId?: string | null }) {
  const profile = run.file.profiles[buyer.account_id] as BuyerProfile & { rep_notes?: Overlay[] };
  const draft = run.drafts[buyer.account_id];
  const quotes = new Set(
    [...run.questions, ...run.answered].filter((q) => q.account_id === buyer.account_id).map((q) => q.quote),
  );
  draft?.brief.forEach((line) => {
    const m = line.match(/“(.*)”$/);
    if (m) quotes.add(m[1]);
  });
  const notes = profile.crm_notes.split("\n").filter(Boolean);
  const readings = run.events.filter((e) => e.account_id === buyer.account_id && e.text.startsWith("Read from")).map((e) => e.text);
  // Earlier runs' rep notes; this run's own are already in repLines.
  const earlier = (profile.rep_notes ?? []).filter((n) => !runId || n.run_id !== runId);
  const hasAnswers = Object.keys(buyer.answers ?? {}).length > 0;

  return (
    <aside aria-label={`Inspector: ${buyer.account_name}`} className="rounded-xs border border-zinc bg-background">
      <header className="flex flex-col gap-2 border-b border-zinc p-5">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-section">{buyer.account_name}</h3>
          {buyer.is_clarity_plus ? <ClarityPlusBadge /> : null}
        </div>
        <p className="text-body text-muted-fg">
          {profile.contact.name}, {profile.contact.title} · {SEGMENT_LABEL[buyer.segment]} · {ELIGIBILITY_LABEL[buyer.eligibility]}
          {profile.jurisdiction === "CA" ? " · Canada" : ""}
        </p>
        <p className="font-mono text-label tabular">
          Ticket {formatUsdCompact(profile.ticket_min_usd)}–{formatUsdCompact(profile.ticket_max_usd)} · 12-month volume{" "}
          {formatUsdCompact(profile.closed_volume_12m_usd)}
        </p>
      </header>

      <div className="flex flex-col gap-6 p-5">
        <section>
          <div className="mb-2 flex items-center gap-2">
            <StatusBadge status={buyer.status} />
            {buyer.rank ? <span className="font-mono text-label tabular">Rank {buyer.rank}</span> : null}
          </div>
          <p className="text-data font-normal">{plainWhy(buyer)}</p>
        </section>

        {repLines.length || earlier.length || readings.length || hasAnswers ? (
          <section>
            <Label>Trail</Label>
            <ul className="flex flex-col gap-1.5">
              {repLines.map((l) => (
                <TrailLine key={l.id} who={`${l.kind === "outcome" ? "Call · rep" : "Rep said"} ${day(l.at)}`} strong>
                  {l.text}
                </TrailLine>
              ))}
              {earlier.map((n, i) => (
                <TrailLine key={`e-${i}`} who={`Rep note ${n.at ? day(n.at) : ""}`} strong>
                  {n.text}
                </TrailLine>
              ))}
              {readings.map((r) => (
                <TrailLine key={r} who="Agent read">
                  {r}
                </TrailLine>
              ))}
              {hasAnswers ? (
                <TrailLine who="Model answers">
                  <AnswerMarks buyer={buyer} />
                  {buyer.outcome?.outcome === "passed" ? <span className="block text-fine-print">Rule status before the call: {STATUS_LABEL[buyer.status].toLowerCase()}.</span> : null}
                </TrailLine>
              ) : null}
            </ul>
          </section>
        ) : null}

        <section>
          <Label>CRM notes</Label>
          <ul className="flex flex-col gap-1.5">
            {notes.map((n) => {
              const quoted = [...quotes].some((q) => n.includes(q.replace(/…$/, "")) || q.includes(n));
              return (
                <li
                  key={n}
                  className={
                    quoted
                      ? "border-l-2 border-onyx bg-parchment px-3 py-1.5 text-body"
                      : "border-l-2 border-silver px-3 py-1 text-body text-muted-fg"
                  }
                >
                  {n}
                </li>
              );
            })}
          </ul>
        </section>

      </div>
    </aside>
  );
}

function plainWhy(b: Buyer): string {
  const reason = b.reasons[0] ?? "";
  switch (b.status) {
    case "suggested":
      return `Fits this sell indication on every question that decides it. Score ${b.score?.toFixed(0)} of 100${
        b.allocation_usd ? `, with a proposed piece of ${formatUsdCompact(b.allocation_usd)}` : ", but the pieces above already fill the sell indication"
      }.`;
    case "needs_look":
      return `${reason}. The tool will not decide this one alone; read the notes and decide.`;
    case "excluded":
      return `${STATUS_LABEL.excluded} by a hard rule: ${reason.charAt(0).toLowerCase()}${reason.slice(1)}.`;
    case "not_a_fit":
      return `${reason}.`;
  }
}
