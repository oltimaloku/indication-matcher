import { cx } from "@/components/ui";
import type { EvalSummary } from "./evalResults";

// The eval's headline numbers, read from the eval results file at build time (see
// evalResults.ts). Three columns: the system before any rep answer, after the rep's answers,
// and one plain Claude call with the same rules and buyers.

const usd = (n: number | undefined, digits: number) => (n === undefined ? "" : `US$${n.toFixed(digits)}`);
const num = (n: number | undefined) => (n === undefined ? "" : n.toFixed(1));
const frac = (s: string) => s.replace("/", " / ");
const of = (n: number | undefined, total: number | undefined) => (n === undefined || total === undefined ? "" : `${n} / ${total}`);

export function EvalTable({ e }: { e: EvalSummary }) {
  const rows: { label: string; hint: string; cells: [string, string, string] }[] = [
    {
      label: "Planted hard cases caught",
      hint: "The planted buyers got the correct status",
      cells: [
        of(e.before.hard_cases_caught, e.before.hard_cases_total),
        of(e.after.hard_cases_caught, e.after.hard_cases_total),
        of(e.baseline.hard_cases_caught, e.baseline.hard_cases_total),
      ],
    },
  ];
  if (e.strict) {
    rows.push({
      label: "Hard cases, stricter count",
      hint: "Every buyer that the case names got the correct status",
      cells: [of(e.strict.before, e.strict.total), of(e.strict.after, e.strict.total), of(e.strict.baseline, e.strict.total)],
    });
  }
  rows.push(
    { label: "Precision at 3", hint: "Of the top three suggestions, how many were correct", cells: [frac(e.before.p3), frac(e.after.p3), frac(e.baseline.p3)] },
    { label: "Recall at 5", hint: "Of the correct buyers, how many were in the top five", cells: [frac(e.before.r5), frac(e.after.r5), frac(e.baseline.r5)] },
    { label: "Buyer statuses that agree", hint: "Each buyer in each scenario got the correct status", cells: [frac(e.before.agree), frac(e.after.agree), frac(e.baseline.agree)] },
    {
      label: "Drafts passing the checks",
      hint: "No advice, no projections, seller not named",
      cells: [e.drafts ? of(e.drafts.firstPass, e.drafts.n) : "", "", "No drafts"],
    },
    { label: "Seconds per indication", hint: "Mean time of work, without the time the rep takes", cells: [num(e.seconds.system), "", num(e.seconds.baseline)] },
    {
      label: "Cost per indication",
      hint: e.cost.systemOne === undefined ? "At API prices" : `At API prices. The Cloudflare models cost ${usd(e.cost.systemOne, 4)}, Claude the rest`,
      cells: [usd(e.cost.system, 3), "", usd(e.cost.baseline, 3)],
    },
  );
  const heads = ["Before the rep answers", "After the rep answers", "One plain Claude call"];
  return (
    <div className="w-full">
      {/* Phones: one block per measure, the three results under it. */}
      <dl className="flex flex-col border-t border-onyx md:hidden">
        {rows.map((r) => (
          <div key={r.label} className="border-b border-rule py-3">
            <dt>
              <span className="block text-data text-foreground">{r.label}</span>
              <span className="block text-fine-print text-mid-black">{r.hint}</span>
            </dt>
            {r.cells.map((c, i) =>
              c === "" ? null : (
                <dd key={i} className="mt-1.5 flex items-baseline justify-between gap-4">
                  <span className="font-mono text-label text-mid-black uppercase">{heads[i]}</span>
                  <span className="shrink-0 font-mono text-data whitespace-nowrap text-foreground tabular">{c}</span>
                </dd>
              ),
            )}
          </div>
        ))}
      </dl>
      <table className="hidden w-full border-collapse text-left md:table">
        <caption className="sr-only">Eval results, round {e.round}</caption>
        <thead>
          <tr className="bg-onyx text-ivory">
            <th scope="col" className="px-5 py-2.5 font-mono text-label font-medium uppercase">
              {e.scenarios} reported scenarios
            </th>
            {heads.map((h, i) => (
              <th key={h} scope="col" className={cx("px-3 py-2.5 text-right font-mono text-label font-medium uppercase", i === 1 && "text-silver")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-b border-rule">
              <th scope="row" className="px-5 py-3 align-top font-normal">
                <span className="block text-data text-foreground">{r.label}</span>
                <span className="block text-fine-print text-mid-black">{r.hint}</span>
              </th>
              {r.cells.map((c, i) => (
                <td
                  key={i}
                  className={cx(
                    "px-3 py-3 text-right align-top font-mono text-data tabular",
                    i === 1 ? "text-mid-black" : "text-foreground",
                    c === "" && "text-muted-fg",
                  )}
                >
                  {c === "" ? "·" : c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
