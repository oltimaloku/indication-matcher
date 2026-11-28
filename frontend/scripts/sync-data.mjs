// Copies the backend's data the page needs with no backend into public/, so a static build has it:
// the recorded runs (backend/data/replays → public/replays), the eval results, the buyers' CRM
// records and the demo CRM (→ public/data). Runs before `dev` and `build`. The copies are committed,
// so a checkout without backend/ still builds; when backend/data is missing, this leaves them alone.
// Every record is synthetic.

import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const front = path.resolve(here, "..");
const data = path.resolve(front, "..", "backend", "data");
const outData = path.join(front, "public", "data");
const outReplays = path.join(front, "public", "replays");

if (!existsSync(data)) {
  console.log("sync-data: no backend/data here; keeping the committed copies in public/.");
  process.exit(0);
}

const read = (p) => JSON.parse(readFileSync(p, "utf8"));
const write = (p, v) => writeFileSync(p, JSON.stringify(v) + "\n");
mkdirSync(outData, { recursive: true });

// The demo CRM, each client with its last email (the scenario's seller message), as search_crm returns it.
const scenarios = Object.fromEntries(read(path.join(data, "scenarios.json")).scenarios.map((s) => [s.id, s]));
const crm = read(path.join(data, "crm.json"));
const clients = crm.clients.map((c) => ({
  ...c,
  synthetic: true,
  last_email: { date: c.last_email_date, from: c.name, text: scenarios[c.scenario_id]?.raw_message ?? "" },
}));
write(path.join(outData, "crm.json"), { synthetic: true, rep: crm.rep, clients });

// The buyers' CRM records, keyed by account id (the shape of GET /api/buyers).
const buyers = read(path.join(data, "buyers.json")).buyers;
write(path.join(outData, "buyers.json"), { synthetic: true, buyers: Object.fromEntries(buyers.map((b) => [b.account_id, b])) });

// The eval results, as GET /api/eval/latest serves them.
write(path.join(outData, "eval_results.json"), read(path.join(data, "eval_results.json")));

