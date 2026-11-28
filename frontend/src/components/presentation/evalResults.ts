// The eval numbers for step 3, read when the page is built from the same file and with the same
// helpers as worker M's /eval: frontend/public/data/eval_results.json (copied from
// backend/data/ by scripts/sync-data.mjs) and evalRounds / strictOf from lib/evalResults.ts.
// It fails loudly if the file is missing: the presentation never shows mock numbers.
import { readFileSync } from "node:fs";
import path from "node:path";
import { evalRounds, strictOf, type EvalFile, type Stage } from "@/lib/evalResults";

export interface EvalSummary {
  round: number;
  /** The round's own note from the eval file: who ran it and what was not held out. */
  note: string;
  runAt: string;
  scenarios: number;
  before: Stage;
  after: Stage;
  baseline: Stage;
  /** The round the plain Claude column comes from: the newest round that ran it. */
  baselineRound: number;
  /** The stricter hard-case count (every buyer a hard case names lands as expected). */
  strict: { before?: number; after?: number; baseline?: number; total?: number } | null;
  drafts: { n: number; firstPass: number } | null;
  seconds: { system?: number; baseline?: number };
  cost: { system?: number; systemOne?: number; baseline?: number };
}

const FILE = path.join(process.cwd(), "public", "data", "eval_results.json");

function mean(xs: (number | undefined)[]): number | undefined {
  const ys = xs.filter((x): x is number => typeof x === "number");
  return ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : undefined;
}

export function loadEval(): EvalSummary {
  const file = JSON.parse(readFileSync(FILE, "utf8")) as EvalFile;
  const rounds = evalRounds(file);
  const r = rounds[0];
  // A round may skip the plain Claude call; its column then comes from the newest round that ran it.
  const b = rounds.find((x) => x.baseline);
  if (!r || !b?.baseline) throw new Error("eval_results.json: no round has a baseline");
  const s = strictOf(r);
  // Round 4 re-ran the plain Claude call once with today's rules in its prompt (worker T); when present, the column
  // shows that run, which is the fair comparison. Round 1's baseline, told the old rules, stays in the file.
  const today = (file as unknown as { baseline_today_rules?: { stages: { before: Stage }; scenarios?: { usage?: { seconds?: number; cost_usd?: number } }[] } })
    .baseline_today_rules;
  const todayStrict = (file as unknown as { hard_cases_stricter?: { baseline_today_rules?: { before?: { caught?: number } } } }).hard_cases_stricter
    ?.baseline_today_rules?.before?.caught;
  const base = ((today ?? b.baseline).scenarios ?? []).map((x) => x.usage);
  return {
    round: r.n ?? 1,
    note: r._note ?? "",
    runAt: r.run_at ?? "",
    scenarios: r.report_scenarios?.length ?? 0,
    before: r.stages.before,
    after: r.stages.after,
    baseline: today ? today.stages.before : b.baseline.stages.before,
    baselineRound: today ? 4 : b.n ?? 1,
    strict: s ? { before: s.system_before, after: s.system_after, baseline: today && todayStrict !== undefined ? todayStrict : s.baseline, total: s.total } : null,
    drafts: r.drafts ? { n: r.drafts.n, firstPass: r.drafts.first_pass } : null,
    seconds: { system: r.usage?.mean_seconds, baseline: mean(base.map((u) => u?.seconds)) },
    cost: {
      system: r.headline?.cost_per_indication_usd,
      systemOne: r.usage?.system_one_cost_usd_per_indication,
      baseline: mean(base.map((u) => u?.cost_usd)),
    },
  };
}

// ── The six scenarios, for the readable eval ─────────────────────────────────────────────────────
// From public/data/scenarios.json (the seller's message and the planted case, copied from
// backend/data by sync-data) and the newest round's per-scenario checks in eval_results.json.

export interface CheckRow {
  buyer: string;
  /** What must happen, in words. */
  want: string;
  before: { got: string; ok: boolean } | null;
  after: { got: string; ok: boolean } | null;
  /** The plain Claude call's status for this buyer, in words. */
  baseline: string;
}

export interface ScenarioRow {
  id: string;
  issuer: string;
  title: string;
  message: string;
  /** One line: the planted case, as the eval checks it. */
  planted: string;
  /** The longer note: what was planted and why it is hard. */
  why: string;
  checks: CheckRow[];
  baselineCaught: boolean;
  /** The stricter count: every buyer the case names lands as expected. */
  strict: { before?: boolean; after?: boolean; baseline?: boolean };
}

