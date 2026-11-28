import type { AnchorHTMLAttributes, ReactNode } from "react";
import { ArrowIcon } from "./Button";
import { cx } from "./cx";

export interface TextLinkProps extends AnchorHTMLAttributes<HTMLAnchorElement> {
  /**
   * plain: ink, no underline, underline on hover (clarity.com nav and "Log in").
   * underline: always underlined (inline copy and footnote links).
   */
  variant?: "plain" | "underline";
  /** Adds the 12px CTA arrow after the text, 4px away ("Log in →"). */
  arrow?: boolean;
  children: ReactNode;
}

// Measured on clarity.com: nav links are 14px / 500 ink with no underline;
// footnote links are 12px mid-black and underlined; "Log in" is 14px / 400
// with an arrow and a 4px gap.
export function TextLink({
  variant = "plain",
  arrow = false,
  className,
  children,
  ...rest
}: TextLinkProps) {
  return (
    <a
      className={cx(
        "inline-flex cursor-pointer items-center gap-1 text-foreground",
        variant === "underline" ? "underline" : "hover:underline",
        className,
      )}
      {...rest}
    >
      {children}
      {arrow ? <ArrowIcon /> : null}
    </a>
  );
}
