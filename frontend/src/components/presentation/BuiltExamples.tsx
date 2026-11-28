// Real examples for "How it was built", read when the site is built. Nothing here is typed by hand:
// the seller's email, Clairic's fields, Clef-flash's answers and the score parts come from one recorded
// run (public/replays/chat-elena-varga-interactive.json, a real run on synthetic data); the buyer
// record from public/data/buyers.json; the rules' numbers from public/data/rules.json (parsed from
// backend/app/rules/config.py). The question wording follows backend/app/system_one/clef.py.

import { readFileSync } from "node:fs";
import path from "node:path";
import type { ReactNode } from "react";
import { cx } from "@/components/ui";
import { formatPps, formatUsdCompact } from "@/lib/format";

const PUB = path.join(process.cwd(), "public");
const read = (p: string) => JSON.parse(readFileSync(path.join(PUB, p), "utf8"));

/** The recorded run every example comes from. */
const RUN_FILE = "replays/chat-elena-varga-interactive.json";
/** A buyer the model ruled out: its notes say fund or SPV only, and the sale is direct. */
const CLASSIFIED = "SF-ACC-003";
/** A suggested buyer, for the score parts. */
const SCORED = "SF-ACC-001";

interface Field { value: unknown; confidence: number; span: [number, number] | null }
interface Answer { value: unknown; probabilities: Record<string, number>; source?: string; stated_confidence?: string; quote?: string }
/** One buyer the second-stage reader read: stage one's answer beside the reader's, per question. */
interface ReadBuyer {
  name: string;
  why_read: string;
  answers: Record<string, { used: boolean; why: string; reader: { option: string; confidence: string; quote: string } | null; stage_one: Answer | null }>;
}
interface RunBuyer { account_id: string; account_name: string; status: string; score: number; score_parts: Record<string, number>; answers: Record<string, Answer>; reasons: string[] }
interface Reading { account_id: string; question: string; quote: string }

function load() {
  const run = read(RUN_FILE).run as {
    client: { name: string; last_email: { date: string; text: string } };
    indication: Record<string, Field | unknown>;
    buyers: RunBuyer[];
    agent_readings: Reading[];
    reader_reads?: { buyers?: Record<string, ReadBuyer> }[];
  };
  const buyers = read("data/buyers.json").buyers as Record<string, { account_name: string; segment: string; eligibility: string; ticket_min_usd: number; ticket_max_usd: number; watchlist: string[]; is_clarity_plus: boolean; crm_notes: string }>;
  const rules = read("data/rules.json") as Record<string, number>;
  return { run, buyers, rules };
}

const FIELD_LABEL: Record<string, string> = {
  issuer: "Issuer",
  pps: "Price per share",
  quantity: "Shares",
  share_type: "Share type",
  transaction_type: "Structure",
  needs_cashless_exercise: "Cashless exercise",
  partial_fill_allowed: "Partial fills",
  min_partial_usd: "Smallest piece",
  expiry_date: "Expiry",
};

const QUESTIONS: { key: string; text: string; options: string }[] = [
  { key: "issuer_interest", text: "Does the buyer want this issuer now?", options: "yes / no" },
  { key: "structure_fit", text: "Does a direct sale (or a fund) suit the buyer?", options: "fits / mismatch / unknown" },
  { key: "share_type_fit", text: "Will the buyer take this share type?", options: "yes / no" },
  { key: "price_fit", text: "Is the asking price inside the buyer's limit?", options: "in range / borderline / out of range / no price stated" },
  { key: "ticket_fit", text: "Can the buyer take a piece of this size?", options: "yes / no" },
  { key: "readiness", text: "How ready is the buyer to buy before expiry?", options: "paused / dormant / passive / active / urgent" },
];
const READINESS = ["paused", "dormant", "passive", "active", "urgent"];

const pct = (p: number) => `${Math.round(p * 100)}%`;
const word = (v: unknown, key?: string) =>
  v == null ? "not stated" : key === "readiness" ? READINESS[Number(v)] : v === true ? "yes" : v === false ? "no" : String(v).replace(/_/g, " ");