const STATUS_WORD: Record<string, string> = {
  suggested: "suggested",
  needs_look: "needs a human look",
  not_a_fit: "not a fit",
  excluded: "excluded",
  needs_suitability_check: "carry the suitability flag",
};
const word = (s: string) => STATUS_WORD[s] ?? s.replace(/_/g, " ");

function wantWords(op: string, want: string): string {
  if (op === "not") return `must not be ${word(want)}`;
  if (op === "flag") return `must ${word(want)}`;
  return `must be ${word(want)}`;
}

interface RawCheck {
  account_id: string;
  op: string;
  want: string;
  got: string;
  ok: boolean;
}
interface RawScenario {
  scenario_id: string;
  issuer: string;
  title: string;
  hard_case: string;
  before?: { hard_case_checks?: RawCheck[] };
  after?: { hard_case_checks?: RawCheck[] };
}
interface RawBaseline {
  scenario_id: string;
  predicted_suggested: string[];
  predicted_needs_look: string[];
  hard_case_caught: boolean;
}

export function loadScenarios(): ScenarioRow[] {
  const dir = path.join(process.cwd(), "public", "data");
  const read = (f: string) => JSON.parse(readFileSync(path.join(dir, f), "utf8"));
  const file = read("eval_results.json") as EvalFile & {
    rounds: Record<string, { scenarios: RawScenario[]; baseline?: { scenarios?: RawBaseline[] } }>;
    hard_cases_stricter?: { rounds?: Record<string, { before?: { scenarios?: Record<string, { caught: boolean }> }; after?: { scenarios?: Record<string, { caught: boolean }> } }>; baseline?: { before?: { scenarios?: Record<string, { caught: boolean }> } } };
  };
  const n = String(Math.max(...Object.keys(file.rounds).map(Number)));
  const round = file.rounds[n];
  const baseRound = Object.keys(file.rounds).map(Number).sort((a, b) => b - a).map((k) => file.rounds[String(k)]).find((r) => r.baseline?.scenarios?.length);
  const base = new Map((baseRound?.baseline?.scenarios ?? []).map((b) => [b.scenario_id, b]));
  const source = new Map((read("scenarios.json").scenarios as { id: string; raw_message: string; hard_case: string }[]).map((s) => [s.id, s]));
  const buyers = read("buyers.json").buyers as Record<string, { account_name: string }>;
  const strict = file.hard_cases_stricter;
  // The scenario notes name buyers by id; the page names them.
  const named = (t: string) =>
    t
      // "SF-ACC-006, 014, 017 and 021": the short ids after the first one are buyers too.
      .replace(/SF-ACC-(\d{3})((?:,? (?:and )?\d{3}\b)+)/g, (_m, first: string, rest: string) => {
        const ids = [first, ...rest.match(/\d{3}/g)!];
        const names = ids.map((n) => buyers[`SF-ACC-${n}`]?.account_name ?? `SF-ACC-${n}`);
        return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0];
      })
      .replace(/SF-ACC-\d{3}/g, (id) => buyers[id]?.account_name ?? id).replace(/needs_suitability_check/g, "suitability");
  return round.scenarios.map((s) => {
    const b = base.get(s.scenario_id);
    const baseStatus = (id: string) => (!b ? "no result" : b.predicted_suggested.includes(id) ? "suggested" : b.predicted_needs_look.includes(id) ? "needs a human look" : "not on its list");
    const before = s.before?.hard_case_checks ?? [];
    const after = s.after?.hard_case_checks ?? [];
    const checks: CheckRow[] = before.map((c, i) => ({
      buyer: buyers[c.account_id]?.account_name ?? c.account_id,
      want: wantWords(c.op, c.want),
      // A flag check passes or fails on the flag itself; the status beside it would mislead.
      before: { got: c.op === "flag" ? (c.ok ? "flag set" : "no flag") : word(c.got), ok: c.ok },
      after: after[i] ? { got: c.op === "flag" ? (after[i].ok ? "flag set" : "no flag") : word(after[i].got), ok: after[i].ok } : null,
      baseline: baseStatus(c.account_id),
    }));
    return {
      id: s.scenario_id,
      issuer: s.issuer,
      title: s.title,
      message: source.get(s.scenario_id)?.raw_message ?? "",
      planted: named(s.hard_case),
      why: named(source.get(s.scenario_id)?.hard_case ?? ""),
      checks,
      baselineCaught: b?.hard_case_caught ?? false,
      strict: {
        before: strict?.rounds?.[n]?.before?.scenarios?.[s.scenario_id]?.caught,
        after: strict?.rounds?.[n]?.after?.scenarios?.[s.scenario_id]?.caught,
        baseline: strict?.baseline?.before?.scenarios?.[s.scenario_id]?.caught,
      },
    };
  });
}
