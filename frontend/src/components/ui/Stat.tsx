import type { ReactNode } from "react";
import { cx } from "./cx";

export interface StatProps {
  /** Shown as a mono uppercase label, as on clarity.com ("CLARITY PRICE"). */
  label: string;
  value: ReactNode;
  /** Small line under the value, e.g. "+5.19% · 30 days" or "as of 27 Nov". */
  sub?: ReactNode;
  size?: "md" | "lg";
  className?: string;
}

/**
 * One KPI cell. Values stay in plain ink: clarity.com prints price changes,
 * positive and negative, in onyx rather than green and red.
 */
export function Stat({ label, value, sub, size = "md", className }: StatProps) {
  return (
    <div className={cx("flex min-w-0 flex-col gap-1.5", className)}>
      <dt className="font-mono text-label text-foreground uppercase">{label}</dt>
      <dd
        className={cx(
          "truncate text-foreground tabular",
          size === "lg" ? "text-kpi" : "text-section font-medium",
        )}
      >
        {value}
      </dd>
      {sub ? (
        <dd className="font-mono text-label text-muted-fg uppercase tabular">{sub}</dd>
      ) : null}
    </div>
  );
}

/**
 * A row of Stat cells. Use as the parent of Stat.
 * `rules` (default, the desk): hairlines above, below and between cells.
 * `clarity`: as measured on a company page, one #bababa rule above, 20px of
 * padding, 20px gaps, no dividers between cells.
 */
export function StatGroup({
  children,
  className,
  variant = "rules",
}: {
  children: ReactNode;
  className?: string;
  variant?: "rules" | "clarity";
}) {
  return (
    <dl
      className={cx(
        "grid grid-cols-2 md:auto-cols-fr md:grid-flow-col md:grid-cols-none",
        variant === "clarity"
          ? "gap-5 border-t border-zinc p-5"
          : "border-y border-zinc [&>div]:px-4 [&>div]:py-4 md:[&>div+div]:border-l md:[&>div+div]:border-zinc",
        className,
      )}
    >
      {children}
    </dl>
  );
}
