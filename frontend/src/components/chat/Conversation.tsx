"use client";

// The conversation, built from the run's state: the live agent's (GET /api/runs/{id}) or a recorded
// run's. The agent's own messages are the main layer; the work lines, questions and pills sit
// between them in the order the run's events happened. A replay shows the recorded answers as chosen.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button, withTerms } from "@/components/ui";
import { formatUsdCompact } from "@/lib/format";
import type { ApiAssumption, ApiRun } from "@/lib/api";
import type { Buyer, BuyerAction } from "@/lib/types";
import { DEMO_CLIENTS } from "./crm";
import { Inspector, type RepLine } from "@/components/run/Inspector";
import { StatusBadge } from "@/components/run/marks";
import { QuestionCard } from "@/components/run/QuestionCard";
import { BuyersCard, IndicationCard } from "./cards";
import {
  Answered,
  AskCard,
  AssumptionsCard,
  Composer,
  DraftView,
  MODE_LABEL,
  Pills,
  RepSays,
  Say,
  SellerProfile,
  WorkLines,
  type Assumption,
  type Mode,
  type PillSpec,
} from "./pieces";
import { Report } from "./Report";
import { ArtifactPanel, ArtifactsSidebar, type ArtifactItem } from "./artifacts";
import { RulesCard } from "./RulesCard";
import { BuyerCard, BuyerReport, MatchesCard, rankedMatches } from "./buyerFirst";
import { BUYER_FIRST_OPENING } from "./crm";
import { toCrmClient, useLiveRun, useReplayRun, type ReplayEntry, type RunHandle } from "./useRun";
import { threadItems } from "./thread";
import { Chips, OutcomeNote, OutgoingNote, RepFactNote, WhatIfCard, outcomeWord, suggestions, whatIfLine } from "./talk";

const WORKING: Record<string, string> = {
  reading: "Working",
  judging: "Clef-flash is answering 6 questions about each buyer",
  ruling: "Code is applying the rules",
  drafting: "Claude is writing the drafts. Clef checks each one",
};

/** The agent's text: paragraphs on blank lines, **bold** kept, list dashes dropped. */
function AgentWords({ text, seen }: { text: string; seen?: Set<string> }) {
  return <Say>{paragraphs(text, seen)}</Say>;
}

function paragraphs(text: string, seen: Set<string> | string[] = ["sell", "buy", "pps"]) {
  const paras = text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  return (
    <>
      {paras.map((p, i) => (
        <p key={i}>
          {p
            .replace(/^[-*] /gm, "")
            .split(/(\*\*[^*]+\*\*)/)
            .map((part, j) =>
              part.startsWith("**") && part.endsWith("**") ? (
                <strong key={j} className="font-semibold">
                  {part.slice(2, -2)}
                </strong>
              ) : (
                <span key={j}>{withTerms(part, seen)}</span>
              ),
            )}
        </p>
      ))}
    </>
  );
}

function assumptionView(a: ApiAssumption, settled: Record<string, string>): Assumption {
  const title: ReactNode =
    a.kind === "buyer" ? (
      <>
        {a.account_name} stays {a.status ? <StatusBadge status={a.status} short /> : null}
        {a.score != null ? <span className="font-mono text-label tabular">score {a.score.toFixed(0)}</span> : null}
      </>
    ) : (
      a.default
    );
  const why =
    a.why ||
    (a.kind === "indication" && a.confidence != null ? `Read as ${String(a.value)}, confidence ${a.confidence.toFixed(2)}.` : a.default);
  return { id: a.id, title, why: a.kind === "buyer" && a.quote ? `${why} The notes say: “${a.quote}”` : why, asked: a.would_have_asked, state: settled[a.id] ? "confirmed" : "open", result: settled[a.id] };
}

interface ConversationProps {
  opening: string;
  mode: Mode;
  onNew: () => void;
  /** Start a run from these words (the not-found answer offers the two demo clients). */
  onStart: (opening: string) => void;
  /** Offer the recording when the live agent can't finish. */
  onReplay?: () => void;
  /** One line under the replay banner, e.g. which recording is playing instead. */
  notice?: string | null;
  /** Called once when the rep finalizes the report. */
  onReportAccepted?: (r: ReportAccepted) => void;
}

