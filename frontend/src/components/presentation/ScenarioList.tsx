import { cx } from "@/components/ui";
import type { CheckRow, ScenarioRow } from "./evalResults";

// The six eval scenarios as rows. Each row opens in place (a <details>, so it works in the static
// export with no script): the seller's message, what was planted and why it is hard, each check
// before and after the rep's answers, and what the plain Claude call did.

function Mark({ ok }: { ok: boolean | undefined }) {
  if (ok === undefined) return <span className="text-muted-fg">·</span>;
  return (
    <span className={cx("font-mono", ok ? "text-foreground" : "text-destructive")}>
      <span aria-hidden="true">{ok ? "✓" : "✕"}</span>
      <span className="sr-only">{ok ? "passed" : "failed"}</span>
    </span>
  );
}

const count = (rows: CheckRow[], k: "before" | "after") => `${rows.filter((r) => r[k]?.ok).length}/${rows.length}`;

function Label({ children }: { children: string }) {
  return <p className="font-mono text-label text-mid-black uppercase">{children}</p>;
}

export function ScenarioList({ rows }: { rows: ScenarioRow[] }) {
  return (
    <div className="border-t border-onyx">
      <div aria-hidden="true" className="hidden grid-cols-[7rem_1fr_9rem] gap-4 border-b border-zinc py-2 font-mono text-label text-mid-black uppercase sm:grid">
        <span>Issuer</span>
        <span>Planted hard case</span>
        <span className="text-right">Checks passed</span>
      </div>
      {rows.map((s) => (
        <details key={s.id} className="group border-b border-zinc">
          <summary className="grid cursor-pointer list-none grid-cols-[1fr_auto] gap-x-4 gap-y-1 py-4 hover:bg-platinum sm:grid-cols-[7rem_1fr_9rem] [&::-webkit-details-marker]:hidden">
            <span className="flex items-baseline gap-2 text-data font-semibold text-foreground">
              <span aria-hidden="true" className="inline-block w-3 font-mono text-mid-black transition-transform group-open:rotate-90">
                ›
              </span>
              {s.issuer}
            </span>
            <span className="col-span-2 row-start-2 pl-5 text-body leading-[1.45] text-foreground sm:col-span-1 sm:row-start-1 sm:col-start-2 sm:pl-0">{s.planted}</span>
            <span className="text-right font-mono text-fine-print whitespace-nowrap text-foreground tabular sm:col-start-3">
              {count(s.checks, "before")} → {count(s.checks, "after")}
            </span>
          </summary>
          <div className="flex flex-col gap-6 pt-1 pb-8 pl-5">
            <div>
              <Label>The seller&apos;s message</Label>
              <blockquote className="mt-2 border-l-2 border-onyx bg-parchment px-4 py-3 text-body leading-[1.5]">{s.message}</blockquote>
            </div>
            <div>
              <Label>What was planted, and why it is hard</Label>
              <p className="mt-2 text-body leading-[1.55] text-foreground">{s.why}</p>
            </div>
            <div>
              <Label>Each check</Label>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full min-w-[34rem] border-collapse text-left text-body">
                  <thead>
                    <tr className="border-b border-onyx font-mono text-label text-mid-black uppercase">
                      <th scope="col" className="py-2 pr-3 font-medium">Buyer, and what must happen</th>
                      <th scope="col" className="px-3 py-2 font-medium">Before the rep answers</th>
                      <th scope="col" className="px-3 py-2 font-medium">After</th>
                      <th scope="col" className="py-2 pl-3 font-medium">Plain Claude call</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.checks.map((c, i) => (
                      <tr key={i} className="border-b border-rule align-top">
                        <th scope="row" className="py-2.5 pr-3 font-normal">
                          <span className="font-semibold">{c.buyer}</span> {c.want}
                        </th>
                        <td className="px-3 py-2.5">
                          <Mark ok={c.before?.ok} /> {c.before?.got}
                        </td>
                        <td className="px-3 py-2.5">
                          <Mark ok={c.after?.ok} /> {c.after?.got}
                        </td>
                        <td className="py-2.5 pl-3 text-mid-black">{c.baseline}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-3 text-fine-print text-mid-black">
                The plain Claude call {s.baselineCaught ? "passed" : "did not pass"} this case.
                {s.strict.before !== undefined
                  ? ` On the stricter count (every buyer the case names), the system ${s.strict.before ? "passed" : "failed"} before the rep answered and ${s.strict.after ? "passed" : "failed"} after. The plain call ${s.strict.baseline ? "passed" : "failed"}.`
                  : ""}
              </p>
            </div>
          </div>
        </details>
      ))}
    </div>
  );
}
