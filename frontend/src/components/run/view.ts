// One run as the chat's cards read it: the API run (live, or a recorded replay) plus the buyers'
// CRM profiles, the rep's answers with what they changed, and the rep's actions on drafts.

import type { Buyer, BuyerAction, BuyerProfile, BuyerStatus, Draft, RepQuestion, Run, RunEvent, RunStatus } from "@/lib/types";

export interface RepAnswer {
  questionId: string;
  label: string;
  accountId: string | null;
  before: { status: BuyerStatus; score: number | null } | null;
  after: { status: BuyerStatus; score: number | null } | null;
}

export interface AnsweredQuestion extends RepQuestion {
  answer: string;
  result: RepAnswer;
}

/** What one option would do to the buyer, from the rules run on each option. */
export interface OptionOutcome {
  label: string;
  status: BuyerStatus | null;
  score: number | null;
  /** The buyer's first reason after that answer. */
  reason: string | null;
}

/** The run plus the buyers' CRM profiles. */
export interface RunFile {
  scenario: { id: string; title: string };
  run: Run;
  profiles: Record<string, BuyerProfile>;
}

export interface DeskRun {
  file: RunFile;
  phase: "playing" | "done";
  status: RunStatus | null;
  events: RunEvent[];
  /** True once the sell indication has been read. */
  hasIndication: boolean;
  /** True once the rules have routed every buyer. */
  routed: boolean;
  buyers: Buyer[];
  /** Open questions, in the order the rules propose them. */
  questions: RepQuestion[];
  answered: AnsweredQuestion[];
  drafts: Record<string, Draft>;
  actions: Record<string, BuyerAction>;
  /** Who took each action and when (ISO time), when the run state carries it. */
  actedBy: Record<string, { rep: string; at?: string }>;
  /** The buyer whose status the last answer changed, for a brief highlight. */
  lastChangedId: string | null;
}

/** What a question card needs: the run, a way to answer, and each option's outcome. */
export interface QuestionApi {
  view: DeskRun;
  answer: (q: RepQuestion, label: string) => void;
  outcomes: (q: RepQuestion) => OptionOutcome[];
  /** In a replay: the answer the rep gave in the recording, shown as chosen. Nothing can be clicked. */
  recorded?: (q: RepQuestion) => string | null;
}
