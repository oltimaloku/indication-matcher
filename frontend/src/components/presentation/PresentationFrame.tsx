import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { cx } from "@/components/ui";
import { PRODUCT_NAME } from "@/lib/product";
import { AuthGuard } from "./AuthGuard";
import { MOTION_CSS, motion as styles } from "./motion";
import { STEPS, type StepNumber } from "./steps";

/**
 * The shared frame for the guided flow: a thin bar with the wordmark and a quiet four-step
 * indicator, then the step itself. `fill` gives the step the full remaining height with no
 * padding, for the chat (step 2), which manages its own scrolling.
 */
export function PresentationFrame({
  step,
  children,
  footer,
  fill = false,
  fineprint = true,
}: {
  step: StepNumber;
  children: ReactNode;
  footer?: ReactNode;
  fill?: boolean;
  /** The footer's "Synthetic data" line; off where the step already says it. */
  fineprint?: boolean;
}) {
  const current = STEPS[step - 1];
  return (
    <div className={cx("flex flex-col bg-ivory", fill ? "h-dvh" : "min-h-dvh")}>
      <style>{MOTION_CSS}</style>
      <AuthGuard />
      <header className="relative shrink-0 border-b border-zinc">
        <div className="mx-auto flex h-[54px] max-w-[1280px] items-center justify-between gap-6 px-5 md:px-10">
          <Link href="/welcome" className="flex items-baseline gap-3" aria-label="Back to the welcome screen">
            <span className="text-[1.125rem] font-semibold tracking-[-0.03em] text-foreground">{PRODUCT_NAME}</span>
            <span className="hidden font-mono text-label text-muted-fg uppercase sm:inline">Prototype</span>
          </Link>
          <nav aria-label="Steps">
            <ol className="hidden items-center gap-6 md:flex">
              {STEPS.map((s) => {
                // Every other step is a link, so a reader who skips the chat can still reach 3 and 4.
                const isCurrent = s.n === step;
                const body = (
                  <>
                    <span className="tabular">{String(s.n).padStart(2, "0")}</span>
                    <span>{s.label}</span>
                  </>
                );
                const cls = cx(
                  "flex items-center gap-2 font-mono text-label uppercase transition-colors duration-200",
                  isCurrent ? "text-foreground" : "text-muted-fg hover:text-foreground",
                );
                return (
                  <li key={s.n}>
                    {!isCurrent ? (
                      <Link href={s.href} className={cls}>
                        {body}
                      </Link>
                    ) : (
                      <span className={cls} aria-current="step">
                        {body}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
            <p className="font-mono text-label text-foreground uppercase md:hidden" aria-current="step">
              <span className="tabular text-muted-fg">
                {String(step).padStart(2, "0")} / {String(STEPS.length).padStart(2, "0")}
              </span>{" "}
              {current.label}
            </p>
          </nav>
        </div>
        <div aria-hidden="true" className="absolute right-0 -bottom-px left-0 h-px">
          <div
            className={cx(styles.bar, "h-px bg-onyx")}
            style={{ "--pf-from": (step - 1) / STEPS.length, "--pf-to": step / STEPS.length } as CSSProperties}
          />
        </div>
      </header>

      <main className={cx("flex flex-1 flex-col", fill && "min-h-0")}>{children}</main>

      {footer ? (
        <footer className="sticky bottom-0 z-20 shrink-0 border-t border-zinc bg-ivory">
          <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-4 px-5 py-4 md:px-10">
            {fineprint ? <p className="hidden text-fine-print text-muted-fg sm:block">Synthetic data. Not a Clarity product.</p> : null}
            <div className="ml-auto">{footer}</div>
          </div>
        </footer>
      ) : null}
    </div>
  );
}

/** One readable column for the long-read steps: about 700px wide, generous rhythm. */
export function ArticleBody({ eyebrow, title, children }: { eyebrow?: string; title: string; children: ReactNode }) {
  return (
    <article className={cx(styles.enter, "mx-auto w-full max-w-[44rem] px-5 pt-12 pb-24 md:pt-20")}>
      {eyebrow ? <p className="font-mono text-label text-mid-black uppercase">{eyebrow}</p> : null}
      <h1 className="mt-4 font-serif text-[2.75rem] leading-[1.02] font-light tracking-[-0.035em] text-foreground md:text-[3.5rem]">{title}</h1>
      <div className="mt-10 md:mt-14">{children}</div>
    </article>
  );
}

/** The padded, centred column most steps use. */
export function StepBody({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cx(styles.enter, "mx-auto w-full max-w-[1280px] px-5 py-12 md:px-10 md:py-20", className)}>
      {children}
    </div>
  );
}

export { styles as presentationStyles };
