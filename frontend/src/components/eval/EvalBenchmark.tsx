"use client";

// The eval on real numbers: backend/data/eval_results.json (copied to public/data by
// scripts/sync-data.mjs). Each round shows the system before any rep answer and after the rep's
// answers, beside the Pure-Claude baseline, then time and cost. `rounds` (an object keyed "1", "2",
// … or a list) holds every round, newest shown first; a file without it is round 1.

import { useEffect, useState } from "react";
import { cx } from "@/components/ui";
import { evalRounds, loadEvalResults, strictOf, type EvalFile, type Round } from "@/lib/evalResults";

const pct = (v: number) => `${Math.round(v * 100)}%`;
const frac = (s: string) => s.replace("/", " of ");

interface Row {
  label: string;
  what: string;
  before: string;
  after: string;
  baseline: string;
  /** Numbers to compare: higher is better. */
  nBefore: number | null;
  nBaseline: number | null;
}

function rowsFor(r: Round, strict: ReturnType<typeof strictOf>): Row[] {
  const b = r.stages.before;
  const a = r.stages.after;
  const z = r.baseline?.stages.before;
  const rows: Row[] = [
    { label: "Precision at 3", what: "of the top suggestions, how many were expected", before: `${pct(b.precision_at_3)} · ${frac(b.p3)}`, after: `${pct(a.precision_at_3)} · ${frac(a.p3)}`, baseline: z ? `${pct(z.precision_at_3)} · ${frac(z.p3)}` : "—", nBefore: b.precision_at_3, nBaseline: z?.precision_at_3 ?? null },
    { label: "Precision at 3, strict", what: "always divided by 3", before: pct(b.precision_at_3_strict), after: pct(a.precision_at_3_strict), baseline: z ? pct(z.precision_at_3_strict) : "—", nBefore: b.precision_at_3_strict, nBaseline: z?.precision_at_3_strict ?? null },
    { label: "Recall at 5", what: "expected buyers found in the top five", before: `${pct(b.recall_at_5)} · ${frac(b.r5)}`, after: `${pct(a.recall_at_5)} · ${frac(a.r5)}`, baseline: z ? `${pct(z.recall_at_5)} · ${frac(z.r5)}` : "—", nBefore: b.recall_at_5, nBaseline: z?.recall_at_5 ?? null },
    { label: "Needs a human look", what: "buyers sent for a look that should have been", before: frac(b.needs_look), after: frac(a.needs_look), baseline: z ? frac(z.needs_look) : "—", nBefore: b.needs_look_precision, nBaseline: z?.needs_look_precision ?? null },
    { label: "Status agreement", what: "buyers whose status matched", before: frac(b.agree), after: frac(a.agree), baseline: z ? frac(z.agree) : "—", nBefore: ratio(b.agree), nBaseline: z ? ratio(z.agree) : null },
    { label: "Hard cases caught", what: "the planted trap, as frozen before the run", before: `${b.hard_cases_caught} of ${b.hard_cases_total}`, after: `${a.hard_cases_caught} of ${a.hard_cases_total}`, baseline: z ? `${z.hard_cases_caught} of ${z.hard_cases_total}` : "—", nBefore: b.hard_cases_caught, nBaseline: z?.hard_cases_caught ?? null },
  ];
  if (strict) {
    const t = strict.total ?? b.hard_cases_total;
    const show = (n?: number) => (n == null ? "—" : `${n} of ${t}`);
    rows.push({ label: "Hard cases, stricter", what: "every trap buyer the case names stays out", before: show(strict.system_before), after: show(strict.system_after), baseline: show(strict.baseline), nBefore: strict.system_before ?? null, nBaseline: strict.baseline ?? null });
  }
  return rows;
}

function ratio(s: string): number {
  const [x, y] = s.split("/").map(Number);
  return y ? x / y : 0;
}

function mean(xs: number[]): number | null {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}

