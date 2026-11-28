import type { ReactNode } from "react";
import { cx } from "./cx";

export type BadgeTone =
  | "neutral"
  | "outline"
  | "inverse"
  | "success"
  | "warning"
  | "error"
  | "info"
  | "gray"
  | "red"
  | "blue"
  | "green"
  | "amber"
  | "orange"
  | "teal"
  | "purple";

// Measured tag on clarity.com company pages: #e3e3e3 fill, radius 4px,
// padding 2px 12px, 12px Roobert medium, height 20px.
const tones: Record<BadgeTone, string> = {
  neutral: "bg-muted text-foreground border-transparent",
  outline: "bg-transparent text-foreground border-zinc",
  inverse: "bg-inverse text-inverse-fg border-transparent",
  success: "bg-success text-success-fg border-transparent",
  warning: "bg-warning text-warning-fg border-transparent",
  error: "bg-error text-error-fg border-transparent",
  info: "bg-info text-info-fg border-transparent",
  // Clarity's --ds-color-tag-* fills, all with onyx text. Decorative
  // categories only: status still uses the feedback tones above.
  gray: "bg-tag-gray text-foreground border-transparent",
  red: "bg-tag-red text-foreground border-transparent",
  blue: "bg-tag-blue text-foreground border-transparent",
  green: "bg-tag-green text-foreground border-transparent",
  amber: "bg-tag-amber text-foreground border-transparent",
  orange: "bg-tag-orange text-foreground border-transparent",
  teal: "bg-tag-teal text-foreground border-transparent",
  purple: "bg-tag-purple text-foreground border-transparent",
};

export interface BadgeProps {
  tone?: BadgeTone;
  /** A glyph shown before the text, so meaning never rests on colour alone. */
  icon?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function Badge({ tone = "neutral", icon, className, children }: BadgeProps) {
  return (
    <span
      className={cx(
        "inline-flex h-5 items-center gap-1 rounded-sm border px-3 text-tag font-medium whitespace-nowrap",
        tones[tone],
        className,
      )}
    >
      {icon ? (
        <span aria-hidden="true" className="text-[0.6875rem] leading-none">
          {icon}
        </span>
      ) : null}
      {children}
    </span>
  );
}

/** ClarityPlus: the high-volume investor tier. */
export function ClarityPlusBadge({ className }: { className?: string }) {
  return (
    <Badge tone="inverse" icon="✓" className={className}>
      ClarityPlus
    </Badge>
  );
}

export type RoutingStatus = "shortlisted" | "needs_review" | "excluded" | "not_a_fit";

const routing: Record<RoutingStatus, { tone: BadgeTone; icon: string; label: string }> = {
  shortlisted: { tone: "success", icon: "●", label: "Shortlisted" },
  needs_review: { tone: "warning", icon: "◐", label: "Needs a human look" },
  excluded: { tone: "error", icon: "⊘", label: "Excluded" },
  not_a_fit: { tone: "neutral", icon: "○", label: "Not a fit" },
};

/** Where the matcher routed a buyer for this sell indication. */
export function RoutingBadge({ status, className }: { status: RoutingStatus; className?: string }) {
  const r = routing[status];
  return (
    <Badge tone={r.tone} icon={r.icon} className={className}>
      {r.label}
    </Badge>
  );
}

/** Result of one compliance check on a drafted introduction. */
export function ComplianceBadge({
  pass,
  children,
  className,
}: {
  pass: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Badge tone={pass ? "success" : "error"} icon={pass ? "✓" : "✕"} className={className}>
      <span className="sr-only">{pass ? "Pass: " : "Fail: "}</span>
      {children}
    </Badge>
  );
}

export type ShareType =
  | "Common"
  | "Preferred"
  | "Vested options"
  | "RSUs"
  | "Fund units";

/** Share type of a sell or buy indication. */
export function ShareTypeBadge({ type, className }: { type: ShareType; className?: string }) {
  return (
    <Badge tone="outline" className={className}>
      {type}
    </Badge>
  );
}
