"use client";

// The rules in plain words, with the real numbers. The numbers come from
// public/data/rules.json, which scripts/sync-data.mjs parses out of backend/app/rules/config.py
// when the site is built. Then what the rules did in this run. The words describe
// backend/app/rules/ (hard_rules.py, score.py, routing.py, split.py); change them together.

import { useEffect, useState, type ReactNode } from "react";
import { Term } from "@/components/ui";
import { formatUsdCompact } from "@/lib/format";
import type { Buyer } from "@/lib/types";

interface Rules {
  min_transaction_usd: number;
  structure_mismatch_p: number;
  share_type_refusal_p: number;
  no_interest_p: number;
  price_out_of_range_p: number;
  ticket_mismatch_p: number;
  weight_issuer_interest: number;
  weight_structure_fit: number;
  weight_price_fit: number;
  weight_share_type_fit: number;
  weight_ticket_fit: number;
  weight_readiness: number;
  clarity_plus_bonus: number;
  suggest_min_score: number;
  not_ready_p: number;
  large_buyer_ticket_usd: number;
  needs_look_min_interest: number;
  low_confidence: number;
  max_rep_questions: number;
}

let cache: Promise<Rules> | null = null;
function loadRules(): Promise<Rules> {
  cache ??= fetch("/data/rules.json").then((r) => (r.ok ? (r.json() as Promise<Rules>) : Promise.reject(new Error(String(r.status)))));
  return cache;
}

const pct = (p: number) => `${Math.round(p * 100)}%`;

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2 border-t border-zinc px-5 py-4 first:border-t-0">
      <h3 className="font-mono text-label text-foreground uppercase">{title}</h3>
      {children}
    </section>
  );
}

export interface RunCounts {
  buyers: Buyer[];
  /** "the buyer" in a buyer-first run, where the rows are sell indications. */
  direction: "seller" | "buyer";
}

export function RulesCard({ run }: { run: RunCounts }) {
  const [r, setR] = useState<Rules | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    loadRules().then(setR, () => setFailed(true));
  }, []);
  if (failed) return <p className="p-5 text-body">The rules file did not load. The rules are in backend/app/rules/config.py.</p>;
  if (!r) return <p className="p-5 text-body text-muted-fg">Loading the rules…</p>;

  const parts: [string, number, string][] = [
    ["Interest in this issuer", r.weight_issuer_interest, "times the chance of yes"],
    ["Price fits", r.weight_price_fit, "full points in range, part for no stated price or borderline"],
    ["Structure fits (direct or fund)", r.weight_structure_fit, "times the chance it fits, half points for unknown"],
    ["Ready to buy now", r.weight_readiness, "scaled by how active the buyer is"],
    ["Takes this share type", r.weight_share_type_fit, "times the chance of yes"],
    ["Ticket size fits", r.weight_ticket_fit, "times the chance of yes"],
    ["ClarityPlus", r.clarity_plus_bonus, "a small tie-breaker"],
  ];
  const by = (s: Buyer["status"]) => run.buyers.filter((b) => b.status === s);
  const excluded = by("excluded");
  const look = by("needs_look");

  return (
    <div className="flex flex-col bg-background text-body">
      <p className="px-5 pt-4 pb-1 text-muted-fg">
        Code applies these rules. The models only answer questions. No model can change a score, skip a rule or approve a draft.
      </p>
      <Block title="1 · Hard rules, before any model call">
        <ul className="flex list-disc flex-col gap-1 pl-5">
          <li>The sell indication must be at least {formatUsdCompact(r.min_transaction_usd)}: shares times price per share.</li>
          <li>The buyer must be an accredited investor, and a <Term k="qp">qualified purchaser</Term> when the sell indication requires one.</li>
          <li>A buyer on the seller&apos;s or issuer&apos;s exclusion list is out.</li>
          <li>A buyer whose top ticket is less than the smallest piece they could take is not a fit. With partial fills, the smallest piece is {formatUsdCompact(r.min_transaction_usd)} or the seller&apos;s own minimum, whichever is larger.</li>
          <li>A Canadian buyer who is not a permitted client stays in the list with a <Term k="suitability">suitability flag</Term>. Compliance must look first.</li>
        </ul>
      </Block>
      <Block title="2 · Clear mismatches">
        <p>
          Clef-flash gives a probability for each answer. A buyer is not a fit when it is sure of a mismatch: structure {pct(r.structure_mismatch_p)}, share type {pct(r.share_type_refusal_p)}, no interest {pct(r.no_interest_p)}, price out of range {pct(r.price_out_of_range_p)}, ticket {pct(r.ticket_mismatch_p)}.
        </p>
      </Block>
      <Block title="3 · The score out of 100">
        <table className="w-full text-left">
          <tbody>
            {parts.map(([name, w, how]) => (
              <tr key={name} className="border-b border-silver last:border-0">
                <td className="py-1.5 pr-3 align-top">
                  {name}
                  <span className="block text-fine-print text-muted-fg">{how}</span>
                </td>
                <td className="py-1.5 text-right align-top font-mono tabular">{w}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          A buyer with a score of {r.suggest_min_score} or more is <strong>suggested</strong>, unless the chance that the buyer is paused or dormant is {pct(r.not_ready_p)} or more.
        </p>
      </Block>
      <Block title="4 · When a person must look">
        <p>
          A large buyer (<Term k="plus">ClarityPlus</Term>, or a top ticket of {formatUsdCompact(r.large_buyer_ticket_usd)} or more) is not dropped quietly. If the chance of interest is {pct(r.needs_look_min_interest)} or more, but one key answer has a confidence below {pct(r.low_confidence)} or the buyer may be paused, the buyer <strong>needs a human look</strong>. You see the exact doubt.
        </p>
        <p className="text-muted-fg">Where one fact from you would change a status, the agent asks you. It asks {r.max_rep_questions} questions about buyers at most.</p>
      </Block>
      <Block title="5 · The split">
        <p>
          Suggested buyers take pieces in rank order, in whole shares, each up to their top ticket. No piece is below the smallest piece or the buyer&apos;s own minimum ticket. An amount from a call comes first. Shares that nobody can take stay open. With no partial fills, the first buyer who can take all of it gets all of it.
        </p>
      </Block>
      {run.direction === "seller" && run.buyers.length ? (
        <Block title="In this run">
          <ul className="flex flex-col gap-1">
            <li>
              <strong>{by("suggested").length}</strong> suggested · <strong>{look.length}</strong> need a human look · <strong>{by("not_a_fit").length}</strong> not a fit · <strong>{excluded.length}</strong> out on a hard rule, of {run.buyers.length} buyers.
            </li>
            {excluded.map((b) => (
              <li key={b.account_id} className="text-fine-print">
                <span className="font-medium">{b.account_name}</span> is out: {b.reasons[0] ?? "a hard rule"}.
              </li>
            ))}
            {look.map((b) => (
              <li key={b.account_id} className="text-fine-print">
                <span className="font-medium">{b.account_name}</span> needs a look: {b.reasons[0] ?? "an open doubt"}.
              </li>
            ))}
          </ul>
          <p className="text-fine-print text-muted-fg">Open Buyers to see each buyer&apos;s score parts and the notes behind them.</p>
        </Block>
      ) : null}
      <p className="border-t border-zinc px-5 py-3 text-fine-print text-muted-fg">Numbers from backend/app/rules/config.py, copied when the site was built.</p>
    </div>
  );
}
