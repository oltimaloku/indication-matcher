"use client";

// One run for the chat, from either source, in one shape:
// - live: starts a run from the rep's words, polls GET /api/runs/{id}, posts answers and actions;
// - replay: plays a recorded run (public/replays) on its own timing, with long waits shortened.
//   The rep's answers are the recorded ones; nothing is sent anywhere.
// Both adapt the API run to DeskRun, so the question card, buyer cards and the report read one shape.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { BuyerAction, BuyerProfile, BuyerStatus, Draft, RepQuestion, RunEvent } from "@/lib/types";
import type { AnsweredQuestion, DeskRun, OptionOutcome, QuestionApi, RunFile } from "@/components/run/view";
import { ApiError, getBuyerProfiles, getRun, postAction, postAnswer, postMessage, startChatRun, type AgentMode, type ApiClient, type ApiRun } from "@/lib/api";
import type { CrmClient } from "./crm";

/** The demo rep. The CRM's relationship owner is the same person. */
export const REP = "Jordan Reyes";

/** Actions the rep took in this tab, with the time of the click. */
type Local = Record<string, { action: BuyerAction; at: string }>;
const POLL_MS = 1500;
const RESTING = new Set(["asking", "done", "failed"]);
/** The run takes a message when it is waiting for the rep or done; otherwise the message is held. */
const TAKES_MESSAGES = new Set(["asking", "done"]);

/** A message the rep typed that the run has not shown yet: held while the agent works, then sent. */
export interface Outgoing {
  id: string;
  text: string;
  state: "held" | "sending" | "sent" | "failed";
}

/** The CRM client in the shape the seller profile card takes. */
export function toCrmClient(c: ApiClient): CrmClient {
  return {
    id: c.id,
    name: c.name,
    firstName: c.first_name,
    scenarioId: c.scenario_id,
    issuer: c.issuer,
    about: c.about,
    owner: c.owner === REP ? `${c.owner} (you)` : c.owner,
    alsoWorkedWith: c.also_worked_with,
    prefers: c.prefers,
    kyc: c.kyc,
    lastEmailDate: c.last_email_date,
    sales: c.sales,
    contacts: c.contacts,
    holdings: c.holdings,
    shareTypeHint: c.share_type_hint ?? undefined,
  };
}

/**
 * The run as the chat reads it. The backend sends each buyer's `outcome` as its kind ("passed");
 * the chat wants the latest full record (note, amount, written to the CRM), from `outcomes[]`.
 */
export function normalizeRun(run: ApiRun): ApiRun {
  const outcomes = run.outcomes ?? [];
  if (!outcomes.length && !run.buyers.some((b) => b.outcome)) return run;
  const latest = (id: string) => [...outcomes].reverse().find((o) => o.account_id === id) ?? null;
  return {
    ...run,
    buyers: run.buyers.map((b) => {
      const raw = b.outcome as unknown;
      if (raw && typeof raw === "object") return b;
      const o = latest(b.account_id);
      return { ...b, outcome: raw && o ? { outcome: o.outcome, amount_usd: o.amount_usd, note: o.note, written_to_crm: o.written_to_crm, at: o.at } : null };
    }),
  };
}

/** Code checks carry no model probability; they are certain, so show 1 for a pass and 0 for a fail. */
function withProbabilities(drafts: Record<string, Draft>): Record<string, Draft> {
  return Object.fromEntries(
    Object.entries(drafts).map(([id, d]) => [
      id,
      { ...d, checks: Object.fromEntries(Object.entries(d.checks).map(([k, c]) => [k, { ...c, probability: c.probability ?? (c.pass ? 1 : 0) }])) },
    ]),
  );
}

type Before = Record<string, { status: BuyerStatus; score: number | null } | null>;

/** The API run as DeskRun. Null until the sell indication has been read. */
function deskView(run: ApiRun, profiles: Record<string, BuyerProfile>, before: Before, local: Local): DeskRun | null {
  if (!run.indication) return null;
  const file: RunFile = {
    scenario: { id: run.scenario_id ?? run.run_id, title: run.client ? `${run.client.name} · ${run.client.issuer}` : run.run_id },
    run: { ...run, indication: run.indication, questions: run.questions, events: run.events as RunEvent[] },
    profiles,
  };
  const buyer = (id: string | null) => (id ? run.buyers.find((b) => b.account_id === id) : undefined);
  const answered: AnsweredQuestion[] = run.questions
    .filter((q) => q.answer != null)
    .map((q) => {
      const after = buyer(q.account_id);
      return {
        ...q,
        answer: q.answer as string,
        result: { questionId: q.id, label: q.answer as string, accountId: q.account_id, before: before[q.id] ?? null, after: after ? { status: after.status, score: after.score } : null },
      };
    });
  const actions: Record<string, BuyerAction> = {};
  const actedBy: Record<string, { rep: string; at?: string }> = {};
  run.buyers.forEach((b) => {
    if (b.rep_action) {
      actions[b.account_id] = b.rep_action.action;
      actedBy[b.account_id] = { rep: b.rep_action.rep, at: b.rep_action.at };
    }
  });
  for (const [id, l] of Object.entries(local)) {
    actions[id] = l.action;
    actedBy[id] = actedBy[id]?.at ? actedBy[id] : { rep: REP, at: l.at };
  }
  return {
    file,
    phase: run.status === "done" || run.status === "failed" ? "done" : "playing",
    status: run.status,
    events: run.events as RunEvent[],
    hasIndication: true,
    routed: run.buyers.length > 0,
    buyers: run.buyers,
    questions: run.questions.filter((q) => q.answer == null),
    answered,
    drafts: withProbabilities(run.drafts),
    actions,
    actedBy,
    lastChangedId: answered[answered.length - 1]?.account_id ?? null,
  };
}

