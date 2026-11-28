import { formatUsdCompact } from "@/lib/format";
import { cx } from "./cx";

export interface CoverageSegment {
  label: string;
  /** Dollar amount this segment covers. */
  value: number;
}

export interface CoverageBarProps {
  /** e.g. "Partial-fill coverage". */
  label: string;
  /** Dollar size of the sell indication. */
  target: number;
  segments: CoverageSegment[];
  className?: string;
}

// Clarity's chart green ramp, dark to light so the first buyer reads strongest.
const fills = ["bg-chart-green-4", "bg-chart-green-3", "bg-chart-green-2", "bg-chart-green-1"];

/** Stacked bar of how buyers cover a sell indication, against its size. */
export function CoverageBar({ label, target, segments, className }: CoverageBarProps) {
  const covered = segments.reduce((sum, s) => sum + Math.max(0, s.value), 0);
  const scale = Math.max(target, covered) || 1;
  const pct = target > 0 ? Math.round((covered / target) * 100) : 0;
  const summary = `${formatUsdCompact(covered)} of ${formatUsdCompact(target)} covered (${pct}%) by ${segments.length} buyer${segments.length === 1 ? "" : "s"}`;

  return (
    <figure className={cx("flex flex-col gap-2", className)}>
      <figcaption className="flex items-baseline justify-between gap-4">
        <span className="font-mono text-label uppercase">{label}</span>
        <span className="font-mono text-label tabular">
          {formatUsdCompact(covered)} / {formatUsdCompact(target)} · {pct}%
        </span>
      </figcaption>
      <div role="img" aria-label={summary} className="relative flex h-3 w-full gap-px bg-muted">
        {segments.map((s, i) => (
          <div
            key={`${s.label}-${i}`}
            className={fills[i % fills.length]}
            style={{ width: `${(Math.max(0, s.value) / scale) * 100}%` }}
          />
        ))}
        {covered > target ? (
          <div
            aria-hidden="true"
            className="absolute -inset-y-1 w-0.5 bg-onyx"
            style={{ left: `${(target / scale) * 100}%` }}
          />
        ) : null}
      </div>
      <ul className="flex flex-wrap gap-x-5 gap-y-1">
        {segments.map((s, i) => (
          <li key={`${s.label}-${i}`} className="flex items-center gap-1.5 text-body">
            <span aria-hidden="true" className={cx("size-2.5", fills[i % fills.length])} />
            <span>{s.label}</span>
            <span className="font-mono text-label text-muted-fg tabular">
              {formatUsdCompact(s.value)}
            </span>
          </li>
        ))}
        {covered < target ? (
          <li className="flex items-center gap-1.5 text-body text-muted-fg">
            <span aria-hidden="true" className="size-2.5 bg-muted" />
            <span>Uncovered</span>
            <span className="font-mono text-label tabular">{formatUsdCompact(target - covered)}</span>
          </li>
        ) : null}
      </ul>
    </figure>
  );
}
