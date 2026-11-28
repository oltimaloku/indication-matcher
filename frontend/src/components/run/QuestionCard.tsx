"use client";

import { cx, withTerms } from "@/components/ui";
import type { RepQuestion } from "@/lib/types";
import { StatusBadge } from "./marks";
import type { QuestionApi } from "./view";

interface QuestionCardProps {
  question: RepQuestion;
  api: QuestionApi;
  buyerName: string;
}

/** One question for the rep: the buyer, the note behind the doubt, what each answer changes, and the answers. */
export function QuestionCard({ question, api, buyerName }: QuestionCardProps) {
  const outcomes = api.outcomes(question);
  const recorded = api.recorded?.(question) ?? null;
  const replay = api.recorded != null;

  return (
    <div className="flex flex-col gap-3">
      <p className="font-mono text-label uppercase">Question · {buyerName}</p>
      <p className="text-data font-semibold">{withTerms(question.text, ["sell", "buy", "pps"])}</p>
      <blockquote className="border-l-2 border-onyx bg-parchment px-3 py-1.5 text-body">“{question.quote}”</blockquote>
      <ul className="flex flex-col gap-1.5" aria-label="Answers and what each one changes">
        {outcomes.map((o) => {
          const chosen = recorded === o.label;
          return (
            <li key={o.label}>
              <button
                type="button"
                disabled={replay}
                aria-pressed={chosen}
                onClick={() => api.answer(question, o.label)}
                className={cx(
                  "group flex w-full items-center justify-between gap-3 rounded-xs border px-3 py-2 text-left",
                  replay ? "cursor-default" : "cursor-pointer hover:border-onyx hover:bg-platinum",
                  chosen ? "border-onyx bg-platinum" : "border-zinc",
                )}
              >
                <span className="text-body font-medium">
                  {chosen ? "✓ " : ""}
                  {o.label}
                </span>
                <span className="flex items-center gap-2">
                  {o.status ? <StatusBadge status={o.status} short /> : null}
                  {o.score != null ? <span className="w-14 text-right font-mono text-label tabular">score {o.score.toFixed(0)}</span> : null}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {replay ? <p className="text-fine-print text-muted-fg">{recorded ? `In the recording, the rep answered “${recorded}”.` : "In the recording, the rep answered in their own words."}</p> : null}
    </div>
  );
}
