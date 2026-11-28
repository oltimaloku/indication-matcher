import { cx } from "./cx";

export interface ConfidenceMeterProps {
  /** Confidence as a fraction from 0 to 1. Values outside are clamped. */
  value: number;
  /** At or above this, the bar is the "confident" colour. Default 0.85. */
  high?: number;
  /** Below this, the bar is the "low" colour. Default 0.6. */
  low?: number;
  /** Visible label to the left, e.g. "price_fit". */
  label?: string;
  /** Accessible name when no visible label is given. */
  ariaLabel?: string;
  className?: string;
}

type Band = "high" | "mid" | "low";

const fills: Record<Band, string> = {
  high: "bg-onyx",
  mid: "bg-warning-fg",
  low: "bg-destructive",
};
const bandWord: Record<Band, string> = { high: "high", mid: "medium", low: "low" };

/**
 * Horizontal bar + percent. Above `high` the bar is onyx (Clarity shows
 * normal data in plain ink); between thresholds gold-brown; below `low` red.
 */
export function ConfidenceMeter({
  value,
  high = 0.85,
  low = 0.6,
  label,
  ariaLabel,
  className,
}: ConfidenceMeterProps) {
  const v = Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0));
  const band: Band = v >= high ? "high" : v < low ? "low" : "mid";
  const pct = Math.round(v * 100);
  return (
    <div className={cx("flex items-center gap-3", className)}>
      {label ? (
        <span className="w-28 shrink-0 truncate font-mono text-label text-muted-fg">{label}</span>
      ) : null}
      <div
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        aria-valuetext={`${pct}%, ${bandWord[band]} confidence`}
        aria-label={label ?? ariaLabel ?? "Confidence"}
        className="relative h-1.5 min-w-16 flex-1 bg-muted"
      >
        <div className={cx("absolute inset-y-0 left-0", fills[band])} style={{ width: `${pct}%` }} />
        {/* threshold ticks */}
        <div aria-hidden="true" className="absolute -inset-y-0.5 w-px bg-nickel" style={{ left: `${low * 100}%` }} />
        <div aria-hidden="true" className="absolute -inset-y-0.5 w-px bg-nickel" style={{ left: `${high * 100}%` }} />
      </div>
      <span
        aria-hidden="true"
        className={cx(
          "w-10 shrink-0 text-right font-mono text-label tabular",
          band === "low" ? "text-destructive" : band === "mid" ? "text-warning-fg" : "text-foreground",
        )}
      >
        {pct}%
      </span>
    </div>
  );
}
