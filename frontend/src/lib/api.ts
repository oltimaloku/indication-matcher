// The client for F's API (backend/app/api/routes.py). The interface polls GET /api/runs/{id};
// nothing streams. The base URL is NEXT_PUBLIC_API_URL, or the local backend on port 8107. The hosted
// build (STATIC_EXPORT=1) calls the API on its own origin, so the session cookie needs no CORS.

import type { BuyerAction, BuyerProfile, BuyerStatus, Run, RepQuestion } from "@/lib/types";

const DEFAULT_API =
  process.env.NEXT_PUBLIC_SAME_ORIGIN === "1" ? "" : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8107");

/**
 * For local testing only: `?api=http://localhost:<port>` points this tab at another local backend
 * (kept for the tab's session). Anything that is not a localhost URL is ignored.
 */
function apiBase(): string {
  if (typeof window === "undefined") return DEFAULT_API;
  // Hosted: the API is on this page's own origin. Named in full so messages can say where it is.
  if (process.env.NEXT_PUBLIC_SAME_ORIGIN === "1") return window.location.origin;
  try {
    const q = new URLSearchParams(window.location.search).get("api");
    if (q && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q)) window.sessionStorage.setItem("api", q);
    const kept = window.sessionStorage.getItem("api");
    if (kept && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(kept)) return kept;
  } catch {
    // Storage blocked: use the default.
  }
  return DEFAULT_API;
}

export const API_BASE = apiBase();

/** The demo CRM's client, as search_crm found it. SYNTHETIC data (backend/data/crm.json). */
export interface ApiClient {
  id: string;
  name: string;
  first_name: string;
  scenario_id: string;
  issuer: string;
  about: string;
  owner: string;
  also_worked_with: string;
  prefers: string;
  kyc: string;
  last_email_date: string;
  sales: { when: string; what: string; outcome: string; detail: string }[];
  contacts: { when: string; who: string; text: string }[];
  holdings: { issuer: string; what: string }[];
  share_type_hint: string | null;
  last_email: { date: string; from: string; text: string };
  synthetic: true;
}

/** A question full auto did not ask: what it would have asked and the default it took. */
export interface ApiAssumption {
  id: string;
  kind: "terms" | "indication" | "buyer";
  would_have_asked: string;
  default: string;
  why: string;
  state: "open";
  field?: string;
  value?: unknown;
  confidence?: number;
  account_id?: string;
  account_name?: string;
  question?: string | null;
  /** The buyer's status and score as code had them when the assumption was recorded. */
  status?: BuyerStatus;
  score?: number | null;
  quote?: string | null;
}

export interface ApiQuestion extends RepQuestion {
  kind: "terms" | "indication" | "buyer";
  /** What each option does to the buyer, from the rules run on each (buyer questions only). */
  outcomes: { label: string; status: BuyerStatus; score: number | null; reason: string | null }[] | null;
}

export type AgentMode = "interactive" | "auto";

/** A buyer's status at one moment (contract: rep facts and outcomes may carry these). */
export interface StatusAt {
  status: BuyerStatus;
  score: number | null;
}

/** One message in the conversation, the rep's or the agent's (docs/conversation-contract.md). */
export interface ApiMessage {
  id: string;
  from: "rep" | "agent";
  text: string;
  at: string;
  t?: number;
}

export interface SplitPiece {
  account_id: string;
  account_name: string;
  usd: number;
  shares?: number | null;
}

export interface WhatIfSide {
  suggested: { account_id: string; account_name: string; score?: number }[];
  needs_look: { account_id: string; account_name: string; score?: number }[];
  split: SplitPiece[];
}

/** A what-if on the terms. The real terms never change. */
export interface ApiWhatIf {
  id: string;
  asked: string;
  change: { field: string; from: unknown; to: unknown };
  before: WhatIfSide;
  after: WhatIfSide;
  moved: { account_id: string; account_name: string; from: BuyerStatus; to: BuyerStatus; reason: string | null }[];
  note: string | null;
  at: string;
}

/** A fact the rep stated about a buyer; the judge reads it, marked as the rep's. */
export interface ApiRepFact {
  id: string;
  account_id: string;
  account_name: string;
  text: string;
  rep: string;
  at: string;
  before?: StatusAt | null;
  after?: StatusAt | null;
}

export type OutcomeKind = "passed" | "interested" | "wants_amount";

/** What happened on a call, recorded by code and written to the buyer's CRM record. */
export interface ApiOutcome {
  id: string;
  account_id: string;
  account_name: string;
  outcome: OutcomeKind;
  amount_usd: number | null;
  note: string;
  rep: string;
  at: string;
  written_to_crm: boolean;
  before?: StatusAt | null;
  after?: StatusAt | null;
}

/** One open sell indication judged for a buyer (buyer direction). */
export interface ApiIndicationMatch {
  indication_id: string;
  issuer: string;
  share_type: string | null;
  transaction_type: string | null;
  pps: number | null;
  quantity: number | null;
  total_value_usd: number | null;
  partial_fill_allowed: boolean | null;
  expiry_date: string | null;
  score: number | null;
  score_parts?: Record<string, number>;
  status: BuyerStatus;
  reasons: string[];
  flags: string[];
  piece_usd: number | null;
}

