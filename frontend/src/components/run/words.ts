// The words the desk screens use for the run's values. GLOSSARY.md is the source.
import type { BuyerStatus, ClefAnswer, Eligibility, QuestionKey, ScorePart, Segment, ShareType } from "@/lib/types";

export const STATUS_LABEL: Record<BuyerStatus, string> = {
  suggested: "Suggested",
  needs_look: "Needs a human look",
  excluded: "Excluded",
  not_a_fit: "Not a fit",
};

export const STATUS_SHORT: Record<BuyerStatus, string> = {
  suggested: "Suggested",
  needs_look: "Needs a look",
  excluded: "Excluded",
  not_a_fit: "Not a fit",
};

export const SEGMENT_LABEL: Record<Segment, string> = {
  vc_fund: "VC fund",
  secondary_fund: "Secondary fund",
  family_office: "Family office",
  hedge_fund: "Hedge fund",
  crossover_fund: "Crossover fund",
  uhnw: "Individual (UHNW)",
};

export const ELIGIBILITY_LABEL: Record<Eligibility, string> = {
  non_accredited: "Not accredited",
  accredited_investor: "Accredited investor",
  qualified_purchaser: "Qualified purchaser",
};

export const SHARE_TYPE_LABEL: Record<ShareType, string> = {
  common: "Common",
  preferred: "Preferred",
  vested_options: "Vested options",
  rsu: "RSUs",
};

export const QUESTIONS: QuestionKey[] = [
  "issuer_interest",
  "structure_fit",
  "share_type_fit",
  "price_fit",
  "ticket_fit",
  "readiness",
];

export const QUESTION_LABEL: Record<QuestionKey, string> = {
  issuer_interest: "Issuer interest",
  structure_fit: "Structure",
  share_type_fit: "Share type",
  price_fit: "Price",
  ticket_fit: "Ticket size",
  readiness: "Readiness",
};

/** Three-letter column keys for the compact marks. */
export const QUESTION_ABBR: Record<QuestionKey, string> = {
  issuer_interest: "INT",
  structure_fit: "STR",
  share_type_fit: "TYP",
  price_fit: "PPS",
  ticket_fit: "TKT",
  readiness: "RDY",
};

export const PART_LABEL: Record<ScorePart, string> = {
  ...QUESTION_LABEL,
  clarity_plus: "ClarityPlus tie-breaker",
};

/** Points available per score part (backend/app/rules/config.py). */
export const PART_MAX: Record<ScorePart, number> = {
  issuer_interest: 30,
  structure_fit: 18,
  price_fit: 20,
  share_type_fit: 8,
  ticket_fit: 8,
  readiness: 13,
  clarity_plus: 3,
};

export const READINESS_LEVELS = ["Paused", "Dormant", "Passive", "Active", "Urgent"];

export const OPTION_LABEL: Record<string, string> = {
  yes: "Yes",
  no: "No",
  fits: "Fits",
  mismatch: "Mismatch",
  unknown: "Unknown",
  in_range: "In range",
  borderline: "Borderline",
  out_of_range: "Out of range",
  no_price_stated: "No price stated",
  "0": "Paused",
  "1": "Dormant",
  "2": "Passive",
  "3": "Active",
  "4": "Urgent",
};

export const CHECK_LABEL: Record<string, string> = {
  no_advice: "No investment advice",
  no_projection: "No return or IPO projection",
  seller_anonymous: "Seller not identified",
};

/** Below this confidence the rules treat an answer as a doubt (config.low_confidence). */
export const LOW_CONFIDENCE = 0.62;

export type Mark = "good" | "partial" | "bad" | "unsure" | "none";

/** One compact mark per answer: good, partial, bad, or unsure when the model was not confident. */
export function markFor(q: QuestionKey, a: ClefAnswer | undefined): Mark {
  if (!a) return "none";
  if (q !== "readiness" && a.confidence < LOW_CONFIDENCE) return "unsure";
  switch (q) {
    case "issuer_interest":
    case "share_type_fit":
    case "ticket_fit":
      return a.value ? "good" : "bad";
    case "structure_fit":
      return a.value === "fits" ? "good" : a.value === "mismatch" ? "bad" : "partial";
    case "price_fit":
      return a.value === "in_range" ? "good" : a.value === "out_of_range" ? "bad" : "partial";
    case "readiness": {
      const level = Number(a.value);
      return level >= 3 ? "good" : level === 2 ? "partial" : "bad";
    }
  }
}

export const MARK_GLYPH: Record<Mark, string> = {
  good: "✓",
  partial: "~",
  bad: "✕",
  unsure: "?",
  none: "–",
};

export const MARK_WORD: Record<Mark, string> = {
  good: "fits",
  partial: "partly fits",
  bad: "does not fit",
  unsure: "not sure",
  none: "no answer",
};

/** The answer's value in words: "Yes", "In range", "Active". */
export function answerWord(q: QuestionKey, a: ClefAnswer): string {
  if (typeof a.value === "boolean") return a.value ? "Yes" : "No";
  if (q === "readiness") return READINESS_LEVELS[Number(a.value)] ?? String(a.value);
  return OPTION_LABEL[String(a.value)] ?? String(a.value);
}

export function firstName(full: string): string {
  return full.split(" ")[0];
}
