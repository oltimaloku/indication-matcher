// Small status pieces for the desk: the buyer status badge and the six answer marks.
import { Badge, cx, type BadgeTone } from "@/components/ui";
import type { Buyer, BuyerStatus } from "@/lib/types";
import {
  MARK_GLYPH,
  MARK_WORD,
  QUESTION_LABEL,
  QUESTIONS,
  STATUS_LABEL,
  STATUS_SHORT,
  answerWord,
  markFor,
  type Mark,
} from "./words";

const STATUS_STYLE: Record<BuyerStatus, { tone: BadgeTone; icon: string }> = {
  suggested: { tone: "success", icon: "●" },
  needs_look: { tone: "warning", icon: "◐" },
  excluded: { tone: "error", icon: "⊘" },
  not_a_fit: { tone: "neutral", icon: "○" },
};

/** The buyer's status for this sell indication, always with a glyph and words. */
export function StatusBadge({ status, short = false }: { status: BuyerStatus; short?: boolean }) {
  const s = STATUS_STYLE[status];
  return (
    <Badge tone={s.tone} icon={s.icon} className="px-2">
      {short ? STATUS_SHORT[status] : STATUS_LABEL[status]}
    </Badge>
  );
}

const MARK_CLASS: Record<Mark, string> = {
  good: "text-foreground",
  partial: "text-muted-fg",
  bad: "text-inactive",
  unsure: "bg-warning text-warning-fg",
  none: "text-inactive",
};

/** Six marks, one per Clef question: ✓ fits, ~ partly, ✕ does not, ? not sure. */
export function AnswerMarks({ buyer }: { buyer: Buyer }) {
  // Doubt is filled gold only where it matters: on buyers the rep may call or must check.
  const loud = buyer.status === "suggested" || buyer.status === "needs_look";
  return (
    <span className="inline-flex gap-px font-mono text-label" aria-label={marksLabel(buyer)}>
      {QUESTIONS.map((q) => {
        const a = buyer.answers[q];
        const m = markFor(q, a);
        return (
          <span
            key={q}
            aria-hidden="true"
            title={`${QUESTION_LABEL[q]}: ${a ? `${answerWord(q, a)} (${a.source === "reader" ? `Claude read it, ${a.stated_confidence} confidence` : a.confidence.toFixed(2)})` : "no answer"}`}
            className={cx(
              "inline-flex size-4 items-center justify-center rounded-xs",
              m === "unsure" && !loud ? "text-muted-fg" : MARK_CLASS[m],
            )}
          >
            {MARK_GLYPH[m]}
          </span>
        );
      })}
    </span>
  );
}

function marksLabel(buyer: Buyer): string {
  return QUESTIONS.map((q) => `${QUESTION_LABEL[q]} ${MARK_WORD[markFor(q, buyer.answers[q])]}`).join(", ");
}
