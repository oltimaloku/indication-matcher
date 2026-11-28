"use client";

// The runs to come back to, on the desk's empty state (GET /api/runs). Live only: a replay has no
// runs of its own. Opening a row restores the whole conversation and its report.

import { useEffect, useState } from "react";
import { listRuns, type ApiRunRow } from "@/lib/api";

/** The run's status in plain words. */
export function statusWords(r: Pick<ApiRunRow, "status" | "open_questions" | "suggested" | "needs_look" | "direction" | "passed">): string {
  if (r.status === "asking") return r.open_questions > 1 ? `${r.open_questions} questions for you` : "A question for you";
  if (r.status === "done") {
    const what = r.direction === "buyer" ? "to show" : "to call";
    return `Report ready · ${r.suggested} ${what}${r.needs_look ? `, ${r.needs_look} to check` : ""}${r.passed ? `, ${r.passed} passed` : ""}`;
  }
  if (r.status === "failed") return "Stopped";
  return "Working";
}

/** "4 min ago", "3 h ago", "26 Nov". */
export function touched(iso: string, now = Date.now()): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "";
  const min = Math.round((now - t) / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  if (min < 24 * 60) return `${Math.round(min / 60)} h ago`;
  return new Date(t).toLocaleDateString("en-US", { day: "numeric", month: "short" });
}

function expires(date: string | null): string {
  if (!date) return "";
  const d = new Date(`${date}T00:00:00`);
  return Number.isNaN(d.getTime()) ? date : `expires ${d.toLocaleDateString("en-US", { day: "numeric", month: "short" })}`;
}

/** A quiet list of runs in progress. Nothing shows until the list has loaded, or if it is empty. */
export function InProgress({ onOpen }: { onOpen: (row: ApiRunRow) => void }) {
  const [rows, setRows] = useState<ApiRunRow[] | null>(null);
  const [now, setNow] = useState(0);
  useEffect(() => {
    let alive = true;
    listRuns()
      .then((r) => {
        if (!alive) return;
        setNow(Date.now());
        // Runs started from the rep's words: a client or a buyer. Scenario and eval runs are left out.
        setRows(r.filter((x) => x.client || x.buyer || !x.scenario_id));
      })
      .catch(() => alive && setRows([]));
    return () => {
      alive = false;
    };
  }, []);
  if (!rows?.length) return null;
  return <InProgressList rows={rows} now={now} onOpen={onOpen} />;
}

/** The rows themselves (also drawn on /design). */
export function InProgressList({ rows, now, onOpen }: { rows: ApiRunRow[]; now: number; onOpen: (row: ApiRunRow) => void }) {
  return (
    <section aria-labelledby="in-progress" className="flex flex-col gap-1.5">
      <h2 id="in-progress" className="font-mono text-label text-muted-fg uppercase">
        In progress
      </h2>
      <ul className="flex flex-col border-t border-silver">
        {rows.slice(0, 6).map((r) => {
          const who = r.direction === "buyer" ? (r.buyer?.account_name ?? "A buyer") : (r.client?.name ?? "No client found yet");
          return (
            <li key={r.run_id}>
              <button
                type="button"
                onClick={() => onOpen(r)}
                className="grid w-full cursor-pointer grid-cols-[1fr_auto] items-baseline gap-x-4 gap-y-0.5 border-b border-silver py-2 text-left hover:bg-input-hover max-sm:grid-cols-1"
              >
                <span className="text-body">
                  <span className="font-medium">{who}</span>
                  <span className="text-muted-fg">
                    {" "}
                    · {r.direction === "buyer" ? "buyer first" : (r.issuer ?? "—")} · {statusWords(r)}
                  </span>
                </span>
                <span className="font-mono text-label whitespace-nowrap text-muted-fg tabular">
                  {touched(r.updated_at, now)}
                  {r.expiry_date ? ` · ${expires(r.expiry_date)}` : ""}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
