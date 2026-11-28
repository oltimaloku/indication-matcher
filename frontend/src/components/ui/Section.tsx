import type { HTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

export interface SectionProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  title: ReactNode;
  /** Right side of the heading row: a segmented control, an "as of" date. */
  aside?: ReactNode;
  /** Set false for the first section on a page, which needs no rule above it. */
  rule?: boolean;
  children?: ReactNode;
}

// Measured on a Clarity company page (Anthropic, "funding & deal"): a 1px
// #909090 rule, 54px of space below it, then a 24px / 600 heading.
export function Section({ title, aside, rule = true, className, children, ...rest }: SectionProps) {
  return (
    <section
      className={cx("flex flex-col gap-5", rule && "border-t border-rule pt-section", className)}
      {...rest}
    >
      <div className="flex items-end justify-between gap-4">
        <h2 className="text-section">{title}</h2>
        {aside ? <div className="shrink-0">{aside}</div> : null}
      </div>
      {children}
    </section>
  );
}
