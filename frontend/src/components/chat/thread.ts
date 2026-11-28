// The conversation's items, in the order they happened: the agent's words and work lines (from the
// run's events), the rep's messages (from `messages[]`), questions, what-ifs, rep facts and call
// outcomes (docs/conversation-contract.md). Pills follow the agent's next words.

import type { ApiOutcome, ApiQuestion, ApiRepFact, ApiRun, ApiWhatIf } from "@/lib/api";

export type Item =
  | { kind: "work"; lines: string[] }
  | { kind: "say"; text: string }
  | { kind: "rep"; text: string }
  | { kind: "question"; q: ApiQuestion }
  | { kind: "fact"; fact: ApiRepFact }
  | { kind: "outcome"; outcome: ApiOutcome }
  | { kind: "pills"; ids: string[] };

type Entry =
  | { at: number; order: number; type: "event"; e: ApiRun["events"][number] }
  | { at: number; order: number; type: "rep"; text: string }
  | { at: number; order: number; type: "whatif"; w: ApiWhatIf }
  | { at: number; order: number; type: "fact"; fact: ApiRepFact }
  | { at: number; order: number; type: "outcome"; outcome: ApiOutcome };

const time = (iso: string | undefined, fallback: number) => {
  const n = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(n) ? fallback : n;
};

/** Everything the thread shows, merged by time; events keep their own order on ties. */
function entries(run: ApiRun): Entry[] {
  const out: Entry[] = [];
  let last = 0;
  run.events.forEach((e, i) => {
    last = time(e.at, last);
    out.push({ at: last, order: i, type: "event", e });
  });
  const base = run.events.length;
  // The opening is shown on its own; a message equal to it is the same words.
  let openingSkipped = false;
  (run.messages ?? []).forEach((m, i) => {
    if (m.from !== "rep") return;
    if (!openingSkipped && run.opening && m.text.trim() === run.opening.trim()) {
      openingSkipped = true;
      return;
    }
    out.push({ at: time(m.at, last), order: base + i, type: "rep", text: m.text });
  });
  (run.what_ifs ?? []).forEach((w, i) => out.push({ at: time(w.at, last), order: base + 1000 + i, type: "whatif", w }));
  (run.rep_facts ?? []).forEach((f, i) => out.push({ at: time(f.at, last), order: base + 2000 + i, type: "fact", fact: f }));
  (run.outcomes ?? []).forEach((o, i) => out.push({ at: time(o.at, last), order: base + 3000 + i, type: "outcome", outcome: o }));
  return out.sort((a, b) => a.at - b.at || a.order - b.order);
}

/** The thread, in time order. Per-buyer judging lines are left out; the buyers pill has them. */
export function threadItems(run: ApiRun): Item[] {
  const items: Item[] = [];
  let pending: string[] = [];
  let pendingStep: string | null = null; // the step of the event that anchored the pending pills
  let qIndex = 0;
  const seen = new Set<string>();
  const shown = new Set<string>();
  const flush = () => {
    if (pending.length) items.push({ kind: "pills", ids: pending });
    pending = [];
    pendingStep = null;
  };
  const anchor = (id: string, step: string) => {
    if (!seen.has(id)) {
      seen.add(id);
      pending.push(id);
      pendingStep = step;
    }
  };
  for (const en of entries(run)) {
    if (en.type === "rep") {
      flush();
      items.push({ kind: "rep", text: en.text });
      continue;
    }
    if (en.type === "whatif") {
      // The what-if's card follows the agent's sentence about it.
      anchor(`whatif-${en.w.id}`, "whatif");
      continue;
    }
    if (en.type === "fact" || en.type === "outcome") {
      flush();
      items.push(en.type === "fact" ? { kind: "fact", fact: en.fact } : { kind: "outcome", outcome: en.outcome });
      // The buyer list after the rules ran again, for the new status or the re-planned split.
      anchor(`buyers@${en.type === "fact" ? en.fact.id : en.outcome.id}`, en.type);
      continue;
    }
    const e = en.e;
    if (e.step === "agent") {
      if (e.text.startsWith("System Two (")) continue;
      // The agent speaks after recording its questions; its words read better before the cards.
      let at = items.length;
      while (at > 0 && items[at - 1].kind === "question") at--;
      items.splice(at, 0, { kind: "say", text: e.text });
      flush();
      continue;
    }
    if (e.step === "ask" && e.text.startsWith("Question for the rep")) {
      const q = run.questions[qIndex++];
      if (q) {
        flush();
        items.push({ kind: "question", q });
      }
      continue;
    }
    if (e.step === "record" && e.text.startsWith("Summary:")) continue;
    if (e.step === "judge" && e.account_id) continue;
    // The answered question already says what the rep chose; a re-run's repeated steps add nothing.
    if (e.step === "ask") continue;
    // Errors are said once, in plain words, by the failure answer. Never an exception's name.
    if (/^[A-Za-z]*(Error|Exception)\b/.test(e.text) || /Traceback|Error:/.test(e.text)) continue;
    if (shown.has(e.text)) continue;
    // The failure's reason is said once, by the failure answer.
    if (run.status === "failed" && run.failure?.reason && e.text.trim() === run.failure.reason.trim()) continue;
    shown.add(e.text);
    // Pills follow the agent's next words; if it works on without speaking, they close the step they belong to.
    if (pending.length && e.step !== pendingStep) flush();
    const last = items[items.length - 1];
    if (last?.kind === "work") {
      if (last.lines[last.lines.length - 1] !== e.text && !last.lines.includes(e.text)) last.lines.push(e.text);
    } else {
      items.push({ kind: "work", lines: [e.text] });
    }
    if (e.text.startsWith("Searched the CRM: found")) anchor(run.direction === "buyer" ? "buyer" : "client", e.step);
    if (e.step === "read" && /^Read \d+ fields/.test(e.text)) {
      // A recording made from a pasted message has no CRM step: the client's pills go with the reading.
      if (run.client) anchor("client", e.step);
      anchor("ind", e.step);
    }
    if (e.step === "rule" && e.text.startsWith("Scored and routed")) anchor(run.direction === "buyer" ? "matches" : "buyers", e.step);
  }
  flush();
  // A buyer run's matches have no "Scored and routed" line of their own in every recording.
  if (run.direction === "buyer" && run.indications?.length && !seen.has("matches")) items.push({ kind: "pills", ids: ["matches"] });
  if (run.direction === "buyer" && run.buyer && !seen.has("buyer")) items.splice(0, 0, { kind: "pills", ids: ["buyer"] });
  return items;
}
