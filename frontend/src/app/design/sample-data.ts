// SYNTHETIC sample data for the /design page. Every firm, note, price and
// amount here is invented to show the components. None of it is Clarity data.

import type { HighlightSpan, RoutingStatus, ShareType } from "@/components/ui";

export const SYNTHETIC_NOTICE = "Synthetic sample data. Not Clarity data.";

export const sellIndicationText =
  "Hi team, my client wants to sell 18,000 shares of Northwind Robotics common at $82.50 PPS, about $1.49M total. Direct investment only, partial fill is fine. ROFR applies; the STN can go out once we have a match. Open until 19 Dec.";

function span(text: string, needle: string, field: string, confidence: number): HighlightSpan {
  const start = text.indexOf(needle);
  return { start, end: start + needle.length, field, confidence };
}

export const sellIndicationSpans: HighlightSpan[] = [
  span(sellIndicationText, "18,000 shares", "quantity", 0.97),
  span(sellIndicationText, "Northwind Robotics", "issuer", 0.99),
  span(sellIndicationText, "common", "share_type", 0.93),
  span(sellIndicationText, "$82.50 PPS", "ask_pps", 0.96),
  span(sellIndicationText, "about $1.49M", "total_value", 0.66),
  span(sellIndicationText, "Direct investment only", "transaction_type", 0.88),
  span(sellIndicationText, "partial fill is fine", "partial_fill", 0.81),
  span(sellIndicationText, "19 Dec", "expiry", 0.58),
];

export interface BuyerRow {
  id: string;
  rank: number;
  institution: string;
  segment: string;
  clarityPlus: boolean;
  status: RoutingStatus;
  shareType: ShareType;
  maxPps: number;
  ticket: number;
  score: number;
  minConfidence: number;
  allocation: number;
}

export const buyers: BuyerRow[] = [
  { id: "b1", rank: 1, institution: "Halden Secondary Partners", segment: "Secondary fund", clarityPlus: true, status: "shortlisted", shareType: "Common", maxPps: 85, ticket: 600_000, score: 91, minConfidence: 0.92, allocation: 600_000 },
  { id: "b2", rank: 2, institution: "Meriwether Family Office", segment: "Family office", clarityPlus: false, status: "shortlisted", shareType: "Common", maxPps: 84, ticket: 500_000, score: 86, minConfidence: 0.88, allocation: 500_000 },
  { id: "b3", rank: 3, institution: "Northgate Growth Equity", segment: "Growth fund", clarityPlus: true, status: "shortlisted", shareType: "Preferred", maxPps: 83, ticket: 400_000, score: 79, minConfidence: 0.86, allocation: 385_000 },
  { id: "b4", rank: 4, institution: "Aldersey Capital", segment: "Hedge fund", clarityPlus: true, status: "needs_review", shareType: "Common", maxPps: 80, ticket: 5_000_000, score: 74, minConfidence: 0.48, allocation: 0 },
  { id: "b5", rank: 5, institution: "Pellam RIA Group", segment: "RIA", clarityPlus: false, status: "not_a_fit", shareType: "Fund units", maxPps: 70, ticket: 250_000, score: 41, minConfidence: 0.9, allocation: 0 },
  { id: "b6", rank: 6, institution: "Kestrel Endowment", segment: "Endowment", clarityPlus: false, status: "excluded", shareType: "Common", maxPps: 90, ticket: 1_000_000, score: 0, minConfidence: 0.95, allocation: 0 },
];

export const coverage = [
  { label: "Halden Secondary Partners", value: 600_000 },
  { label: "Meriwether Family Office", value: 500_000 },
  { label: "Northgate Growth Equity", value: 385_000 },
];
export const coverageTarget = 1_485_000;
