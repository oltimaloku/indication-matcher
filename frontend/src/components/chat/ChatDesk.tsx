"use client";

// The front door: the rep says what the client wants in plain words; the agent finds the client in
// the CRM, reads the terms from their last email, and goes one step at a time (Interactive) or
// straight through (Full auto), ending in a report.
// Two sources, one conversation: the live agent (the default whenever the backend answers its
// health check), or a recording of a real run (no backend, no keys, no spend), which the desk
// falls back to and the rep can switch to.

import { useEffect, useState } from "react";
import Link from "next/link";
import { Badge } from "@/components/ui";
import { PRODUCT_NAME } from "@/lib/product";
import { API_BASE, backendUp, type ApiClient, type ApiRunRow } from "@/lib/api";
import { BUYER_FIRST_OPENING, DEMO_CLIENTS, loadCrm, searchCrm } from "./crm";
import { InProgress } from "./InProgress";
import { LiveConversation, ReplayConversation } from "./Conversation";
import { Composer, MODE_LABEL, RepSays, Say, type Mode } from "./pieces";
import type { ReplayEntry } from "./useRun";
import type { ReportAccepted } from "./Conversation";

export type { ReportAccepted } from "./Conversation";

type Source = "replay" | "live";

export interface ChatDeskProps {
  /**
   * Mounted inside a parent frame (the presentation flow): no site header or footer of its own,
   * just a slim bar with the Replay/Live marker and its switch. Default false: the full page.
   */
  framed?: boolean;
  /** Called once when the rep finalizes a run's report (the end of a run). */
  onReportAccepted?: (r: ReportAccepted) => void;
}

interface Started {
  key: number;
  opening: string;
  mode: Mode;
  source: Source;
  entry?: ReplayEntry;
  notice?: string | null;
  /** Live: reopen this run instead of starting one. */
  resumeId?: string | null;
}

/** The Replay/Live marker and its one switch. */
function SourceSwitch({ source, onSwitch, checking }: { source: Source; onSwitch: () => void; checking: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <Badge tone={source === "live" ? "inverse" : "outline"}>{source === "live" ? "Live" : "Replay"}</Badge>
      <button type="button" onClick={onSwitch} disabled={checking} className="cursor-pointer text-fine-print underline underline-offset-2 disabled:cursor-default disabled:opacity-50">
        {checking ? "Checking the backend…" : source === "live" ? "Switch to replay" : "Switch to live"}
      </button>
    </span>
  );
}

function Header({ source, onSwitch, checking, framed }: { source: Source; onSwitch: () => void; checking: boolean; framed: boolean }) {
  if (framed) {
    return (
      <div className="flex justify-end border-b border-zinc px-5 py-2">
        <SourceSwitch source={source} onSwitch={onSwitch} checking={checking} />
      </div>
    );
  }
  return (
    <header className="sticky top-0 z-20 border-b border-zinc bg-ivory">
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-3 px-5 py-3 md:px-10">
        <div className="flex min-w-0 items-baseline gap-3">
          <Link href="/desk" className="text-[1.25rem] font-semibold tracking-[-0.03em]">
            {PRODUCT_NAME}
          </Link>
          <span className="text-body text-muted-fg">Institutional Markets</span>
        </div>
        <div className="flex items-center gap-4">
          <Link href="/eval" className="text-fine-print text-muted-fg underline underline-offset-2 hover:text-foreground">
            Eval
          </Link>
          <SourceSwitch source={source} onSwitch={onSwitch} checking={checking} />
          <Badge tone="outline">Internal rep tool · Non-advisory</Badge>
        </div>
      </div>
    </header>
  );
}