function outcomesFor(run: ApiRun, q: RepQuestion): OptionOutcome[] {
  const recorded = run.questions.find((x) => x.id === q.id)?.outcomes;
  return q.options.map((label) => {
    const o = recorded?.find((x) => x.label === label);
    return { label, status: o?.status ?? null, score: o?.score ?? null, reason: o?.reason ?? null };
  });
}

/** What the chat reads from a run, whichever the source. */
export interface RunHandle {
  source: "live" | "replay";
  run: ApiRun | null;
  view: DeskRun | null;
  /** Live: the backend could not be reached or refused. */
  error: string | null;
  posting: boolean;
  answer: (q: { id: string; account_id: string | null }, text: string) => void;
  act: (accountId: string, action: BuyerAction) => void;
  questionApi: QuestionApi | null;
  /** Say something to the agent at any time. Held while it works and sent when the run next stops. */
  say: (text: string) => void;
  /** The rep's messages not yet in the run's own messages. */
  outbox: Outgoing[];
  /** Replay: when the recording was made. */
  recordedAt?: string | null;
  /** Replay: what the rep answered to this question in the recording. */
  recordedAnswer?: (questionId: string) => string | null;
}

async function staticProfiles(): Promise<Record<string, BuyerProfile>> {
  const r = await fetch("/data/buyers.json");
  return ((await r.json()) as { buyers: Record<string, BuyerProfile> }).buyers;
}

// ── Live ───────────────────────────────────────────────────────────────────────

/** Rep messages the run already shows: each outgoing text is matched once against them. */
function echoed(run: ApiRun | null, outbox: Outgoing[]): Set<string> {
  const counts = new Map<string, number>();
  for (const m of run?.messages ?? []) if (m.from === "rep") counts.set(m.text.trim(), (counts.get(m.text.trim()) ?? 0) + 1);
  const gone = new Set<string>();
  for (const o of outbox) {
    if (o.state !== "sent") continue;
    const n = counts.get(o.text) ?? 0;
    if (n > 0) {
      gone.add(o.id);
      counts.set(o.text, n - 1);
    }
  }
  return gone;
}

/**
 * The live run. With `resumeId` it reopens a run the backend already has (the In progress list);
 * otherwise it starts one from the rep's words.
 */
