"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { Button, cx } from "@/components/ui";

/**
 * Back and Continue for a presentation step. Continue takes focus when the step opens
 * (without scrolling the page), so Enter continues. There is no global key listener, so Enter
 * is never taken from a text field.
 */
export function StepNav({
  back,
  next,
  focus = true,
  className,
}: {
  back?: { href: string; label?: string };
  next?: { href: string; label: string };
  /** Give Continue focus when it appears. Off where the page has already placed focus. */
  focus?: boolean;
  className?: string;
}) {
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);
  const nextHref = next?.href;
  useEffect(() => {
    if (!nextHref) return;
    router.prefetch(nextHref);
    if (focus) box.current?.querySelector<HTMLButtonElement>("button[data-continue]")?.focus({ preventScroll: true });
  }, [nextHref, router, focus]);
  return (
    <div ref={box} className={cx("flex items-center gap-3", className)}>
      {back ? (
        <Link
          href={back.href}
          className="inline-flex min-h-10 items-center px-3 text-body text-mid-black transition-colors duration-200 hover:bg-platinum hover:text-foreground"
        >
          <span aria-hidden="true" className="mr-2">
            ←
          </span>
          {back.label ? (
            <>
              <span className="sm:hidden">Back</span>
              <span className="hidden sm:inline">{back.label}</span>
            </>
          ) : (
            "Back"
          )}
        </Link>
      ) : null}
      {next ? (
        <Button data-continue size="lg" arrow onClick={() => router.push(next.href)}>
          {next.label}
        </Button>
      ) : null}
    </div>
  );
}