export function ChatDesk({ framed = false, onReportAccepted }: ChatDeskProps = {}) {
  const [source, setSource] = useState<Source>("replay");
  const [checking, setChecking] = useState(false);
  const [unreachable, setUnreachable] = useState(false);
  const [started, setStarted] = useState<Started | null>(null);
  const [replays, setReplays] = useState<ReplayEntry[]>([]);
  const [clients, setClients] = useState<ApiClient[]>([]);

  useEffect(() => {
    fetch("/replays/index.json")
      .then((r) => r.json())
      .then((d: { replays: ReplayEntry[] }) => setReplays(d.replays))
      .catch(() => undefined);
    loadCrm()
      .then(setClients)
      .catch(() => undefined);
    // Live is the default whenever the backend answers; with no backend the desk stays on the replay.
    let cancelled = false;
    backendUp()
      .then((up) => {
        if (up && !cancelled) setSource("live");
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  async function switchSource() {
    if (source === "live") {
      setSource("replay");
      setStarted(null);
      return;
    }
    setChecking(true);
    const up = await backendUp();
    setChecking(false);
    setUnreachable(!up);
    if (up) {
      setSource("live");
      setStarted(null);
    }
  }

  /** The recording for the client in these words, in this mode if there is one. */
  function replayFor(opening: string, mode: Mode): Started | "missed" | "none" {
    // Before the CRM and the recordings have loaded, nobody can be found: say that, not "not found".
    if (!clients.length || !replays.length) return "none";
    // The recording that starts with exactly these words, then a buyer-first one naming the buyer.
    const t = opening.trim().toLowerCase();
    const exact = replays.find((r) => r.opening?.trim().toLowerCase() === t) ?? replays.find((r) => r.buyer_name && t.includes(r.buyer_name.toLowerCase()));
    if (exact) return { key: Date.now(), opening: exact.opening ?? opening, mode: exact.mode, source: "replay", entry: exact, notice: null };
    const client = searchCrm(clients, opening);
    if (!client) return "missed";
    const mine = replays.filter((r) => r.client_id === client.id && r.direction !== "buyer");
    const entry = mine.find((r) => r.mode === mode) ?? mine[0];
    if (!entry) return "none";
    const notice = entry.mode !== mode ? `There is no ${MODE_LABEL[mode]} recording for ${client.name}, so this is the ${MODE_LABEL[entry.mode]} one.` : null;
    return { key: Date.now(), opening: entry.opening ?? opening, mode: entry.mode, source: "replay", entry, notice };
  }

  function playReplayInstead(s: Started) {
    setSource("replay");
    const r = replayFor(s.opening, s.mode);
    setStarted(typeof r === "string" ? null : r);
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Header source={source} onSwitch={switchSource} checking={checking} framed={framed} />
      {unreachable && source === "replay" ? (
        <p role="status" className="mx-auto w-full max-w-[47.5rem] px-5 pt-4 text-body">
          The live agent isn&apos;t reachable at {API_BASE}, so this stays on the replay.
        </p>
      ) : null}
      <main className="flex min-h-0 flex-1 flex-col tabular">
        {started ? (
          <div className="flex min-h-0 w-full flex-1">
            {started.source === "live" ? (
              <LiveConversation
                key={started.key}
                opening={started.opening}
                mode={started.mode}
                resumeId={started.resumeId}
                onNew={() => setStarted(null)}
                onStart={(o) => setStarted({ key: Date.now(), opening: o, mode: started.mode, source: "live" })}
                onReplay={() => playReplayInstead(started)}
                onReportAccepted={onReportAccepted}
              />
            ) : started.entry ? (
              <ReplayConversation
                key={started.key}
                entry={started.entry}
                opening={started.opening}
                mode={started.mode}
                notice={started.notice}
                onReportAccepted={onReportAccepted}
                onNew={() => setStarted(null)}
                onStart={(o) => {
                  const r = replayFor(o, started.mode);
                  if (typeof r !== "string") setStarted(r);
                }}
              />
            ) : null}
          </div>
        ) : (
          <Start
            source={source}
            replays={replays}
            onResume={(row) => setStarted({ key: Date.now(), opening: "", mode: row.mode, source: "live", resumeId: row.run_id })}
            onPlay={(entry) => setStarted({ key: Date.now(), opening: entry.opening ?? "", mode: entry.mode, source: "replay", entry, notice: null })}
            onStart={(opening, mode) => (source === "live" ? { key: Date.now(), opening, mode, source } : replayFor(opening, mode))}
            onStarted={setStarted}
          />
        )}
      </main>
      {framed ? null : (
        <footer className="border-t border-zinc px-5 py-3 text-center text-fine-print text-muted-fg">
          A candidate&apos;s prototype on synthetic data; not a Clarity product. It suggests buyers to a rep and never sends anything or gives investment advice.
        </footer>
      )}
    </div>
  );
}

function Start({
  source,
  replays,
  onResume,
  onPlay,
  onStart,
  onStarted,
}: {
  source: Source;
  replays: ReplayEntry[];
  onResume: (row: ApiRunRow) => void;
  onPlay: (entry: ReplayEntry) => void;
  onStart: (opening: string, mode: Mode) => Started | "missed" | "none";
  onStarted: (s: Started) => void;
}) {
  const [mode, setMode] = useState<Mode>("interactive");
  const [text, setText] = useState("");
  const [missed, setMissed] = useState<string | null>(null);
  const [noRecording, setNoRecording] = useState(false);

  // Live: the three starting prompts. Replay: one line per recording, so every recording can be played.
  const recordings = source === "replay" ? replays.filter((r) => r.opening) : [];
  const tries = [...DEMO_CLIENTS.map((c) => c.opening), BUYER_FIRST_OPENING];

  function send(value = text) {
    const t = value.trim();
    if (!t) return;
    const r = onStart(t, mode);
    // No recording to play (not loaded yet, or none for that client): keep the words and say so.
    setNoRecording(r === "none");
    if (r === "none") return;
    setText("");
    if (r === "missed") return setMissed(t);
    setMissed(null);
    onStarted(r);
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
    <div className="mx-auto flex min-h-full w-full max-w-[47.5rem] flex-col justify-center gap-5 px-5 py-10">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-h3">Who are we selling for?</h1>
        <p className="text-body text-muted-fg">Tell me about the client and the sale. I&apos;ll find them in the CRM, read the terms and find the buyers.</p>
      </div>
      {missed ? (
        <div className="flex flex-col gap-3" aria-live="polite">
          <RepSays>{missed}</RepSays>
          <Say>
            <p>I couldn&apos;t find that client in the CRM. The demo CRM holds two synthetic clients; which one did you mean?</p>
            <div className="flex flex-wrap gap-2">
              {DEMO_CLIENTS.map((c) => (
                <button
                  key={c.name}
                  type="button"
                  onClick={() => send(c.opening)}
                  className="inline-flex h-8 cursor-pointer items-center rounded-xs border border-zinc px-3 text-fine-print font-medium hover:border-onyx"
                >
                  {c.name} · {c.issuer}
                </button>
              ))}
            </div>
          </Say>
        </div>
      ) : null}
      <Composer value={text} onChange={setText} onSend={() => send()} mode={mode} onMode={setMode} placeholder="e.g. I have a client who wants to sell some OpenAI shares…" big autoFocus />
      {source === "live" ? <InProgress onOpen={onResume} /> : null}
      <div className="flex flex-col gap-1.5">
        <p className="font-mono text-label text-muted-fg uppercase">Try</p>
        {recordings.length
          ? recordings.map((r) => (
              <button
                key={r.file}
                type="button"
                onClick={() => onPlay(r)}
                className="cursor-pointer self-start py-0.5 text-left text-body underline decoration-zinc underline-offset-4 hover:decoration-onyx"
              >
                {r.opening}
                <span className="text-muted-fg no-underline">
                  {" "}
                  · {MODE_LABEL[r.mode]}
                  {r.direction === "buyer" ? ", buyer first" : r.after?.length ? `, then ${r.after.join(", ")}` : ""}
                </span>
              </button>
            ))
          : tries.map((o) => (
              <button
                key={o}
                type="button"
                onClick={() => send(o)}
                className="cursor-pointer self-start py-0.5 text-left text-body underline decoration-zinc underline-offset-4 hover:decoration-onyx"
              >
                {o}
              </button>
            ))}
        <p className="pt-1 text-fine-print text-muted-fg">
          The demo CRM holds two synthetic clients and 30 synthetic buyers.{source === "replay" ? " On the replay, each line plays a recording of a real run." : ""}
        </p>
        {noRecording ? (
          <p role="status" className="text-body">
            The recordings haven&apos;t loaded, so there is nothing to replay yet. Try again in a moment, or switch to live.
          </p>
        ) : null}
      </div>
    </div>
    </div>
  );
}
