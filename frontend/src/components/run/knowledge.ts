// What the agent is sure of and what it does not know, said in plain words from the run.
// Derived from the run's own fields, so G needs no extra API field for it.
import { formatPps, formatShares, formatUsdCompact } from "@/lib/format";
import type { Indication } from "@/lib/types";
import type { DeskRun } from "./view";
import { LOW_CONFIDENCE, SHARE_TYPE_LABEL } from "./words";

const FIELD_WORD: Record<string, string> = {
  issuer: "issuer",
  quantity: "number of shares",
  pps: "PPS",
  share_type: "share type",
  transaction_type: "structure",
  needs_cashless_exercise: "cashless exercise",
  partial_fill_allowed: "partial fills",
  min_partial_usd: "piece minimum",
  expiry_date: "expiry",
};

export function indicationLine(ind: Indication): string {
  const type = ind.share_type.value ? SHARE_TYPE_LABEL[ind.share_type.value].toLowerCase() : "shares";
  const structure = ind.transaction_type.value === "fund" ? "fund investment" : "direct investment";
  return `${ind.issuer.value}: ${formatShares(ind.quantity.value ?? 0)} ${type} at ${formatPps(ind.pps.value ?? 0)}, ${formatUsdCompact(ind.total_value_usd)}, ${structure}`;
}

/** A hard-rule reason in a few words, for counting. */
function shortReason(reason: string): string {
  if (/qualified purchaser/i.test(reason)) return "not qualified purchasers";
  if (/not an accredited/i.test(reason)) return "not accredited";
  if (/exclusion list/i.test(reason)) return "on the exclusion list";
  if (/minimum/i.test(reason)) return "below the minimum";
  return reason.toLowerCase();
}

export interface Knowledge {
  sure: string[];
  unknown: string[];
}

export function knowledgeOf(run: DeskRun): Knowledge {
  const ind = run.file.run.indication;
  const sure: string[] = [];
  const unknown: string[] = [];
  if (!run.hasIndication) return { sure, unknown };

  sure.push(indicationLine(ind));
  for (const [key, word] of Object.entries(FIELD_WORD)) {
    const f = ind[key as keyof Indication];
    if (typeof f !== "object" || f === null || !("confidence" in f)) continue;
    if (f.span === null && f.confidence < 0.7) {
      unknown.push(f.value == null ? `The email does not state the ${word}. Clairic could not read a value (confidence ${f.confidence.toFixed(2)}).` : `The email does not state the ${word}. Clairic read it as ${String(f.value)} (confidence ${f.confidence.toFixed(2)}).`);
    } else if (f.confidence < 0.7) {
      unknown.push(`The ${word} is unclear in the message (confidence ${f.confidence.toFixed(2)}).`);
    }
  }
  if (!run.routed) return { sure, unknown };

  const excluded = run.buyers.filter((b) => b.status === "excluded");
  const suggested = run.buyers.filter((b) => b.status === "suggested");
  if (excluded.length) {
    const reasons = new Map<string, number>();
    excluded.forEach((b) => reasons.set(b.reasons[0], (reasons.get(b.reasons[0]) ?? 0) + 1));
    const parts = [...reasons.entries()].sort((a, b) => b[1] - a[1]).map(([r, n]) => `${n} ${shortReason(r)}`);
    sure.push(`${excluded.length} ${excluded.length === 1 ? "buyer is" : "buyers are"} excluded by hard rules: ${parts.join(", ")}.`);
  }
  if (suggested.length) {
    const covered = suggested.reduce((s, b) => s + (b.allocation_usd ?? 0), 0);
    sure.push(
      `${suggested.length} buyers fit with confidence${
        ind.partial_fill_allowed.value ? `; the split covers ${formatUsdCompact(covered)} of ${formatUsdCompact(ind.total_value_usd)}` : ""
      }.`,
    );
  }
  for (const b of run.buyers.filter((x) => x.status === "needs_look")) {
    const low = Object.entries(b.answers)
      .filter(([q, a]) => q !== "readiness" && a && a.confidence < LOW_CONFIDENCE)
      .map(([q]) => q.replace("_", " "));
    const paused = (b.answers.readiness?.probabilities["0"] ?? 0) + (b.answers.readiness?.probabilities["1"] ?? 0) >= 0.6;
    const doubts = [
      ...(low.length ? [`not sure of ${low.join(" and ")}`] : []),
      ...(paused ? ["its notes read as paused or dormant"] : []),
    ];
    unknown.push(`${b.account_name} is a large buyer, but ${doubts.join(", and ") || "the answers are unclear"}.`);
  }
  return { sure, unknown };
}