// The rules' numbers, parsed from backend/app/rules/config.py (never typed by hand), for the Rules card.
// The Docker web stage has no backend/app, so a missing config keeps the committed copy.
const configPy = path.resolve(front, "..", "backend", "app", "rules", "config.py");
if (existsSync(configPy)) {
  const src = readFileSync(configPy, "utf8");
  const rules = { source: "backend/app/rules/config.py" };
  for (const m of src.matchAll(/^\s{4}(\w+): (?:float|int) = ([\d_.]+)/gm)) rules[m[1]] = Number(m[2].replace(/_/g, ""));
  const credit = src.match(/price_credit: dict\[str, float\] = \{([\s\S]*?)\}/);
  if (credit) rules.price_credit = Object.fromEntries([...credit[1].matchAll(/"(\w+)": ([\d.]+)/g)].map((m) => [m[1], Number(m[2])]));
  const crit = src.match(/critical_questions: tuple\[str, \.\.\.\] = \(([^)]*)\)/);
  if (crit) rules.critical_questions = [...crit[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
  write(path.join(outData, "rules.json"), rules);
}

// The six reported eval scenarios, for the readable eval on "How it was built".
write(path.join(outData, "scenarios.json"), {
  synthetic: true,
  scenarios: read(path.join(data, "scenarios.json")).scenarios.map((s) => ({ id: s.id, title: s.title, split: s.split, raw_message: s.raw_message, hard_case: s.hard_case, indication: s.indication })),
});

// The recorded runs. A chat run (started from the rep's words) has `opening`, `mode` and `client`.
// A scenario run (seller message pasted, before the chat existed) is kept only for a client and mode
// that has no chat recording yet; it gets that client attached so the seller profile can open.
rmSync(outReplays, { recursive: true, force: true });
mkdirSync(outReplays, { recursive: true });
const replayDir = path.join(data, "replays");
const files = existsSync(replayDir) ? readdirSync(replayDir).filter((f) => f.endsWith(".json")).sort() : [];
const chat = [];
const scenario = [];
for (const f of files) {
  const raw = read(path.join(replayDir, f));
  // Two shapes: a chat recording {meta, opening, steps, answers, final} (worker L), and a scenario
  // run {run, snapshots} saved by app/runs/replay.py. Both become {saved_at, run, snapshots}.
  if (raw.final && Array.isArray(raw.steps)) {
    const run = { ...raw.final, opening: raw.final.opening ?? raw.opening, mode: raw.final.mode ?? raw.meta?.mode };
    chat.push({ f, r: { saved_at: raw.meta?.recorded_at, source: raw.meta, run, snapshots: raw.steps } });
  } else if (raw.run && Array.isArray(raw.snapshots)) {
    (raw.run.opening ? chat : scenario).push({ f, r: raw });
  }
}
const manifest = [];
const key = (clientId, mode) => `${clientId}|${mode}`;
const have = new Set();
for (const { f, r } of chat) {
  const run = r.run;
  const direction = run.direction ?? "seller";
  const client = run.client ?? (direction === "seller" ? clients.find((c) => c.scenario_id === run.scenario_id) : null);
  // A buyer-first recording has a buyer and no client; anything else needs its client.
  if (!client && !(direction === "buyer" && run.buyer)) continue;
  if (client && direction === "seller") have.add(key(client.id, run.mode));
  manifest.push({
    file: f,
    kind: "chat",
    direction,
    client_id: client?.id ?? null,
    client_name: client?.name ?? null,
    buyer_id: run.buyer?.account_id ?? null,
    buyer_name: run.buyer?.account_name ?? null,
    mode: run.mode,
    opening: run.opening,
    recorded_at: r.saved_at ?? run.created_at,
    // What the rep did after the first report, so the desk can name the recording.
    after: [
      ...((run.what_ifs ?? []).length ? ["a what-if"] : []),
      ...((run.rep_facts ?? []).length ? ["a rep fact"] : []),
      ...((run.outcomes ?? []).length ? ["call outcomes"] : []),
    ],
  });
  write(path.join(outReplays, f), { replay: true, kind: "chat", saved_at: r.saved_at, source: r.source, run, snapshots: r.snapshots });
}
for (const { f, r } of scenario) {
  const client = clients.find((c) => c.scenario_id === r.run.scenario_id);
  if (!client || have.has(key(client.id, "interactive"))) continue;
  have.add(key(client.id, "interactive"));
  const attach = (state) => ({ opening: null, mode: "interactive", assumptions: [], ...state, client });
  manifest.push({ file: f, kind: "scenario", client_id: client.id, client_name: client.name, mode: "interactive", opening: null, recorded_at: r.saved_at ?? r.run.created_at });
  write(path.join(outReplays, f), {
    replay: true,
    kind: "scenario",
    saved_at: r.saved_at,
    source: r.source,
    run: attach(r.run),
    snapshots: r.snapshots.map((s) => ({ ...s, state: attach(s.state) })),
  });
}
write(path.join(outReplays, "index.json"), { synthetic: true, replays: manifest });
console.log(`sync-data: ${manifest.length} replays (${manifest.map((m) => `${m.client_name ?? m.buyer_name} ${m.mode} ${m.kind}`).join(", ")}), eval, buyers, CRM.`);

// The assignment's write-up (docs/WRITEUP.md, at most 400 words), shown as the last section of the reflection
// page. The Docker build has no docs/ folder, so the copy in src/content/ is committed and kept when docs/ is missing.
const writeup = path.resolve(front, "..", "docs", "WRITEUP.md");
if (existsSync(writeup)) {
  writeFileSync(
    path.join(front, "src", "content", "writeup.md"),
    "<!-- Copied from docs/WRITEUP.md by scripts/sync-data.mjs before dev and build. Edit docs/WRITEUP.md, not this copy. -->\n" +
      readFileSync(writeup, "utf8"),
  );
  console.log("sync-data: write-up copied from docs/WRITEUP.md.");
}
