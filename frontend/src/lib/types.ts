// Types for one run, in the shape of `GET /api/runs/{run_id}` (docs/roadmap.md, "API shape").
// Field names follow backend/app/models.py. Recorded replays carry the same shape.

export type RunStatus = "reading" | "judging" | "ruling" | "asking" | "drafting" | "done" | "failed";
export type BuyerStatus = "suggested" | "needs_look" | "excluded" | "not_a_fit";
export type QuestionKey =
  | "issuer_interest"
  | "structure_fit"
  | "share_type_fit"
  | "price_fit"
  | "ticket_fit"
  | "readiness";
export type ShareType = "common" | "preferred" | "vested_options" | "rsu";
export type TransactionType = "direct" | "fund";
export type Segment =
  | "vc_fund"
  | "secondary_fund"
  | "family_office"
  | "hedge_fund"
  | "crossover_fund"
  | "uhnw";
export type Eligibility = "non_accredited" | "accredited_investor" | "qualified_purchaser";
export type BuyerFlag = "needs_suitability_check" | "no_answers" | "judge_failed";

/** One field Clairic read. `span` is [start, end) into the seller's message, or null when the message does not state it. */
export interface IndicationField<T> {
  value: T | null;
  confidence: number;
  span: [number, number] | null;
}

export interface Indication {
  issuer: IndicationField<string>;
  quantity: IndicationField<number>;
  pps: IndicationField<number>;
  share_type: IndicationField<ShareType>;
  transaction_type: IndicationField<TransactionType>;
  needs_cashless_exercise: IndicationField<boolean>;
  partial_fill_allowed: IndicationField<boolean>;
  min_partial_usd: IndicationField<number>;
  expiry_date: IndicationField<string>;
  /** Not read from the message: the rep or the scenario sets these. */
  requires_qualified_purchaser: IndicationField<boolean>;
  excluded_account_ids: IndicationField<string[]>;
  /** Computed in code: quantity × PPS. */
  total_value_usd: number;
  /** F: fields the message did not state. */
  missing?: string[];
}

/** One Clef answer. noul: value is a boolean, probabilities {yes, no}. choice: an option. score: readiness level 0..4. */
export interface ClefAnswer {
  value: boolean | string | number;
  probabilities: Record<string, number>;
  confidence: number;
  /** Set only on an answer from the second-stage reader: "reader", its stated word (high, medium, low), its quote. */
  source?: string;
  stated_confidence?: string;
  quote?: string;
}

export type ScorePart = QuestionKey | "clarity_plus";

export interface Buyer {
  account_id: string;
  account_name: string;
  segment: Segment;
  eligibility: Eligibility;
  is_clarity_plus: boolean;
  answers: Partial<Record<QuestionKey, ClefAnswer>>;
  status: BuyerStatus;
  score: number | null;
  /** The parts always add up to `score`. */
  score_parts: Partial<Record<ScorePart, number>>;
  /** Lowest confidence across the four critical questions. */
  min_confidence: number | null;
  /** 1 = first suggested buyer; null for every other status. */
  rank: number | null;
  reasons: string[];
  flags: BuyerFlag[];
  allocation_usd: number | null;
  allocation_shares: number | null;
  /** F: the rep's action on this buyer, once taken. */
  rep_action?: { action: BuyerAction; rep: string; at?: string } | null;
  /** The latest call outcome the rep recorded (docs/conversation-contract.md). A buyer who passed takes no piece. */
  outcome?: { outcome: "passed" | "interested" | "wants_amount"; amount_usd: number | null; note: string; written_to_crm: boolean; at?: string } | null;
  /** When the rules last judged this buyer again on a rep's fact or outcome. */
  rejudged_at?: string | null;
}

export interface RepQuestion {
  id: string;
  account_id: string | null;
  text: string;
  /** The CRM note the doubt comes from. */
  quote: string;
  /** What each answer would do, in words. */
  changes: string;
  options: string[];
  /** Answered questions stay in `questions` with `answer` set. */
  answer: string | null;
  /** F: "rules" or "agent". */
  asked_by?: string;
  mapped_to?: string | null;
}

export interface DraftCheck {
  pass: boolean;
  /** Clef's model probability that the draft is clean on this check. */
  probability: number;
}

export interface Draft {
  brief: string[];
  subject: string;
  body: string;
  checks: Record<string, DraftCheck>;
  /** F also drafts for needs_look buyers. */
  for_status?: "suggested" | "needs_look";
  flags?: string[];
  attempts?: number;
  checks_pass?: boolean;
}

export type RunStep = "read" | "judge" | "rule" | "ask" | "draft" | "record";

export interface RunEvent {
  /** ISO timestamp. */
  at: string;
  step: RunStep;
  text: string;
  /** The buyer an event is about, so the panel can link to the row (F sends it too). */
  account_id?: string;
  /** F: seconds since the run started. */
  t?: number;
}

export interface SystemUsage {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  seconds: number;
  /** F: agent turns. */
  turns?: number;
}

export interface RunUsage {
  /** Cloudflare Workers AI: Clairic, Clef-flash, Clef. */
  system_one: SystemUsage;
  /** Claude through the Agent SDK. */
  system_two: SystemUsage;
}

export interface Run {
  run_id: string;
  scenario_id: string | null;
  status: RunStatus;
  /** The seller's message as the run read it; spans index into it. Null when the rep used the form. */
  message: string | null;
  indication: Indication;
  buyers: Buyer[];
  questions: RepQuestion[];
  drafts: Record<string, Draft>;
  events: RunEvent[];
  usage: RunUsage;
  // Fields backend/app/runs/state.py also sends.
  error?: string | null;
  created_at?: string;
  modes?: { system_one: "live" | "canned"; system_two: "agent" | "scripted" };
  /** The agent's closing statement: what it knows and does not know. */
  summary?: string | null;
  notes?: string[];
}

export type BuyerAction = "approve" | "flag" | "dismiss";

/** CRM fields the table (ticket) and the inspector (notes) need. In backend/data/buyers.json. */
export interface BuyerProfile {
  contact: { name: string; title: string };
  jurisdiction: "US" | "CA";
  canadian_permitted_client: boolean;
  closed_volume_12m_usd: number;
  ticket_min_usd: number;
  ticket_max_usd: number;
  watchlist: string[];
  crm_notes: string;
}