function RoundView({ r, count }: { r: Round; count: number }) {
  const strict = strictOf(r);
  const rows = rowsFor(r, strict);
  const asGood = rows.filter((x) => x.nBefore != null && x.nBaseline != null && x.nBaseline >= x.nBefore).map((x) => x.label.toLowerCase());
  const n = r.report_scenarios?.length ?? r.scenarios?.length ?? 6;
  const baseSec = mean((r.baseline?.scenarios ?? []).map((s) => s.usage?.seconds).filter((v): v is number => v != null));
  const baseCost = mean((r.baseline?.scenarios ?? []).map((s) => s.usage?.cost_usd).filter((v): v is number => v != null));
  const date = r.run_at ? new Date(r.run_at).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" }) : null;

  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-section">
        {count > 1 ? `Round ${r.n}${r.label ? `: ${r.label}` : ""}` : "Results"}
        {date ? <span className="ml-2 font-mono text-label text-muted-fg uppercase">{date}</span> : null}
      </h2>
      {count > 1 && r._note ? <p className="max-w-[45rem] text-fine-print text-muted-fg">{r._note}</p> : null}
      <div className="overflow-x-auto border border-zinc">
        <table className="w-full min-w-[46rem] text-body">
          <thead className="bg-inverse text-inverse-fg">
            <tr className="font-mono text-label uppercase">
              <th className="py-2.5 pl-4 text-left font-medium">{n} scenarios</th>
              <th className="px-3 text-right font-medium">Before any rep answer</th>
              <th className="px-3 text-right font-medium">After the rep&apos;s answers</th>
              <th className="pr-4 pl-3 text-right font-medium">Pure-Claude baseline</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => {
              const baseAsGood = x.nBefore != null && x.nBaseline != null && x.nBaseline >= x.nBefore;
              return (
                <tr key={x.label} className="border-b border-silver last:border-0">
                  <td className="py-2.5 pl-4">
                    <span className="block font-medium">{x.label}</span>
                    <span className="block text-fine-print text-muted-fg">{x.what}</span>
                  </td>
                  <td className="px-3 text-right font-mono tabular">{x.before}</td>
                  <td className="px-3 text-right font-mono tabular">{x.after}</td>
                  <td className={cx("pr-4 pl-3 text-right font-mono tabular", baseAsGood && "font-semibold")}>{x.baseline}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {asGood.length ? (
        <p className="text-body">
          <span className="font-semibold">Where the baseline does as well or better than the system before any answer:</span> {asGood.join(", ")}. The baseline is one Claude call per scenario
          with the whole CRM in its prompt; it never asks the rep, so its two stages are the same.
        </p>
      ) : null}
      <dl className="grid grid-cols-[12rem_1fr] gap-x-4 gap-y-1.5 text-body">
        {r.usage ? (
          <>
            <dt className="font-mono text-label text-muted-fg uppercase">System, per indication</dt>
            <dd className="font-mono tabular">
              {r.headline ? `median ${r.headline.median_latency_seconds.toFixed(1)} s · ` : ""}mean {r.usage.mean_seconds.toFixed(1)} s · US$
              {(r.usage.system_one_cost_usd_per_indication + r.usage.system_two_cost_usd_per_indication + (r.usage.reader?.cost_usd_per_indication ?? 0)).toFixed(3)} (System One US${r.usage.system_one_cost_usd_per_indication.toFixed(4)}, System Two US$
              {r.usage.system_two_cost_usd_per_indication.toFixed(3)}
              {r.usage.reader ? `, the reader US$${r.usage.reader.cost_usd_per_indication.toFixed(3)}` : ""})
            </dd>
          </>
        ) : null}
        {baseSec != null && baseCost != null ? (
          <>
            <dt className="font-mono text-label text-muted-fg uppercase">Baseline, per indication</dt>
            <dd className="font-mono tabular">
              mean {baseSec.toFixed(1)} s · US${baseCost.toFixed(3)}
            </dd>
          </>
        ) : null}
        {r.drafts ? (
          <>
            <dt className="font-mono text-label text-muted-fg uppercase">Drafts</dt>
            <dd>
              {r.drafts.first_pass} of {r.drafts.n} passed every check on the first write
            </dd>
          </>
        ) : null}
      </dl>
      <p className="text-fine-print text-muted-fg">System Two&apos;s cost is the Agent SDK&apos;s API-price figure; the runs used a subscription.</p>
    </section>
  );
}

/** The eval screen. */
export function EvalBenchmark() {
  const [file, setFile] = useState<EvalFile | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    loadEvalResults()
      .then(setFile)
      .catch(() => setFailed(true));
  }, []);

  const list = file ? evalRounds(file) : [];
  return (
    <div className="mx-auto flex w-full max-w-[65rem] flex-col gap-8 px-5 pt-8 pb-16">
      <header className="flex flex-col gap-2">
        <h1 className="text-h2">Eval</h1>
        <p className="max-w-[45rem] text-data font-normal text-muted-fg">
          Synthetic sell indications, each run once through the whole system, scored against the buyers expected for each. Beside it, one Claude call per scenario with no rules.
        </p>
      </header>
      {failed ? <p className="text-body">The eval results didn&apos;t load.</p> : null}
      {list.map((r) => (
        <RoundView key={r.n} r={r} count={list.length} />
      ))}
      <section className="flex flex-col gap-2 border-t border-zinc pt-6">
        <h2 className="text-section">What these numbers do not show</h2>
        <ul className="flex max-w-[45rem] list-disc flex-col gap-1.5 pl-5 text-body">
          <li>Six scenarios, one run each. The agent is not deterministic; a second run could ask different questions.</li>
          <li>Synthetic data with one author: the same person wrote the buyers, the notes, the scenarios, the expected outcomes and the scripted rep&apos;s answers.</li>
          <li>Not cleanly held out. Two of the six (SC-01 and SC-03) were run while the agent was built, and its prompt changed after those runs.</li>
          <li>The baseline was not tuned at all, and the frozen hard-case checks are lenient in the system&apos;s favour.</li>
        </ul>
      </section>
    </div>
  );
}