export type ApiBuyerRecord = BuyerProfile & { account_id: string; account_name: string; segment?: string; eligibility?: string; is_clarity_plus?: boolean };

export interface ApiRun extends Omit<Run, "indication" | "questions" | "events"> {
  indication: Run["indication"] | null;
  questions: ApiQuestion[];
  events: { at: string; t?: number; step: string; text: string; account_id?: string }[];
  opening: string | null;
  mode: AgentMode;
  client: ApiClient | null;
  assumptions: ApiAssumption[];
  direction?: "seller" | "buyer";
  messages?: ApiMessage[];
  what_ifs?: ApiWhatIf[];
  rep_facts?: ApiRepFact[];
  outcomes?: ApiOutcome[];
  reopened?: number;
  updated_at?: string;
  failure?: { reason: string } | null;
  /** Buyer direction: the buyer, and every open sell indication judged for them. */
  buyer?: ApiBuyerRecord | null;
  indications?: ApiIndicationMatch[];
}

/** The hosted passcode's state: `required` is false when no passcode is set (local use). */
export async function authState(): Promise<{ required: boolean; ok: boolean } | null> {
  try {
    return await call<{ required: boolean; ok: boolean }>("/auth", { timeoutMs: 2500 });
  } catch {
    return null;
  }
}

/** One row of GET /api/runs: a run in progress, to come back to. */
export interface ApiRunRow {
  run_id: string;
  direction: "seller" | "buyer";
  client: { id: string; name: string } | null;
  buyer: { account_id: string; account_name: string } | null;
  issuer: string | null;
  /** Set on scenario and eval runs (not started from the rep's words). */
  scenario_id?: string | null;
  mode: AgentMode;
  status: string;
  created_at: string;
  updated_at: string;
  suggested: number;
  needs_look: number;
  /** Buyers who passed on the call (left out of `suggested`). */
  passed?: number;
  open_questions: number;
  expiry_date: string | null;
}

/** An API refusal, with its status code kept (409 "busy" means hold the message and retry). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail);
  }
}

async function call<T>(path: string, init?: RequestInit & { timeoutMs?: number }): Promise<T> {
  const controller = new AbortController();
  const timer = init?.timeoutMs ? window.setTimeout(() => controller.abort(), init.timeoutMs) : undefined;
  try {
    const res = await fetch(`${API_BASE}/api${path}`, {
      ...init,
      signal: controller.signal,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!res.ok) {
      // Hosted: the session is missing or ran out. Only the passcode screen can fix that.
      if (res.status === 401 && path !== "/auth" && window.location.pathname !== "/passcode") {
        // A full load on purpose: call() runs outside React, and the run's state is no use without a session.
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign("/passcode");
      }
      const body = await res.json().catch(() => null);
      throw new ApiError(res.status, typeof body?.detail === "string" ? body.detail : `${res.status} ${res.statusText}`);
    }
    return (await res.json()) as T;
  } finally {
    if (timer) window.clearTimeout(timer);
  }
}

/**
 * True when the backend answers and can take a live run. Used to choose the live agent or the keyless
 * replay. Hosted, `live` is false once today's live runs are used up, so the desk opens on the replay.
 */
export async function backendUp(): Promise<boolean> {
  try {
    const h = await call<{ ok: boolean; live?: boolean }>("/health", { timeoutMs: 2500 });
    return h.ok && h.live !== false;
  } catch {
    return false;
  }
}

export function startChatRun(opening: string, mode: AgentMode): Promise<{ run_id: string; status: string }> {
  return call("/runs", { method: "POST", body: JSON.stringify({ opening, mode }) });
}

export function getRun(runId: string): Promise<ApiRun> {
  return call(`/runs/${runId}`);
}

export function postAnswer(runId: string, questionId: string, answer: string, rep: string) {
  return call<{ ok: boolean; status: string; open_questions: string[] }>(`/runs/${runId}/answers`, {
    method: "POST",
    body: JSON.stringify({ question_id: questionId, answer, rep }),
  });
}

/** A message from the rep, at any time. 409 "busy" while the agent works: hold it and send it later. */
export function postMessage(runId: string, text: string, rep: string) {
  return call<{ ok: boolean; status: string }>(`/runs/${runId}/messages`, { method: "POST", body: JSON.stringify({ text, rep }) });
}

/** The runs to come back to, newest first. */
export async function listRuns(): Promise<ApiRunRow[]> {
  const r = await call<{ runs: ApiRunRow[] }>("/runs", { timeoutMs: 4000 });
  return r.runs;
}

export function postAction(runId: string, accountId: string, action: BuyerAction, rep: string) {
  return call<{ ok: boolean }>(`/runs/${runId}/buyers/${accountId}/action`, {
    method: "POST",
    body: JSON.stringify({ action, rep }),
  });
}

/** The buyers' CRM records, keyed by account id. SYNTHETIC data. */
export async function getBuyerProfiles(): Promise<Record<string, BuyerProfile>> {
  const r = await call<{ buyers: Record<string, BuyerProfile> }>("/buyers");
  return r.buyers;
}