function Figure({ label, children, note }: { label: string; children: ReactNode; note?: ReactNode }) {
  return (
    <figure className="my-6 overflow-hidden rounded-xs border border-zinc bg-background">
      <figcaption className="border-b border-zinc px-4 py-2 font-mono text-label text-mid-black uppercase">{label}</figcaption>
      {children}
      {note ? <p className="border-t border-zinc px-4 py-2 text-fine-print text-mid-black">{note}</p> : null}
    </figure>
  );
}

const TD = "px-4 py-2 align-top";
const TH = "px-4 py-2 text-left font-mono text-label font-medium text-mid-black uppercase";

/** (1) One buyer record and one seller's email, as the mock CRM holds them. */
export function DataExample() {
  const { run, buyers } = load();
  const b = buyers[CLASSIFIED];
  return (
    <>
      <Figure label={`Buyer record · ${b.account_name} · synthetic`}>
        <dl className="grid grid-cols-[9rem_1fr] gap-x-4 gap-y-1 px-4 py-3 text-body max-sm:grid-cols-1">
          <dt className="text-mid-black">Type</dt>
          <dd>{b.segment.replace(/_/g, " ")}, {b.eligibility.replace(/_/g, " ")}</dd>
          <dt className="text-mid-black">Ticket</dt>
          <dd className="font-mono tabular">{formatUsdCompact(b.ticket_min_usd)} to {formatUsdCompact(b.ticket_max_usd)}</dd>
          <dt className="text-mid-black">Watchlist</dt>
          <dd>{b.watchlist.join(", ")}</dd>
          <dt className="text-mid-black">CRM notes</dt>
          <dd className="font-mono text-[0.8125rem] leading-[1.5] whitespace-pre-wrap">{b.crm_notes}</dd>
        </dl>
      </Figure>
      <Figure label={`Seller's email · ${run.client.name} · ${run.client.last_email.date} · synthetic`}>
        <p className="px-4 py-3 text-body leading-[1.55]">{run.client.last_email.text}</p>
      </Figure>
    </>
  );
}

