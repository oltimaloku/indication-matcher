import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /**
   * Clarity's split CTA: label, a 1px divider, then an arrow cell. On hover the
   * label gains 4px of padding each side and the divider grows to full height
   * and full ink, over 744ms on Clarity's spring curve.
   */
  arrow?: boolean;
  children: ReactNode;
}

// Measured on clarity.com: CTAs are square (radius 0), onyx fill, ivory text,
// 14px Roobert, min-height 32px; hover fills #575757; disabled is 50% opacity.
// The arrow form is the site's "label | divider | arrow" link: label cell
// px-2, divider 1px at 20% ink (28px tall, 32px on hover), arrow cell px-2.
const variants: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-primary-fg hover:not-disabled:bg-primary-hover",
  secondary:
    "border border-onyx bg-transparent text-foreground hover:not-disabled:bg-platinum",
  ghost: "bg-transparent text-foreground hover:not-disabled:bg-platinum",
  danger:
    "bg-destructive text-primary-fg hover:not-disabled:bg-destructive-hover",
};

const sizes: Record<ButtonSize, string> = {
  sm: "min-h-7 px-3 text-body",
  md: "min-h-8 px-4 text-body",
  lg: "min-h-10 px-5 text-[0.9375rem]",
};

const arrowSizes: Record<ButtonSize, string> = {
  sm: "min-h-7 text-body",
  md: "min-h-8 text-body",
  lg: "min-h-10 text-[0.9375rem]",
};
const arrowLabelPad: Record<ButtonSize, string> = {
  sm: "px-2 group-hover:group-enabled:px-[calc(0.5rem+var(--cl-cta-hover-grow))]",
  md: "px-2 group-hover:group-enabled:px-[calc(0.5rem+var(--cl-cta-hover-grow))]",
  lg: "px-3 group-hover:group-enabled:px-[calc(0.75rem+var(--cl-cta-hover-grow))]",
};

/** The 12x10 CTA arrow, drawn in currentColor. */
export function ArrowIcon({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 12 10" fill="none" className={cx("w-3 shrink-0", className)}>
      <path d="M0 5h10.5M6.5 1l4 4-4 4" stroke="currentColor" strokeWidth="1.25" />
    </svg>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  arrow = false,
  type = "button",
  className,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cx(
        "group inline-flex cursor-pointer items-center justify-center rounded-none font-sans font-normal whitespace-nowrap transition-colors duration-200",
        !arrow && "gap-2",
        "disabled:cursor-not-allowed disabled:opacity-50",
        variants[variant],
        arrow ? arrowSizes[size] : sizes[size],
        className,
      )}
      {...rest}
    >
      {arrow ? (
        <>
          <span
            className={cx(
              "flex flex-1 items-center justify-center self-stretch pb-px transition-[padding] duration-[var(--cl-cta-duration)] ease-cta-spring motion-reduce:transition-none",
              arrowLabelPad[size],
            )}
          >
            {children}
          </span>
          <span
            aria-hidden="true"
            className="my-0.5 w-px self-stretch bg-current opacity-20 transition-[margin,opacity] duration-[var(--cl-cta-duration)] ease-cta-spring group-hover:group-enabled:my-0 group-hover:group-enabled:opacity-100 motion-reduce:transition-none"
          />
          <span className="flex items-center self-stretch px-2">
            <ArrowIcon />
          </span>
        </>
      ) : (
        children
      )}
    </button>
  );
}
