"use client";

// The finalized run as a read-only report: who to call, what the rep settled, what stayed
// unknown, and everyone else as counts. Synthetic data.

import { useEffect, useRef, useState } from "react";
import { Badge, CoverageBar, Term, withTerms } from "@/components/ui";
import { formatPps, formatShares, formatUsdCompact } from "@/lib/format";
import type { BuyerAction } from "@/lib/types";
import { knowledgeOf } from "@/components/run/knowledge";
import { StatusBadge } from "@/components/run/marks";
import type { DeskRun } from "@/components/run/view";
import { SEGMENT_LABEL, SHARE_TYPE_LABEL } from "@/components/run/words";
import type { CrmClient } from "./crm";
import type { Assumption } from "./pieces";
import { CrmMark, OutcomeBadge } from "./talk";
import { whenShort } from "./pieces";

const ACTION: Record<BuyerAction, { tone: "success" | "warning" | "neutral"; icon: string; text: string }> = {
  approve: { tone: "success", icon: "✓", text: "Approved" },
  flag: { tone: "warning", icon: "!", text: "Flagged for compliance" },
  dismiss: { tone: "neutral", icon: "–", text: "Dismissed" },
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3 border-t border-rule pt-6">
      <h2 className="text-section">{title}</h2>
      {children}
    </section>
  );
}