/** (2) What Clairic returned for that email: each field, its confidence, and the words it came from. */
export function ExtractExample() {
  const { run } = load();
  const text = run.client.last_email.text;
  const rows = Object.entries(FIELD_LABEL).map(([k, label]) => {
    const f = run.indication[k] as Field;
    const v = f.value;
    const value = typeof v === "number" ? (k === "pps" ? formatPps(v) : k === "quantity" ? v.toLocaleString("en-US") : formatUsdCompact(v)) : word(v);
    return { label, value, confidence: f.confidence, words: f.span ? text.slice(f.span[0], f.span[1]) : null };
  });
  return (
    <Figure label="Clairic's answer for Elena's email · from a recorded run" note="Where no words are shown, the email does not state the field. The low confidence there is why the desk asks the rep.">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[30rem] text-body">
          <thead>
            <tr className="border-b border-zinc">
              <th className={TH}>Field</th>
              <th className={TH}>Value</th>
              <th className={cx(TH, "text-right")}>Confidence</th>
              <th className={TH}>Words in the email</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className="border-b border-silver last:border-0">
                <td className={TD}>{r.label}</td>
                <td className={cx(TD, "font-mono tabular")}>{r.value}</td>
                <td className={cx(TD, "text-right font-mono tabular", r.confidence < 0.7 && "text-warning-fg")}>{r.confidence.toFixed(2)}</td>
                <td className={cx(TD, "text-mid-black")}>{r.words ? `“${r.words}”` : "none"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Figure>
  );
}

/** (3) Clef-flash's six answers for one buyer, with the probability of each option; then Claude's reading of the same
 * buyer's notes, with its quotes. Stage one's answers come from the reader's trail, kept beside the reader's. */
export function ClassifyExample() {
  const { run } = load();
  const b = run.buyers.find((x) => x.account_id === CLASSIFIED)!;
  const read = run.reader_reads?.find((r) => r.buyers?.[CLASSIFIED])?.buyers?.[CLASSIFIED];
  const stageOne = (key: string): Answer => read?.answers[key]?.stage_one ?? b.answers[key];
  return (
    <>
      <Figure label={`Clef-flash's answers · ${b.account_name} · from the same run`}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] text-body">
            <thead>
              <tr className="border-b border-zinc">
                <th className={TH}>Question</th>
                <th className={TH}>Answer</th>
                <th className={TH}>Probabilities</th>
              </tr>
            </thead>
            <tbody>
              {QUESTIONS.map((q) => {
                const a = stageOne(q.key);
                const probs = Object.entries(a.probabilities).sort((x, y) => y[1] - x[1]);
                return (
                  <tr key={q.key} className="border-b border-silver last:border-0">
                    <td className={TD}>
                      {q.text}
                      <span className="block text-fine-print text-mid-black">{q.options}</span>
                    </td>
                    <td className={cx(TD, "font-mono font-medium")}>{word(a.value, q.key)}</td>
                    <td className={cx(TD, "font-mono text-fine-print tabular text-mid-black")}>
                      {probs.map(([k, p]) => `${word(q.key === "readiness" ? Number(k) : k === "yes" ? true : k === "no" ? false : k, q.key)} ${pct(p)}`).join(" · ")}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Figure>
      {read ? (
        <Figure
          label={`Claude's reading of the same notes · ${b.account_name}`}
          note={<>Result: <strong>not a fit</strong>. {b.reasons[0]}. Code made that call from the checked answers. Claude chose an option and quoted the notes; it did not set the status.</>}
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[30rem] text-body">
              <thead>
                <tr className="border-b border-zinc">
                  <th className={TH}>Question</th>
                  <th className={TH}>Answer</th>
                  <th className={TH}>Quote from the notes</th>
                </tr>
              </thead>
              <tbody>
                {QUESTIONS.map((q) => {
                  const row = read.answers[q.key];
                  const r = row?.reader;
                  return (
                    <tr key={q.key} className="border-b border-silver last:border-0">
                      <td className={TD}>{q.text}</td>
                      <td className={cx(TD, "font-mono font-medium")}>
                        {r ? word(r.option, q.key === "readiness" ? undefined : q.key) : "·"}
                        {r ? <span className="block text-fine-print font-normal text-mid-black">{r.confidence} confidence</span> : null}
                      </td>
                      <td className={cx(TD, "text-fine-print text-mid-black")}>
                        {r ? (r.quote === "not stated" ? "not stated" : `“${r.quote.replace(/^"|"$/g, "")}”`) : ""}
                        <span className="block">{row?.used ? "Used: " : "Not used: "}{row?.why}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Figure>
      ) : (
        <p className="mt-3 text-fine-print text-mid-black">Result: not a fit. {b.reasons[0]}.</p>
      )}
    </>
  );
}

/** (4) The criteria with the config's numbers, then one buyer's score parts adding up to the score. */
export function PickExample() {
  const { run, buyers, rules: r } = load();
  const b = run.buyers.find((x) => x.account_id === SCORED)!;
  const quoted = run.agent_readings.find((x) => x.account_id === SCORED && x.question === "price_fit");
  const a = b.answers;
  const level = Object.entries(a.readiness.probabilities).reduce((s, [k, p]) => s + Number(k) * p, 0);
  // An answer from Claude's reading carries its stated confidence (a word), mapped to a weight; never a chance.
  const by = (key: string, chance: string) => {
    const x = a[key];
    return x.source === "reader" ? `Claude read it (${x.stated_confidence} confidence, counted as ${chance}; quote checked)` : null;
  };
  const parts: [string, number, string, number][] = [
    ["Interest in the issuer", r.weight_issuer_interest, by("issuer_interest", a.issuer_interest.probabilities.yes.toFixed(2)) ?? `${r.weight_issuer_interest} × ${a.issuer_interest.probabilities.yes.toFixed(2)} (chance of yes)`, b.score_parts.issuer_interest],
    ["Structure fits", r.weight_structure_fit, by("structure_fit", a.structure_fit.probabilities.fits.toFixed(2)) ?? `${r.weight_structure_fit} × (${a.structure_fit.probabilities.fits.toFixed(2)} + half of ${a.structure_fit.probabilities.unknown.toFixed(2)} unknown)`, b.score_parts.structure_fit],
    ["Price fits", r.weight_price_fit, a.price_fit.source === "reader" && a.price_fit.quote
      ? `${r.weight_price_fit} × price credit: Claude read “${a.price_fit.quote}” (${word(a.price_fit.value)}, ${a.price_fit.stated_confidence} confidence), and code checked the quote`
      : quoted ? `full ${r.weight_price_fit}: Claude quoted “${quoted.quote}”, and code checked the quote` : `${r.weight_price_fit} × price credit`, b.score_parts.price_fit],
    ["Ready to buy", r.weight_readiness, by("readiness", `level ${level.toFixed(2)} of 4`) ?? `${r.weight_readiness} × ${level.toFixed(2)} of 4 (expected level)`, b.score_parts.readiness],
    ["Takes this share type", r.weight_share_type_fit, by("share_type_fit", a.share_type_fit.probabilities.yes.toFixed(2)) ?? `${r.weight_share_type_fit} × ${a.share_type_fit.probabilities.yes.toFixed(2)}`, b.score_parts.share_type_fit],
    ["Ticket fits", r.weight_ticket_fit, by("ticket_fit", a.ticket_fit.probabilities.yes.toFixed(2)) ?? `${r.weight_ticket_fit} × ${a.ticket_fit.probabilities.yes.toFixed(2)}`, b.score_parts.ticket_fit],
    ["ClarityPlus", r.clarity_plus_bonus, buyers[SCORED].is_clarity_plus ? "a ClarityPlus buyer" : "not ClarityPlus", b.score_parts.clarity_plus],
  ];
  const sum = parts.reduce((s, p) => s + p[3], 0);
  return (
    <>
      <ol className="my-6 flex list-decimal flex-col gap-3 pl-6 text-[1.0625rem] leading-[1.6]">
        <li>
          <strong>Hard rules first, with no model.</strong> The sale must be at least {formatUsdCompact(r.min_transaction_usd)}. The buyer must be accredited, and a qualified purchaser when the sale needs one. A buyer on the exclusion list is out. A buyer whose top ticket is below the smallest piece is not a fit.
        </li>
        <li>
          <strong>Clear mismatches.</strong> If an answer is sure that a buyer does not fit, the buyer is out. For Claude&apos;s checked answers, &ldquo;high&rdquo; counts as 90% and &ldquo;medium&rdquo; as 72%. The bars: structure at {pct(r.structure_mismatch_p)} or more, share type {pct(r.share_type_refusal_p)}, no interest {pct(r.no_interest_p)}, price {pct(r.price_out_of_range_p)}, ticket {pct(r.ticket_mismatch_p)}.
        </li>
        <li>
          <strong>A score out of 100</strong> from the six answers, weighted as in the table below. A buyer with {r.suggest_min_score} or more is <strong>suggested</strong>, unless the chance that the buyer is paused or dormant is {pct(r.not_ready_p)} or more.
        </li>
        <li>
          <strong>A human look, not a quiet drop.</strong> A large buyer (ClarityPlus, or a top ticket of {formatUsdCompact(r.large_buyer_ticket_usd)} or more) with a {pct(r.needs_look_min_interest)} or higher chance of interest goes to the rep when a key answer is below {pct(r.low_confidence)} confidence or the buyer may be paused.
        </li>
        <li>
          <strong>The split.</strong> Suggested buyers, in score order, take pieces in whole shares up to their top ticket. No piece is below the smallest piece or the buyer&apos;s own minimum. What nobody can take stays open.
        </li>
      </ol>
      <Figure label={`Score parts · ${b.account_name} · from the same run`} note={<>The parts add up to {sum.toFixed(2)}. The bar is {r.suggest_min_score}, so the buyer is suggested, first in rank.</>}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] text-body">
            <thead>
              <tr className="border-b border-zinc">
                <th className={TH}>Part</th>
                <th className={cx(TH, "text-right")}>Weight</th>
                <th className={TH}>How</th>
                <th className={cx(TH, "text-right")}>Points</th>
              </tr>
            </thead>
            <tbody>
              {parts.map(([name, w, how, pts]) => (
                <tr key={name} className="border-b border-silver last:border-0">
                  <td className={TD}>{name}</td>
                  <td className={cx(TD, "text-right font-mono tabular")}>{w}</td>
                  <td className={cx(TD, "text-fine-print text-mid-black")}>{how}</td>
                  <td className={cx(TD, "text-right font-mono tabular")}>{pts.toFixed(2)}</td>
                </tr>
              ))}
              <tr className="border-t border-onyx font-semibold">
                <td className={TD} colSpan={3}>
                  Score
                </td>
                <td className={cx(TD, "text-right font-mono tabular")}>{b.score.toFixed(2)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </Figure>
    </>
  );
}
