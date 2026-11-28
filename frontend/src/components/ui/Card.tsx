import type { HTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

export interface CardProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  /** Mono uppercase label above the title, as Clarity labels its data blocks. */
  eyebrow?: string;
  title?: ReactNode;
  /** Right side of the header row: a badge, a button, a timestamp. */
  aside?: ReactNode;
  padding?: "none" | "sm" | "md" | "lg";
  as?: "section" | "article" | "div";
  children?: ReactNode;
}

const pads = { none: "", sm: "p-3", md: "p-5", lg: "p-8" } as const;

// clarity.com cards: 1px #bababa hairline, radius 2px, no shadow.
export function Card({
  eyebrow,
  title,
  aside,
  padding = "md",
  as: Tag = "section",
  className,
  children,
  ...rest
}: CardProps) {
  const hasHeader = eyebrow || title || aside;
  return (
    <Tag
      className={cx("rounded-xs border border-zinc bg-background", pads[padding], className)}
      {...rest}
    >
      {hasHeader ? (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            {eyebrow ? (
              <p className="font-mono text-label text-muted-fg uppercase">{eyebrow}</p>
            ) : null}
            {title ? <h3 className="mt-1 text-section">{title}</h3> : null}
          </div>
          {aside ? <div className="shrink-0">{aside}</div> : null}
        </header>
      ) : null}
      {children}
    </Tag>
  );
}
