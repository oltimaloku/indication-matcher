// Work lines in plain words, each naming who did the step: Claude (the agent), Clairic (reads the
// email into fields), Clef-flash (answers six questions per buyer), Clef (checks each draft), code
// (the rules) or the rep. The backend's event text is the input; it stays the fallback, so a line
// this file does not know still shows. Recordings carry the same strings.

export type Who = "Claude" | "Clairic" | "Clef-flash" | "Clef" | "Code" | "You";

export const WHO_ROLE: Record<Who, string> = {
  Claude: "Claude (Anthropic) runs the conversation through tools and writes the drafts.",
  Clairic: "Clairic, a Cloudflare model, reads the seller's email into the fields of a sell indication.",
  "Clef-flash": "Clef-flash, a Cloudflare decision model, answers six questions about each buyer, with a probability for each answer.",
  Clef: "Clef, a Cloudflare decision model, reads each draft for advice, projections and other problems.",
  Code: "Plain code applies the rules. No model can change a score or skip a rule.",
  You: "The rep.",
};

/** One line to show. `kind` groups lines that say the same thing about different buyers. */
export interface WorkLine {
  who: Who | null;
  text: string;
  kind?: string;
  /** The buyer's name, for a merged line. */
  name?: string;
  /** For draft checks: every check passed. */
  pass?: boolean;
}

const RULES: [RegExp, (m: RegExpMatchArray) => WorkLine | null][] = [
  [/^Reading the seller's message$/, () => null],
  [/^Searched the CRM: found the buyer (.+)$/, (m) => ({ who: "Claude", text: `searched the CRM and found the buyer ${m[1]}` })],
  [/^Searched the CRM: found (.+)$/, (m) => ({ who: "Claude", text: `searched the CRM and found ${m[1]}` })],
  [/^Searched the CRM for (.+)$/, (m) => ({ who: "Claude", text: `searched the CRM for ${m[1]}` })],
  [/^Read (.+?)'s last email (.+)$/, (m) => ({ who: "Claude", text: `read ${m[1]}'s last email ${m[2]}` })],
  [/^Read (\d+) fields \([^)]*\)\.?\s*(?:Least sure of (.+?) \(([\d.]+)\))?/, (m) => ({ who: "Clairic", text: `read ${m[1]} fields from the email${m[2] ? `. Least sure of ${m[2]} (confidence ${m[3]})` : ""}` })],
  [/^Hard rules removed (\d+) of (\d+)/, (m) => ({ who: "Code", text: `applied the hard rules: ${m[1]} of ${m[2]} buyers out before any model call` })],
  [/^Judging (\d+) buyers on 6 questions each/, (m) => ({ who: "Clef-flash", text: `answered 6 questions for each of ${m[1]} buyers` })],
  [/^Judging (.+) against (\d+) open sell indications/, (m) => ({ who: "Clef-flash", text: `answered 6 questions about ${m[1]} for each of ${m[2]} open sell indications` })],
  [/^Scored and routed: (.+)$/, (m) => ({ who: "Code", text: `applied the rules: ${m[1].replace(/(\b1 )need a human look/, "$1needs a human look")}` })],
  [/^Split (US\$[\d,]+ of US\$[\d,]+) across (\d+) buyers?/, (m) => ({ who: "Code", text: `split ${m[1]} across ${m[2]} buyer${m[2] === "1" ? "" : "s"}` })],
  [/^Read from (.+?)'s notes(?: for (.+?))?: (.+)$/, (m) => ({ who: "Claude", text: `quoted ${m[1]}'s notes${m[2] ? ` for ${m[2]}` : ""}: ${m[3]}. Code ran the rules again`, kind: "quote", name: m[1] })],
  [/^(.+) moved from (.+) to (.+)$/, (m) => ({ who: "Code", text: `moved ${m[1]} from ${m[2]} to ${m[3]}`, kind: "moved", name: m[1] })],
  [/^Drafted the introduction to (.+?) for the (.+?) sell indication$/, (m) => ({ who: "Claude", text: `wrote the draft to ${m[1]} for the ${m[2]} sell indication`, kind: "draft", name: m[2] })],
  [/^Drafted the introduction (?:for|to) (.+)$/, (m) => ({ who: "Claude", text: `wrote the draft for ${m[1]}`, kind: "draft", name: m[1] })],
  [/^Checked the draft for (.+?): (\d+) of (\d+)(?: checks)? pass(.*)$/, (m) => ({ who: "Clef", text: `checked the draft for ${m[1]}: ${m[2]} of ${m[3]} checks pass${m[4]}`, kind: "check", name: m[1], pass: m[2] === m[3] })],
  [/^The draft for (.+?) is out of date: (.+)$/, (m) => ({ who: "Code", text: `marked the draft for ${m[1]} out of date: ${m[2]}`, kind: "stale", name: m[1] })],
  [/^Questions are over\. (.+)$/, (m) => ({ who: "Code", text: `no more questions for you. ${m[1]}` })],
  [/^Wrote (.+) to the audit log$/, (m) => ({ who: "Code", text: `wrote ${m[1]} to the audit log` })],
  [/^What-if: (.+)$/, (m) => ({ who: "Code", text: `ran the rules on a copy of the terms: ${m[1].replace(/\bpps\b/, "PPS")}` })],
  [/^Recorded (.+)$/, (m) => ({ who: "Code", text: `recorded ${m[1]}` })],
  [/^(.+) chose (approve|flag|dismiss) for (.+)$/, (m) => ({ who: "You", text: `${m[2] === "approve" ? "approved" : m[2] === "flag" ? "flagged" : "dismissed"} the draft for ${m[3]}` })],
];

export function describeWork(raw: string): WorkLine | null {
  for (const [re, fn] of RULES) {
    const m = raw.match(re);
    if (m) return fn(m);
  }
  return { who: null, text: raw };
}

const MERGED: Record<string, (ls: WorkLine[]) => WorkLine> = {
  quote: (ls) => ({ who: "Claude", text: `quoted the notes of ${ls.length} buyers. Code ran the rules again after each one` }),
  moved: (ls) => ({ who: "Code", text: `moved ${ls.length} buyers to a new status` }),
  draft: (ls) => ({ who: "Claude", text: `wrote ${ls.length} drafts` }),
  check: (ls) => ({ who: "Clef", text: `checked each of the ${ls.length} drafts: ${ls.every((l) => l.pass) ? "all checks pass" : `${ls.filter((l) => !l.pass).length} fail a check`}` }),
  stale: (ls) => ({ who: "Code", text: `marked ${ls.length} drafts out of date, because their pieces changed` }),
};

/** One shown line: a single step, or several of one kind merged, with the steps behind it. */
export interface ShownLine {
  line: WorkLine;
  detail: WorkLine[];
}

/** The lines to show: unknown-to-us lines as they are, runs of one kind merged into one line. */
export function tidyWork(raw: string[]): ShownLine[] {
  const lines = raw.map(describeWork).filter((l): l is WorkLine => l !== null);
  const out: ShownLine[] = [];
  for (const l of lines) {
    const prev = out[out.length - 1];
    if (l.kind && prev && (prev.detail[0]?.kind ?? prev.line.kind) === l.kind) {
      const detail = prev.detail.length ? [...prev.detail, l] : [prev.line, l];
      out[out.length - 1] = { line: MERGED[l.kind](detail), detail };
    } else {
      out.push({ line: l, detail: [] });
    }
  }
  return out;
}
