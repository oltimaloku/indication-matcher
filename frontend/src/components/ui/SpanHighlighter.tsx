import { useId, type ReactNode } from "react";
import { cx } from "./cx";

export interface HighlightSpan {
  /** Start character offset, inclusive. */
  start: number;
  /** End character offset, exclusive. */
  end: number;
  /** Extracted field name, e.g. "ask_pps". */
  field: string;
  /** Extraction confidence from 0 to 1. */
  confidence: number;
}

export interface SpanHighlighterProps {
  text: string;
  spans: HighlightSpan[];
  /** Spans below this confidence get the warning fill. Default 0.7. */
  lowConfidence?: number;
  className?: string;
}

type Segment = { text: string; span?: HighlightSpan };

/**
 * Sorts spans, clamps them to the text and trims overlaps: when two spans
 * overlap, the earlier one keeps the shared characters.
 */
export function segmentText(text: string, spans: HighlightSpan[]): Segment[] {
  const clean = spans
    .map((s) => ({
      ...s,
      start: Math.max(0, Math.min(text.length, Math.floor(s.start))),
      end: Math.max(0, Math.min(text.length, Math.floor(s.end))),
    }))
    .filter((s) => s.end > s.start)
    .sort((a, b) => a.start - b.start || b.end - a.end);

  const out: Segment[] = [];
  let cursor = 0;
  for (const s of clean) {
    const start = Math.max(s.start, cursor);
    if (start >= s.end) continue; // fully covered by an earlier span
    if (start > cursor) out.push({ text: text.slice(cursor, start) });
    out.push({ text: text.slice(start, s.end), span: s });
    cursor = s.end;
  }
  if (cursor < text.length) out.push({ text: text.slice(cursor) });
  return out;
}

/**
 * Shows source text with extracted character ranges highlighted. Each
 * highlight is focusable; hover or focus shows the field and confidence.
 */
export function SpanHighlighter({
  text,
  spans,
  lowConfidence = 0.7,
  className,
}: SpanHighlighterProps) {
  const base = useId();
  const segments = segmentText(text, spans);
  const nodes: ReactNode[] = segments.map((seg, i) => {
    if (!seg.span) return <span key={i}>{seg.text}</span>;
    const low = seg.span.confidence < lowConfidence;
    const tipId = `${base}-tip-${i}`;
    const pct = Math.round(seg.span.confidence * 100);
    return (
      <mark
        key={i}
        tabIndex={0}
        aria-describedby={tipId}
        className={cx(
          "group relative cursor-help border-b px-px text-foreground outline-offset-1",
          low ? "border-warning-fg bg-warning" : "border-cobalt-bg bg-info",
        )}
      >
        {seg.text}
        <span
          role="tooltip"
          id={tipId}
          className="pointer-events-none absolute bottom-full left-0 z-10 mb-1 hidden whitespace-nowrap bg-inverse px-2 py-1 font-mono text-label text-inverse-fg group-hover:block group-focus:block"
        >
          {seg.span.field} · <span className="tabular">{pct}%</span>
          {low ? " · low" : ""}
        </span>
      </mark>
    );
  });
  return (
    <p className={cx("font-sans text-data leading-7 font-normal whitespace-pre-wrap", className)}>
      {nodes}
    </p>
  );
}