/** What a finalized run hands to a parent frame. */
export interface ReportAccepted {
  source: "live" | "replay";
  mode: Mode;
  runId: string | null;
  client: { id: string; name: string } | null;
  issuer: string | null;
  /** Buyers to call, and buyers left for a human look. */
  suggested: number;
  needsLook: number;
  approved: number;
}

export function LiveConversation(props: ConversationProps & { mode: Mode; resumeId?: string | null }) {
  const live = useLiveRun(props.opening, props.mode, props.resumeId);
  return <Conversation {...props} live={live} />;
}

export function ReplayConversation(props: ConversationProps & { entry: ReplayEntry }) {
  const live = useReplayRun(props.entry);
  return <Conversation {...props} live={live} />;
}

/** The agent searched the CRM and found nobody: an ordinary answer, not a failure. */
function notFound(run: ApiRun | null): boolean {
  if (!run || run.client) return false;
  return (run.status === "failed" || run.status === "done") && run.events.some((e) => /no client found/i.test(e.text));
}

function Conversation({ opening, mode, onNew, onStart, onReplay, notice, onReportAccepted, live }: ConversationProps & { live: RunHandle }) {
  const { run, view, questionApi } = live;
  const replay = live.source === "replay";
  const recordedAnswer = (q: { id: string }) => live.recordedAnswer?.(q.id) ?? null;
  const [text, setText] = useState("");
  const [changing, setChanging] = useState<string | null>(null);
  const [asides, setAsides] = useState<{ rep: string; agent: string }[]>([]);
  const composerRef = useRef<HTMLDivElement>(null);
  const [settled, setSettled] = useState<Record<string, string>>({});
  const [finalized, setFinalized] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [openBuyer, setOpenBuyer] = useState<string | null>(null);
  const [panelId, setPanelId] = useState<string | null>(null);
  const togglePanel = (id: string) => setPanelId((cur) => (cur === id ? null : id));
  const bottom = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  // The report opens at its top.
  useEffect(() => {
    if (showReport) scroller.current?.scrollTo({ top: 0 });
  }, [showReport]);

  const items = run ? threadItems(run) : [];
  const client = run?.client ? toCrmClient(run.client) : null;
  const status = run?.status ?? null;
  const missed = notFound(run);
  const done = status === "done" && !missed;
  const buyerRun = run?.direction === "buyer";
  const said = opening || run?.opening || "";
  // After the run was reopened, its first summary is out of date: the agent's latest words stand in for it.
  const lastSaid = [...(run?.events ?? [])].reverse().find((e) => e.step === "agent" && !e.text.startsWith("System Two ("))?.text ?? null;
  const summaryNow = run?.reopened ? lastSaid : (run?.summary ?? null);
  const failed = status === "failed" && !missed;
  const asking = status === "asking";
  const assumptions = (run?.assumptions ?? []).map((a) => assumptionView(a, settled));

  const itemCount = items.length + asides.length + live.outbox.length + (run?.events.length ?? 0) + (done ? 1 : 0);
  useEffect(() => {
    if (!showReport) bottom.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [itemCount, showReport]);

  const act = (id: string, a: BuyerAction) => live.act(id, a);

  function aside(rep: string, agent: string) {
    setAsides((a) => [...a, { rep, agent }]);
  }

  function setMode(m: Mode) {
    if (m !== mode) aside(`Switch to ${MODE_LABEL[m]}`, `The mode is set when a run starts. This run stays ${MODE_LABEL[mode]}; start a new client to use ${MODE_LABEL[m]}.`);
  }

  /** The rep can speak at any time: an answer to the terms change, or a message the agent reads when it next stops. */
  function sendReply(value = text) {
    const t = value.trim();
    if (!t || !run || replay) return;
    setText("");
    setShowReport(false);
    const open = run.questions.filter((q) => q.answer == null);
    if (asking && changing) {
      const q = open.find((x) => x.id === changing);
      setChanging(null);
      if (q) return live.answer(q, t);
    }
    live.say(t);
  }

  const composer = (
    <div ref={composerRef} className="sticky bottom-0 z-10 mt-auto flex flex-col gap-2 bg-ivory pt-2 pb-4">
      {done && run && !replay && !showReport && !live.outbox.length ? (
        <Chips
          items={suggestions(run)}
          onPick={(t) => {
            setText(t);
            composerRef.current?.querySelector("textarea")?.focus();
          }}
        />
      ) : null}
      <Composer
        value={text}
        onChange={setText}
        onSend={() => sendReply()}
        mode={mode}
        onMode={(m) => setMode(m)}
        disabled={replay || failed}
        autoFocus={changing != null}
        placeholder={
          replay
            ? "A recording: read-only"
            : failed
              ? "This run stopped. Start again above."
            : missed
              ? "Or give me another client, issuer or buyer…"
              : changing
              ? `What has ${client?.firstName ?? "the client"} changed?`
              : asking
                ? "Answer above, or tell me in your own words…"
                : done
                  ? "Ask a what-if, challenge a result, or tell me how a call went…"
                  : "Tell me anything; I'll read it when I stop…"
        }
      />
    </div>
  );

  // ── The thread ──────────────────────────────────────────────────────────────
  const thread: ReactNode[] = [];
  const add = (key: string, node: ReactNode, tight = false) =>
    thread.push(
      <div key={key} className={tight ? "-mt-2 flex flex-col" : "flex flex-col"}>
        {node}
      </div>,
    );
  const specs: Record<string, PillSpec> = {};
  const pills = (list: PillSpec[]) => {
    list.forEach((p) => (specs[p.id] = p));
    return <Pills pills={list} active={panelId} onOpen={togglePanel} />;
  };
  const first = client?.firstName ?? "the client";
  const ind = run?.indication ?? null;
  const name = (id: string | null) => run?.buyers.find((b) => b.account_id === id)?.account_name ?? "General";

  const rulesSpec = (): PillSpec => ({
    id: "rules",
    icon: "doc",
    label: "The rules",
    meta: "as applied",
    title: "The rules",
    subtitle: "What code decides, with the real numbers, and what the rules did in this run",
    content: <RulesCard run={{ buyers: run?.buyers ?? [], direction: buyerRun ? "buyer" : "seller" }} />,
  });
  const pillFor = (id: string): PillSpec[] => {
    if (id === "buyer" && run?.buyer) {
      const b = run.buyer;
      return [{ id, icon: "person", label: b.account_name, meta: "profile", title: b.account_name, subtitle: `Buyer · ${b.account_id} · synthetic`, content: <BuyerCard buyer={b} profile={view?.file.profiles[b.account_id]} /> }];
    }
    if (id === "matches" && run?.indications?.length) {
      const n = (st: string) => run.indications!.filter((m) => m.status === st).length;
      const meta = `${n("suggested")} to show${n("needs_look") ? ` · ${n("needs_look")} to check` : ""}`;
      return [{ id, icon: "doc", label: "Sell indications", meta, title: "Open sell indications", subtitle: `${run.indications.length} checked for ${run.buyer?.account_name ?? "the buyer"} · ${meta}`, content: <MatchesCard run={run} /> }, rulesSpec()];
    }
    if (id.startsWith("whatif-")) {
      const w = run?.what_ifs?.find((x) => `whatif-${x.id}` === id);
      return w ? [{ id, icon: "doc", label: "What if", meta: whatIfLine(w), title: "What if", subtitle: "Not the real terms. The sell indication did not change.", content: <WhatIfCard w={w} /> }] : [];
    }
    if (id.startsWith("buyers@")) return pillFor("buyers").filter((p) => p.id === "buyers").map((p) => ({ ...p, id, label: "Buyers, now" }));
    if (id === "client" && client && run?.client) {
      return [
        { id: "seller", icon: "person", label: client.name, meta: "profile", title: client.name, subtitle: `Seller · ${client.id} · synthetic`, content: <SellerProfile c={client} /> },
        {
          id: "email",
          icon: "mail",
          label: `Email, ${client.lastEmailDate}`,
          title: `${first}'s email`,
          subtitle: `${client.lastEmailDate} · from ${client.name}`,
          content: (
            <div className="p-5">
              <blockquote className="border-l-2 border-onyx bg-parchment px-4 py-3 text-body leading-6">{run.client.last_email.text}</blockquote>
              <p className="mt-2 text-fine-print text-muted-fg">Synthetic email, as read for this run.</p>
            </div>
          ),
        },
      ];
    }
    if (id === "ind" && ind) {
      return [{ id: "ind", icon: "doc", label: "Sell indication", meta: `${Object.entries(ind).filter(([k, v]) => v && typeof v === "object" && "confidence" in v && !["requires_qualified_purchaser", "excluded_account_ids"].includes(k)).length} fields`, title: "Sell indication", subtitle: `Read from ${first}'s ${client?.lastEmailDate ?? ""} email`, content: <IndicationCard indication={ind} bare /> }];
    }
    if (id === "buyers" && view && run) {
      const n = (s: string) => run.buyers.filter((b) => b.status === s && b.outcome?.outcome !== "passed").length;
      const meta = `${n("suggested")} to call${n("needs_look") ? ` · ${n("needs_look")} to check` : ""}`;
      return [
        {
          id: "buyers",
          icon: "users",
          label: "Buyers",
          meta,
          title: "Buyers",
          subtitle: `${run.buyers.length} checked · ${meta}${view.answered.some((q) => q.account_id) ? " · updated after your answers" : ""}`,
          content: (
            <BuyersCard
              buyers={run.buyers}
              indication={view.file.run.indication}
              ticket={(b) => {
                const p = view.file.profiles[b.account_id];
                return p ? `${formatUsdCompact(p.ticket_min_usd)}–${formatUsdCompact(p.ticket_max_usd).replace("$", "")}` : "—";
              }}
              changedId={view.lastChangedId}
              openId={openBuyer}
              onOpen={(bid) => setOpenBuyer((cur) => (cur === bid ? null : bid))}
            >
              {(() => {
                const b = openBuyer && view.file.profiles[openBuyer] ? run.buyers.find((x) => x.account_id === openBuyer) : undefined;
                return b ? (
                  <div className="p-3">
                    <Inspector run={{ ...view, drafts: done ? view.drafts : {} }} buyer={b} repLines={repLinesFor(run, b.account_id)} runId={run.run_id} />
                  </div>
                ) : null;
              })()}
            </BuyersCard>
          ),
        },
        rulesSpec(),
      ];
    }
    return [];
  };

  // Each term is explained where it first appears in the thread.
  const seen = new Set<string>();
  if (said) add("opening", <RepSays note={MODE_LABEL[mode]}>{said}</RepSays>);

  items.forEach((it, i) => {
    if (it.kind === "work") add(`w-${i}`, <WorkLines lines={it.lines} working={null} seen={seen} />, true);
    else if (it.kind === "say") add(`s-${i}`, <AgentWords text={it.text} seen={seen} />);
    else if (it.kind === "rep") add(`r-${i}`, <RepSays note={replay ? "recorded" : undefined}>{it.text}</RepSays>);
    else if (it.kind === "fact") {
      const b = run?.buyers.find((x) => x.account_id === it.fact.account_id);
      add(`f-${it.fact.id}`, <RepFactNote fact={it.fact} now={b ? { status: b.status, score: b.score } : null} />);
    } else if (it.kind === "outcome") add(`o-${it.outcome.id}`, <OutcomeNote o={it.outcome} />);
    else if (it.kind === "pills") {
      const list = it.ids.flatMap(pillFor);
      if (list.length) add(`p-${i}`, pills(list), true);
    } else {
      const q = it.q;
      if (q.answer != null) {
        add(`qa-${q.id}`, <Answered question={q.text} answer={q.answer} recorded={replay} />);
      } else if (q.kind === "terms") {
        const [yes, changed] = q.options;
        add(
          `q-${q.id}`,
          <AskCard
            kind="sell indication"
            question={q.text}
            options={[{ label: yes }, { label: changed, hint: replay ? undefined : "tell me what, in the box below" }]}
            onPick={(label) => (label === yes ? live.answer(q, label) : setChanging(q.id))}
            recorded={replay ? recordedAnswer(q) : undefined}
            footer={replay ? undefined : changing === q.id ? "Tell me what changed in the box below." : "I won't look for buyers until you answer."}
          >
            {ind ? (
              <div className="rounded-xs bg-parchment">
                <p className="px-4 pt-3 font-mono text-label text-muted-fg uppercase">The terms in the email</p>
                <IndicationCard indication={ind} bare />
              </div>
            ) : null}
          </AskCard>,
        );
      } else if (q.kind === "indication" || !q.account_id || !questionApi) {
        add(
          `q-${q.id}`,
          <AskCard
            kind={buyerRun && run?.buyer ? run.buyer.account_name : "sell indication"}
            question={q.text}
            options={q.options.map((label) => ({ label }))}
            onPick={(label) => live.answer(q, label)}
            recorded={replay ? recordedAnswer(q) : undefined}
            footer={replay ? undefined : buyerRun ? "I'll finish the drafts after you answer." : "I won't check buyers until you answer."}
          />,
        );
      } else {
        add(
          `q-${q.id}`,
          <div className="rounded-xs border border-onyx bg-background p-4">
            <QuestionCard question={q} api={questionApi} buyerName={name(q.account_id)} />
            {replay ? null : <p className="mt-3 text-fine-print text-muted-fg">I&apos;ll draft the introductions after you answer.</p>}
          </div>,
        );
      }
    }
  });

  if (status && !["asking", "done", "failed"].includes(status)) {
    add("working", <WorkLines lines={[]} working={live.posting ? "Sending your answer" : (WORKING[status] ?? "Working")} />, true);
  }
  if (!run && !live.error) add("starting", <WorkLines lines={[]} working={replay ? "Loading the recording" : "Searching the CRM"} />, true);
  if (live.error && (!run || (run.status !== "done" && run.status !== "failed"))) {
    add(
      "err",
      <Say>
        <p>{replay ? "The recording didn't load." : live.error === "gone" ? "The server no longer has this run, so I can't carry on with it. Nothing was sent." : "I can't reach the live agent right now."}</p>
        <div className="flex flex-wrap gap-2">
          {!replay && said ? (
            <Button variant="secondary" onClick={() => onStart(said)}>
              Start again
            </Button>
          ) : null}
          {onReplay ? <ReplayOffer onReplay={onReplay} /> : null}
        </div>
      </Say>,
    );
  }
  if (missed) {
    add(
      "missed",
      <Say>
        <p>I couldn&apos;t find that client or buyer in the CRM. The demo CRM holds two synthetic clients and 30 synthetic buyers; start from one of these?</p>
        <div className="flex flex-wrap gap-2">
          {DEMO_CLIENTS.map((c) => (
            <Button key={c.name} variant="secondary" onClick={() => onStart(c.opening)}>
              {c.name} · {c.issuer}
            </Button>
          ))}
          <Button variant="secondary" onClick={() => onStart(BUYER_FIRST_OPENING)}>
            Halvard Peak · buyer first
          </Button>
        </div>
      </Say>,
    );
  } else if (failed) {
    add(
      "failed",
      <Say>
        <p>{plainFailure(run?.failure?.reason)}</p>
        {said || client ? (
          <p>
            {said ? "Start again with the same words" : "Start again"}
            {onReplay && client ? ", or play the recording of this client" : ""}. The audit log keeps what happened.
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {said ? (
            <Button variant="secondary" onClick={() => onStart(said)}>
              Start again
            </Button>
          ) : (
            <Button variant="secondary" onClick={onNew}>
              New client
            </Button>
          )}
          {onReplay && client ? (
            <Button variant="ghost" onClick={onReplay}>
              Play the recording instead
            </Button>
          ) : null}
        </div>
      </Say>,
    );
  }

  if (done && run && buyerRun) {
    const ids = rankedMatches(run).filter((m) => run.drafts[m.indication_id]);
    const shown = run.indications?.filter((m) => m.status === "suggested").length ?? 0;
    if (ids.length) {
      add(
        "pills-drafts",
        pills(
          ids.map((m) => ({
            id: `draft-${m.indication_id}`,
            icon: "draft" as const,
            label: `${m.issuer} · ${m.indication_id}`,
            meta: m.status === "needs_look" ? "needs a look" : "draft",
            title: `To ${run.buyer?.account_name ?? "the buyer"}: ${m.issuer}`,
            subtitle: "One anonymous sell indication",
            content: (
              // The backend takes actions on buyers only, so a buyer-first draft has none yet.
              <DraftView buyer={{ account_id: m.indication_id, status: m.status } as Buyer} draft={run.drafts[m.indication_id]} />
            ),
          })),
        ),
        true,
      );
    }
    add(
      "wrap",
      <Say>
        {run.summary && !run.reopened ? paragraphs(run.summary) : null}
        <p>
          {shown} sell indication{shown === 1 ? "" : "s"} to show {run.buyer?.account_name ?? "the buyer"}. I wrote {ids.length} introduction{ids.length === 1 ? "" : "s"}. Open one to read it.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            arrow
            onClick={() => {
              setShowReport(true);
              if (finalized) return;
              setFinalized(true);
              onReportAccepted?.({ source: live.source, mode, runId: run.run_id ?? null, client: null, issuer: null, suggested: shown, needsLook: run.indications?.filter((m) => m.status === "needs_look").length ?? 0, approved: 0 });
            }}
          >
            {finalized ? "Open the report" : "Finalize report"}
          </Button>
        </div>
      </Say>,
    );
  } else if (done && view && run) {
    // A buyer who passed on the call keeps their draft in the record, but is not counted or offered.
    const ids = run.buyers.filter((b) => run.drafts[b.account_id] && b.outcome?.outcome !== "passed").map((b) => b.account_id);
    const toCall = run.buyers.filter((b) => b.status === "suggested" && b.outcome?.outcome !== "passed").length;
    const failing = ids.filter((id) => !run.drafts[id].checks_pass).length;
    const approved = ids.filter((id) => view.actions[id] === "approve").length;
    add(
      "drafted",
      <Say>
        <p>
          I wrote an introduction for each of the {ids.length}.{" "}
          {failing ? `${failing} still fail a check, marked on the draft.` : "Each one passed the checks for advice, projections and seller identity."} Open one to read it and approve it.
        </p>
      </Say>,
    );
    add(
      "pills-drafts",
      pills(
        ids.map((id) => {
          const b = run.buyers.find((x) => x.account_id === id)!;
          const a = view.actions[id];
          const contact = view.file.profiles[id]?.contact;
          return {
            id: `draft-${id}`,
            icon: "draft" as const,
            label: b.account_name,
            meta: b.outcome?.outcome === "passed" ? "passed" : a === "approve" ? "✓ approved" : a === "flag" ? "flagged" : a === "dismiss" ? "dismissed" : "not reviewed yet",
            title: `Introduction to ${b.account_name}`,
            subtitle: contact ? `To ${contact.name}, ${contact.title}` : undefined,
            content: <DraftView buyer={b} draft={view.drafts[id]} action={a} actedBy={view.actedBy[id]} onAction={act} saved={!replay} />,
          };
        }),
      ),
      true,
    );
    if (assumptions.length) {
      add(
        "assumptions",
        <AssumptionsCard
          items={assumptions}
          onConfirm={(id) => setSettled((s) => ({ ...s, [id]: "You confirmed the default." }))}
        />,
      );
    }
    const openA = assumptions.filter((a) => a.state === "open").length;
    add(
      "wrap",
      <Say>
        {run.summary && !run.reopened ? paragraphs(run.summary) : null}
        <p>
          {toCall} buyers to call. You approved {approved} of {ids.length} drafts. To approve one, open it, read it and click Approve draft.
          {openA ? ` ${openA} assumption${openA === 1 ? "" : "s"} still to check above.` : ""}
        </p>
        {finalized ? (
          <p className="text-muted-fg">You finalized the report. Tell me more and I will update it.</p>
        ) : (
          <>
            <p>Finalize the report? The report keeps the result, your answers{assumptions.length ? ", the assumptions" : ""} and your approvals. You can talk to me after that, and the report will update.</p>
            <div className="flex flex-wrap gap-2">
              <Button
                arrow
                onClick={() => {
                  setShowReport(true);
                  if (finalized) return;
                  setFinalized(true);
                  onReportAccepted?.({
                    source: live.source,
                    mode,
                    runId: run.run_id ?? null,
                    client: run.client ? { id: run.client.id, name: run.client.name } : null,
                    issuer: ind?.issuer.value ?? null,
                    suggested: toCall,
                    needsLook: run.buyers.filter((b) => b.status === "needs_look").length,
                    approved,
                  });
                }}
              >
                Finalize report
              </Button>
            </div>
          </>
        )}
      </Say>,
    );
  }

  asides.forEach((a, i) => {
    add(`ar-${i}`, <RepSays>{a.rep}</RepSays>);
    add(`aa-${i}`, <Say><p>{a.agent}</p></Say>);
  });
  live.outbox.forEach((o) => {
    add(
      `out-${o.id}`,
      <div className="flex flex-col items-end gap-1.5 self-end">
        <RepSays>{o.text}</RepSays>
        <OutgoingNote o={o} failed={failed} />
      </div>,
    );
  });

  const label = missed
      ? "Waiting for you"
      : done
        ? finalized
          ? "Finalized"
          : "Ready to finalize"
        : status === "failed" || (live.error && !run)
          ? "Stopped"
          : asking
            ? replay
              ? "Rep answering"
              : "Waiting for your answer"
            : "Working";
  const reportView =
    showReport && buyerRun && run ? (
      <div className="mx-auto flex w-full max-w-[65rem] flex-col px-5 pt-8">
        <BuyerReport run={{ ...run, summary: summaryNow }} live={!replay} onBack={() => setShowReport(false)} finalized={finalized} />
        {replay ? null : composer}
      </div>
    ) : showReport && view ? (
      <div className="mx-auto flex w-full max-w-[65rem] flex-col px-5 pt-8">
        <Report run={view} onBack={() => setShowReport(false)} seller={client ?? undefined} assumptions={assumptions} live={!replay} summary={summaryNow} finalized={finalized} />
        {replay ? null : composer}
      </div>
    ) : null;

  // The artifacts list: every pill's card once, in the order the run made it. The buyers' pills
  // after each re-run open the same list, so they share one entry.
  const artifacts: ArtifactItem[] = [];
  for (const spec of Object.values(specs)) {
    if (spec.id.startsWith("buyers@")) {
      if (!artifacts.some((x) => x.id === "buyers")) artifacts.push({ id: "buyers", spec: { ...spec, label: "Buyers" } });
      continue;
    }
    if (spec.id === "buyers") {
      const at = artifacts.findIndex((x) => x.id === "buyers");
      if (at >= 0) artifacts[at] = { id: "buyers", spec };
      else artifacts.push({ id: "buyers", spec });
      continue;
    }
    artifacts.push({ id: spec.id, spec });
  }
  if (done && (view || buyerRun)) {
    artifacts.push({
      id: "report",
      icon: "doc",
      label: "Report",
      meta: finalized ? "finalized" : "not finalized",
      onOpen: () => {
        setPanelId(null);
        setShowReport(true);
      },
    });
  }
  const activeKey = showReport ? "report" : panelId?.startsWith("buyers") ? "buyers" : panelId;
  const panel = panelId ? specs[panelId] : undefined;
  return (
    <div className="flex min-h-0 w-full flex-1 max-lg:flex-col">
      <ArtifactsSidebar items={artifacts} active={activeKey} onOpen={(id) => {
        setShowReport(false);
        togglePanel(id);
      }} />
      <div ref={scroller} className="min-h-0 min-w-0 flex-1 overflow-y-auto">
        {reportView ?? (
        <div className="mx-auto flex min-h-full w-full max-w-[47.5rem] min-w-0 flex-col gap-5 px-5 pt-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="font-mono text-label uppercase">
              {buyerRun && run?.buyer ? `${run.buyer.account_name} · buyer first` : client ? `${client.name} · ${ind?.issuer.value ?? client.issuer}` : missed ? "Not found in the CRM" : failed ? "Run stopped" : "Searching the CRM"}
            </h1>
            <span className="flex items-center gap-3 text-body text-muted-fg">
              <span role="status" className="flex items-center gap-2">
                {label === "Working" ? (
                  <span aria-hidden="true" className="inline-flex size-2 animate-pulse rounded-full bg-onyx" />
                ) : label === "Waiting for your answer" || label === "Waiting for you" || label === "Rep answering" ? (
                  <span aria-hidden="true" className="inline-flex size-2 rounded-full border-2 border-onyx" />
                ) : label === "Stopped" ? (
                  <span aria-hidden="true" className="text-foreground">!</span>
                ) : (
                  <span aria-hidden="true" className="text-foreground">✓</span>
                )}
                <span className={label === "Working" ? undefined : "text-foreground"}>{label}</span>
              </span>
              {done && (view || buyerRun) ? (
                <button type="button" className="cursor-pointer text-foreground underline underline-offset-2" onClick={() => {
                    setShowReport(true);
                  }}>
                  Open the report
                </button>
              ) : null}
              <Button size="sm" variant="secondary" onClick={onNew}>
                New client
              </Button>
            </span>
          </div>

          {replay ? (
            <p className="-mt-2 border-l-2 border-onyx bg-parchment px-3 py-2 text-fine-print">
              A recording of a real run{live.recordedAt ? ` on ${recordedOn(live.recordedAt)}` : ""}. Read-only: the rep&apos;s words are the recorded ones.
              {notice ? ` ${notice}` : ""}
            </p>
          ) : null}

          <div className="flex flex-col gap-5">{thread}</div>

          <div ref={bottom} className="scroll-mb-28" />
          {composer}
        </div>
        )}
      </div>
      {panel ? <ArtifactPanel spec={panel} onClose={() => setPanelId(null)} /> : null}
    </div>
  );
}


function ReplayOffer({ onReplay }: { onReplay: () => void }) {
  return (
    <div>
      <Button variant="secondary" onClick={onReplay}>
        Play the recording instead
      </Button>
    </div>
  );
}

/** This run's rep statements and call outcomes on one buyer, for the inspector's trail. */
function repLinesFor(run: ApiRun, accountId: string): RepLine[] {
  return [
    ...(run.rep_facts ?? []).filter((f) => f.account_id === accountId).map((f) => ({ id: f.id, text: f.text, at: f.at, kind: "fact" as const })),
    ...(run.outcomes ?? [])
      .filter((o) => o.account_id === accountId)
      .map((o) => ({ id: o.id, text: `${outcomeWord(o)}${o.note ? `: ${o.note}` : ""}`, at: o.at, kind: "outcome" as const })),
  ].sort((x, y) => x.at.localeCompare(y.at));
}

/** The backend's plain-words reason, or a plain sentence. Never an exception's name or a stack. */
export function plainFailure(reason: string | null | undefined): string {
  const r = (reason ?? "").trim();
  if (!r || /\b[A-Z][A-Za-z]*(Error|Exception)\b|Traceback|\bat line\b/.test(r)) return "The agent stopped before it finished.";
  return /[.!?]$/.test(r) ? r : `${r}.`;
}

function recordedOn(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" });
}