export function Report({
  run,
  onBack,
  seller,
  assumptions = [],
  live = false,
  summary = null,
  finalized = true,
}: {
  run: DeskRun;
  onBack: () => void;
  seller?: CrmClient;
  assumptions?: Assumption[];
  /** A run on the live agent, not a recording. */
  live?: boolean;
  /** The agent's closing statement. */
  summary?: string | null;
  /** False when the report is opened without finalizing (e.g. a run reopened from In progress). */
  finalized?: boolean;
}) {
  const ind = run.file.run.indication;
  const passed = run.buyers.filter((b) => b.outcome?.outcome === "passed");
  const suggested = run.buyers.filter((b) => b.status === "suggested" && b.outcome?.outcome !== "passed");
  const look = run.buyers.filter((b) => b.status === "needs_look");
  const notFit = run.buyers.filter((b) => b.status === "not_a_fit").length;
  const excluded = run.buyers.filter((b) => b.status === "excluded");
  const flagged = run.buyers.filter((b) => b.flags.includes("needs_suitability_check")).map((b) => b.account_name);
  const k = knowledgeOf(run);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);
  const shareType = ind.share_type.value ? SHARE_TYPE_LABEL[ind.share_type.value].toLowerCase() : "shares";

  return (
    <article className="flex flex-col gap-8 pb-16">
      <header className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="font-mono text-label text-muted-fg uppercase">Report · sell indication · {live ? "live agent · synthetic data" : "replay of a recorded run · synthetic data"}</p>
          <span className="flex items-center gap-3">
            {finalized ? <Badge tone="inverse">Finalized</Badge> : <Badge tone="outline">Not finalized</Badge>}
            <button type="button" onClick={onBack} className="cursor-pointer text-body underline underline-offset-2">
              Open the conversation
            </button>
          </span>
        </div>
        <h1 ref={heading} tabIndex={-1} className="text-h2 outline-none">
          {ind.issuer.value}: {suggested.length} buyer{suggested.length === 1 ? "" : "s"} to call
          {look.length ? `, ${look.length} to check` : ""}
          {passed.length ? `, ${passed.length} passed` : ""}
        </h1>
        <p className="text-data font-normal text-muted-fg">
          {formatShares(ind.quantity.value ?? 0)} {shareType} at {formatPps(ind.pps.value ?? 0)}
          {ind.transaction_type.value === "fund" ? " through a Clarity fund" : ", direct"}, {formatUsdCompact(ind.total_value_usd)}.
          {ind.partial_fill_allowed.value ? ` Partial fills, at least ${formatUsdCompact(ind.min_partial_usd.value ?? 25000)} a buyer.` : " Whole sell indication only."}
          {ind.requires_qualified_purchaser.value ? " Qualified purchasers only." : ""} Open until {ind.expiry_date.value}.
        </p>
        {seller ? (
          <p className="text-body text-muted-fg">
            Seller: {seller.name} ({seller.id}, synthetic) · terms from the {seller.lastEmailDate} email · rep: {seller.owner.replace(" (you)", "")}
          </p>
        ) : null}
      </header>

      <InShort run={run} suggested={suggested} look={look} flagged={[...suggested, ...look].filter((b) => b.flags.includes("needs_suitability_check")).map((b) => b.account_name)} unknown={k.unknown.length + assumptions.filter((a) => a.state === "open").length} summary={summary} />

      <Section title="Who to call">
        {ind.partial_fill_allowed.value && suggested.some((b) => b.allocation_usd) ? (
          <CoverageBar
            label="Proposed split"
            target={ind.total_value_usd}
            segments={suggested.filter((b) => b.allocation_usd).map((b) => ({ label: b.account_name, value: b.allocation_usd ?? 0 }))}
          />
        ) : null}
        <div className="overflow-x-auto border border-rule">
          <table className="w-full min-w-[40rem] text-body">
            <thead className="bg-inverse text-inverse-fg">
              <tr className="font-mono text-label uppercase">
                <th className="py-2.5 pl-4 text-left font-medium">#</th>
                <th className="px-2 text-left font-medium">Buyer</th>
                <th className="px-2 text-left font-medium">Contact</th>
                <th className="px-2 text-right font-medium">Piece</th>
                <th className="pr-4 pl-2 text-left font-medium">Introduction · call</th>
              </tr>
            </thead>
            <tbody>
              {[...suggested, ...look, ...passed.filter((b) => b.status !== "needs_look")].map((b) => {
                const p = run.file.profiles[b.account_id];
                const a = run.actions[b.account_id];
                return (
                  <tr key={b.account_id} className="border-b border-silver last:border-0">
                    <td className="py-2.5 pl-4 font-mono tabular">{b.rank ?? ""}</td>
                    <td className="px-2 py-2.5">
                      <span className="block font-medium">{b.account_name}</span>
                      <span className="block text-fine-print text-muted-fg">
                        {SEGMENT_LABEL[b.segment]}
                        {b.is_clarity_plus ? <> · ✓ <Term k="plus">ClarityPlus</Term></> : ""}
                      </span>
                      {b.outcome ? (
                        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-fine-print text-muted-fg">
                          {b.outcome.note ? <span>“{b.outcome.note}”</span> : null}
                          <CrmMark written={b.outcome.written_to_crm} />
                        </span>
                      ) : null}
                    </td>
                    <td className="px-2">
                      {p.contact.name}, {p.contact.title}
                    </td>
                    <td className="px-2 text-right font-mono tabular">{b.allocation_usd ? formatUsdCompact(b.allocation_usd) : "—"}</td>
                    <td className="pr-4 pl-2">
                      {b.outcome ? (
                        <span className="inline-flex flex-wrap gap-1">
                          <OutcomeBadge o={b.outcome} />
                          {b.outcome.outcome !== "passed" && a ? (
                            <Badge tone={ACTION[a].tone} icon={ACTION[a].icon}>
                              {ACTION[a].text}
                            </Badge>
                          ) : null}
                        </span>
                      ) : b.status === "needs_look" ? (
                        <StatusBadge status="needs_look" short />
                      ) : a ? (
                        <span className="flex flex-col items-start gap-0.5">
                          <Badge tone={ACTION[a].tone} icon={ACTION[a].icon}>
                            {ACTION[a].text}
                          </Badge>
                          {run.actedBy[b.account_id] ? (
                            <span className="text-fine-print text-muted-fg">
                              by {run.actedBy[b.account_id].rep}
                              {whenShort(run.actedBy[b.account_id].at) ? `, ${whenShort(run.actedBy[b.account_id].at)}` : ""}
                            </span>
                          ) : null}
                        </span>
                      ) : (
                        <Badge tone="warning" icon="◐">
                          Not reviewed yet
                        </Badge>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="text-fine-print text-muted-fg">
          Not reviewed yet: nobody approved the draft. To approve one, open the conversation, open the draft and click Approve draft. Approving records that you read and accepted the draft. Nothing is sent.
        </p>
      </Section>


      {assumptions.length ? (
        <Section title="Assumptions">
          <ul className="flex flex-col gap-3">
            {assumptions.map((a) => (
              <li key={a.id} className="flex flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-1.5 font-semibold">
                  {a.title}
                  {a.state === "open" ? (
                    <Badge tone="warning" icon="?">
                      Not checked
                    </Badge>
                  ) : (
                    <Badge tone="success" icon="✓">
                      {a.state === "confirmed" ? "Confirmed" : "Answered"}
                    </Badge>
                  )}
                </span>
                <span className="text-fine-print text-muted-fg">{a.state === "open" ? a.why : a.result}</span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      <Section title="What you settled">
        {run.answered.length ? (
          <ul className="flex flex-col gap-4">
            {run.answered.map((q) => {
              const { before, after } = q.result;
              const name = q.account_id ? (run.buyers.find((b) => b.account_id === q.account_id)?.account_name ?? "The buyer") : "";
              return (
                <li key={q.id} className="flex flex-col gap-1">
                  <p className="text-muted-fg">{q.text}</p>
                  <p className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold">{q.answer.replace(/[.!?]+$/, "")}.</span> {name}
                    {before && after && before.status !== after.status ? (
                      <>
                        {" "}moved from <StatusBadge status={before.status} short /> to <StatusBadge status={after.status} short />
                      </>
                    ) : after ? (
                      <>
                        {" "}
                        {before ? "stayed" : "is now"} <StatusBadge status={after.status} short />
                      </>
                    ) : null}
                    {before?.score != null && after?.score != null ? (
                      <span className="font-mono text-label tabular">
                        score {before.score.toFixed(0)} → {after.score.toFixed(0)}
                      </span>
                    ) : null}
                  </p>
                  {q.quote && q.account_id ? <p className="text-fine-print text-muted-fg">Behind the question: “{q.quote}”</p> : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-muted-fg">
            {assumptions.length
              ? "Nothing yet: this run did not stop to ask. Its open doubts are the assumptions above."
              : "Nothing to settle: no missing fact would have changed who is suggested."}
          </p>
        )}
      </Section>

      <Section title="Still not known">
        {k.unknown.length ? (
          <ul className="flex flex-col gap-1.5">
            {k.unknown.map((u) => (
              <li key={u} className="flex gap-2">
                <span aria-hidden="true" className="text-warning-fg">
                  ?
                </span>
                <span>{withTerms(u, ["sell", "buy", "pps"])}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-fg">Nothing. Every field was stated and every buyer&apos;s status is settled.</p>
        )}
      </Section>

      <p className="border-t border-rule pt-6 text-body text-muted-fg">
        Everyone else: {notFit} not a fit and {excluded.length} excluded by hard rules before any model call
        {flagged.length ? `; suitability flags on ${flagged.join(", ")}` : ""}. Every reason, answer and action is in the audit log. Nothing was sent.
      </p>
    </article>
  );
}

/** The report in four short lines: who to call, who to check, what is still open, what to do next. Built from the run's state, not the agent's words. */
function InShort({
  run,
  suggested,
  look,
  flagged,
  unknown,
  summary,
}: {
  run: DeskRun;
  suggested: DeskRun["buyers"];
  look: DeskRun["buyers"];
  flagged: string[];
  unknown: number;
  summary: string | null;
}) {
  const withDraft = suggested.filter((b) => run.drafts[b.account_id]);
  const toReview = withDraft.filter((b) => !run.actions[b.account_id]).length;
  const rows: [string, React.ReactNode][] = [
    [
      "Call",
      suggested.length
        ? suggested.map((b, i) => (
            <span key={b.account_id}>
              {i ? ", " : ""}
              <span className="font-medium">{b.account_name}</span>
              {b.allocation_usd ? <span className="font-mono tabular"> {formatUsdCompact(b.allocation_usd)}</span> : null}
            </span>
          ))
        : "Nobody. No buyer passed the rules.",
    ],
    [
      "Check first",
      look.length || flagged.length ? (
        <span className="flex flex-col gap-0.5">
          {look.map((b) => (
            <span key={b.account_id}>
              <span className="font-medium">{b.account_name}</span>: {b.reasons[0] ?? "an open doubt"}.
            </span>
          ))}
          {flagged.length ? <span>{withTerms(`Suitability flag on ${flagged.join(", ")}: compliance must look first.`)}</span> : null}
        </span>
      ) : (
        "Nobody."
      ),
    ],
    ["Still open", unknown ? `${unknown} thing${unknown === 1 ? "" : "s"} the email or the notes did not settle. They are under "Still not known".` : "Nothing."],
    [
      "Next",
      toReview
        ? `Read and approve ${toReview} draft${toReview === 1 ? "" : "s"} (not reviewed yet). Then call the buyers in the order below. You send each introduction yourself.`
        : suggested.length
          ? "Call the buyers in the order below. You send each introduction yourself."
          : "Nothing to send.",
    ],
  ];
  return <InShortBlock rows={rows} summary={summary} />;
}

/** "In short": label and value rows, and the agent's own words behind one button. */
export function InShortBlock({ rows, summary }: { rows: [string, React.ReactNode][]; summary: string | null }) {
  const [words, setWords] = useState(false);
  return (
    <section aria-label="In short" className="flex flex-col gap-3 border-t border-rule pt-6">
      <h2 className="text-section">In short</h2>
      <dl className="grid grid-cols-[7rem_1fr] gap-x-4 gap-y-2.5 text-body max-sm:grid-cols-1">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="font-mono text-label text-muted-fg uppercase sm:pt-0.5">{k}</dt>
            <dd className="max-sm:mb-1">{v}</dd>
          </div>
        ))}
      </dl>
      {summary ? (
        <div className="flex flex-col items-start gap-2">
          <button
            type="button"
            aria-expanded={words}
            onClick={() => setWords((w) => !w)}
            className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-sm border border-zinc bg-background px-2.5 text-fine-print font-medium hover:border-onyx"
          >
            {words ? "Hide the agent's own words" : "The agent's own words"}
          </button>
          {words
            ? summary
                .split(/\n\s*\n/)
                .filter(Boolean)
                .map((p, i) => (
                  <p key={i} className="max-w-[45rem] text-muted-fg">
                    {p.replace(/\*\*/g, "")}
                  </p>
                ))
            : null}
        </div>
      ) : null}
    </section>
  );
}