export function useLiveRun(opening: string, mode: AgentMode, resumeId?: string | null): RunHandle {
  const [run, setRun] = useState<ApiRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [profiles, setProfiles] = useState<Record<string, BuyerProfile>>({});
  const [before, setBefore] = useState<Before>({});
  const [local, setLocal] = useState<Local>({});
  const [posting, setPosting] = useState(false);
  const [outbox, setOutbox] = useState<Outgoing[]>([]);
  const runId = useRef<string | null>(resumeId ?? null);
  const timer = useRef<number | null>(null);
  const alive = useRef(true);
  const misses = useRef(0);
  /** Extra polls after a message, in case the run still reads as stopped for a moment. */
  const extra = useRef(0);

  const poll = useCallback(async function tick(): Promise<void> {
    if (!runId.current) return;
    if (timer.current) window.clearTimeout(timer.current);
    try {
      const r = normalizeRun(await getRun(runId.current));
      if (!alive.current) return;
      misses.current = 0;
      setRun(r);
      setError(null);
      if (!RESTING.has(r.status)) {
        extra.current = 0;
        timer.current = window.setTimeout(tick, POLL_MS);
      } else if (extra.current > 0) {
        extra.current -= 1;
        timer.current = window.setTimeout(tick, POLL_MS);
      }
    } catch (e) {
      if (!alive.current) return;
      // The server no longer has this run (e.g. restarted without it): say so once and stop.
      if (e instanceof ApiError && e.status === 404) {
        setError("gone");
        return;
      }
      // Three failed polls in a row: say so and stop, rather than spin.
      misses.current += 1;
      setError(e instanceof Error ? e.message : String(e));
      if (misses.current < 3) timer.current = window.setTimeout(tick, POLL_MS * 2);
    }
  }, []);

  // Start once. A StrictMode double effect in development must not start two runs.
  const started = useRef(false);
  useEffect(() => {
    alive.current = true;
    if (!started.current) {
      started.current = true;
      getBuyerProfiles()
        .catch(staticProfiles)
        .then(setProfiles)
        .catch(() => undefined);
      if (resumeId) {
        poll();
        return () => {
          alive.current = false;
          if (timer.current) window.clearTimeout(timer.current);
        };
      }
      startChatRun(opening, mode)
        .then((r) => {
          runId.current = r.run_id;
          poll();
        })
        .catch((e) => setError(e instanceof Error ? e.message : String(e)));
    } else if (runId.current) {
      poll();
    }
    return () => {
      alive.current = false;
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [opening, mode, poll, resumeId]);

  const say = useCallback((text: string) => {
    const t = text.trim();
    if (t) setOutbox((o) => [...o, { id: `out-${Date.now()}-${o.length}`, text: t, state: "held" }]);
  }, []);

  // Send the oldest held message as soon as the run takes messages. "busy" keeps it held.
  const status = run?.status ?? null;
  const next = outbox.find((o) => o.state === "held");
  const sending = outbox.some((o) => o.state === "sending");
  useEffect(() => {
    if (!next || sending || !runId.current || !status || !TAKES_MESSAGES.has(status)) return;
    const id = next.id;
    setOutbox((o) => o.map((x) => (x.id === id ? { ...x, state: "sending" } : x)));
    postMessage(runId.current, next.text, REP)
      .then(() => {
        setOutbox((o) => o.map((x) => (x.id === id ? { ...x, state: "sent" } : x)));
        extra.current = 4;
        return poll();
      })
      .catch((e) => {
        // Busy: the agent started working again; hold the message, and the poll brings the next stop.
        if (e instanceof ApiError && e.status === 409) {
          setOutbox((o) => o.map((x) => (x.id === id ? { ...x, state: "held" } : x)));
          extra.current = 0;
          return poll();
        }
        // Anything else: keep the words on screen, marked as not sent. Never retried in a loop.
        setOutbox((o) => o.map((x) => (x.id === id ? { ...x, state: "failed" } : x)));
      });
  }, [next, sending, status, poll]);

  // Drop sent messages once the run shows them.
  const shown = useMemo(() => echoed(run, outbox), [run, outbox]);
  const visibleOutbox = useMemo(() => outbox.filter((o) => !shown.has(o.id)), [outbox, shown]);

  const answer = useCallback(
    async (q: { id: string; account_id: string | null }, text: string) => {
      if (!runId.current || !run) return;
      const b = q.account_id ? run.buyers.find((x) => x.account_id === q.account_id) : undefined;
      setBefore((m) => ({ ...m, [q.id]: b ? { status: b.status, score: b.score } : null }));
      setPosting(true);
      try {
        await postAnswer(runId.current, q.id, text, REP);
        if (timer.current) window.clearTimeout(timer.current);
        await poll();
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setPosting(false);
      }
    },
    [run, poll],
  );

  const act = useCallback(async (accountId: string, action: BuyerAction) => {
    if (!runId.current) return;
    setLocal((a) => ({ ...a, [accountId]: { action, at: new Date().toISOString() } }));
    try {
      await postAction(runId.current, accountId, action, REP);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setLocal((a) => {
        const next = { ...a };
        delete next[accountId];
        return next;
      });
    }
  }, []);

  const view = useMemo(() => (run ? deskView(run, profiles, before, local) : null), [run, profiles, before, local]);
  const questionApi = useMemo<QuestionApi | null>(() => {
    if (!view || !run) return null;
    return { view, answer: (q, label) => void answer(q, label), outcomes: (q) => outcomesFor(run, q) };
  }, [view, run, answer]);

  return { source: "live", run, view, error, posting, answer: (q, t) => void answer(q, t), act: (id, a) => void act(id, a), questionApi, say, outbox: visibleOutbox };
}

// ── Replay ─────────────────────────────────────────────────────────────────────

export interface ReplayEntry {
  file: string;
  kind: "chat" | "scenario";
  client_id: string | null;
  client_name: string | null;
  mode: AgentMode;
  opening: string | null;
  recorded_at: string | null;
  /** Buyer-first recordings: the buyer the rep started from. */
  direction?: "seller" | "buyer";
  buyer_id?: string | null;
  buyer_name?: string | null;
  /** What the rep did after the first report in this recording ("a what-if", "a rep fact", "call outcomes"). */
  after?: string[];
}

interface ReplayFile {
  saved_at?: string;
  run: ApiRun;
  snapshots: { t: number; status: string; state: ApiRun }[];
}

/** Longest pause between two steps while playing, and how long a question stays up before the recorded answer. */
const MAX_GAP_S = 1.4;
const HOLD_S = 3.2;

/** Recorded seconds → playback seconds: long waits (the model thinking, the rep reading) are shortened. */
function timeline(file: ReplayFile) {
  const asks = new Set(file.snapshots.filter((s) => s.status === "asking").map((s) => s.t));
  const points = [...new Set([0, ...file.snapshots.map((s) => s.t), ...file.run.events.map((e) => e.t ?? 0), ...(file.run.messages ?? []).map((m) => m.t ?? 0)])].sort((a, b) => a - b);
  const at = new Map<number, number>();
  let c = 0;
  points.forEach((p, i) => {
    if (i > 0) {
      const prev = points[i - 1];
      c += asks.has(prev) ? HOLD_S : Math.min(p - prev, MAX_GAP_S);
    }
    at.set(p, c);
  });
  return { at: (t: number) => at.get(t) ?? 0, end: c };
}

export function useReplayRun(entry: ReplayEntry): RunHandle {
  const [file, setFile] = useState<ReplayFile | null>(null);
  const [profiles, setProfiles] = useState<Record<string, BuyerProfile>>({});
  const [clock, setClock] = useState(0);
  const [local, setLocal] = useState<Local>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([fetch(`/replays/${entry.file}`).then((r) => r.json() as Promise<ReplayFile>), staticProfiles()])
      .then(([f, p]) => {
        if (!alive) return;
        setFile(f);
        setProfiles(p);
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [entry.file]);

  const tl = useMemo(() => (file ? timeline(file) : null), [file]);

  // The clock runs in tenths of a second until the end of the recording.
  useEffect(() => {
    if (!tl) return;
    const started = performance.now();
    const id = window.setInterval(() => {
      const c = (performance.now() - started) / 1000;
      setClock(c);
      if (c > tl.end + 0.5) window.clearInterval(id);
    }, 100);
    return () => window.clearInterval(id);
  }, [tl]);

  const run = useMemo<ApiRun | null>(() => {
    if (!file || !tl) return null;
    const snaps = file.snapshots.filter((s) => tl.at(s.t) <= clock);
    const latest = clock >= tl.end ? file.run : snaps[snaps.length - 1]?.state;
    const events = file.run.events.filter((e) => tl.at(e.t ?? 0) <= clock);
    if (!latest) return { ...file.run, status: "reading", indication: null, buyers: [], questions: [], drafts: {}, assumptions: [], summary: null, events, messages: [], what_ifs: [], rep_facts: [], outcomes: [], indications: [] };
    // Snapshots carry no events, and may carry no messages: keep the ones whose time has come.
    const shownAt = (iso: string) => events.length === 0 || iso <= (events[events.length - 1]?.at ?? "");
    const allMessages = file.run.messages ?? [];
    const messages = clock >= tl.end ? allMessages : allMessages.filter((m) => (m.t != null ? tl.at(m.t) <= clock : shownAt(m.at)));
    return normalizeRun({ ...latest, events: clock >= tl.end ? file.run.events : events, messages });
  }, [file, tl, clock]);

  // Before/after for each answer: the state at the asking snapshot, and the final run.
  const before = useMemo<Before>(() => {
    if (!file) return {};
    const out: Before = {};
    for (const q of file.run.questions) {
      const ask = file.snapshots.find((s) => s.status === "asking" && s.state.questions.some((x) => x.id === q.id && x.answer == null));
      const b = q.account_id ? ask?.state.buyers.find((x) => x.account_id === q.account_id) : undefined;
      out[q.id] = b ? { status: b.status, score: b.score } : null;
    }
    return out;
  }, [file]);

  const view = useMemo(() => (run ? deskView(run, profiles, before, local) : null), [run, profiles, before, local]);
  const questionApi = useMemo<QuestionApi | null>(() => {
    if (!view || !run || !file) return null;
    return {
      view,
      answer: () => undefined,
      outcomes: (q) => outcomesFor(run, q),
      recorded: (q) => {
        const a = file.run.questions.find((x) => x.id === q.id)?.answer ?? null;
        return a && q.options.includes(a) ? a : null;
      },
    };
  }, [view, run, file]);

  return {
    source: "replay",
    run,
    view,
    error,
    posting: false,
    answer: () => undefined,
    act: (id, a) => setLocal((m) => ({ ...m, [id]: { action: a, at: new Date().toISOString() } })),
    questionApi,
    say: () => undefined,
    outbox: [],
    recordedAt: file?.saved_at ?? entry.recorded_at,
    recordedAnswer: (id) => file?.run.questions.find((x) => x.id === id)?.answer ?? null,
  };
}
