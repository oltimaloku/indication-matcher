// The eval results, one loader for every screen that shows them (the /eval page, and the
// presentation's "how it was built" step). The source is backend/data/eval_results.json, copied to
// public/data/eval_results.json by scripts/sync-data.mjs (GET /api/eval/latest serves the same file).
// `evalRounds` turns the file into a list of rounds, newest first, each with its stricter count.

export interface Stage {
  precision_at_3: number;
  p3: string;
  precision_at_3_strict: number;
  recall_at_5: number;
  r5: string;
  hard_cases_caught: number;
  hard_cases_total: number;
  /** The stricter hard-case count, when the file carries it. */
  hard_cases_strict?: number;
  hard_cases_strict_caught?: number;
  needs_look_precision: number;
  needs_look: string;
  agree: string;
}

export interface ScenarioUsage {
  seconds: number;
  cost_usd: number;
}

export interface Round {
  /** The round's number, from its key in `rounds`. */
  n?: number;
  _note?: string;
  label?: string;
  run_at?: string;
  report_scenarios?: string[];
  stages: { before: Stage; after: Stage };
  drafts?: { n: number; first_pass: number; final_pass: number };
  usage?: {
    mean_seconds: number;
    system_one_cost_usd_per_indication: number;
    system_two_cost_usd_per_indication: number;
    /** Round 4 on: the second-stage reader (Claude reading the notes of the buyers that pass the filter). */
    reader?: { cost_usd_per_indication: number };
  };
  headline?: { median_latency_seconds: number; cost_per_indication_usd: number };
  baseline?: { stages: { before: Stage; after: Stage }; scenarios?: { usage?: ScenarioUsage }[] };
  scenarios?: { usage?: ScenarioUsage }[];
  /** Stricter hard-case counts: { system_before, baseline } as "caught/total" or numbers. */
  hard_cases_strict?: { system_before?: number; system_after?: number; baseline?: number; total?: number };
}

export interface Count {
  caught: number;
  total: number;
}

export interface EvalFile extends Round {
  rounds?: Round[] | Record<string, Round>;
  /** The stricter hard-case count for every round, and the baseline's. */
  hard_cases_stricter?: {
    definition?: string;
    rounds?: Record<string, { before?: Count; after?: Count }>;
    baseline?: { before?: Count };
  };
}

export function evalRounds(file: EvalFile): Round[] {
  const rs = file.rounds;
  const list = !rs ? [{ ...file, n: 1 }] : Array.isArray(rs) ? rs.map((r, i) => ({ ...r, n: r.n ?? i + 1 })) : Object.entries(rs).map(([k, r]) => ({ ...r, n: Number(k) }));
  const strict = file.hard_cases_stricter;
  return list
    .map((r) => {
      const mine = strict?.rounds?.[String(r.n)];
      if (!mine || r.hard_cases_strict) return r;
      return { ...r, hard_cases_strict: { system_before: mine.before?.caught, system_after: mine.after?.caught, baseline: strict?.baseline?.before?.caught, total: mine.before?.total ?? mine.after?.total } };
    })
    .sort((a, b) => (b.n ?? 0) - (a.n ?? 0));
}

export function strictOf(r: Round): { system_before?: number; system_after?: number; baseline?: number; total?: number; cited: boolean } | null {
  if (r.hard_cases_strict) return { ...r.hard_cases_strict, cited: false };
  const b = r.stages.before;
  if (b.hard_cases_strict_caught != null) {
    return { system_before: b.hard_cases_strict_caught, system_after: r.stages.after.hard_cases_strict_caught, baseline: r.baseline?.stages.before.hard_cases_strict_caught, total: b.hard_cases_total, cited: false };
  }
  return null;
}


/** Fetch the results the static build carries. */
export async function loadEvalResults(): Promise<EvalFile> {
  const r = await fetch("/data/eval_results.json");
  if (!r.ok) throw new Error(`eval results: ${r.status}`);
  return (await r.json()) as EvalFile;
}
