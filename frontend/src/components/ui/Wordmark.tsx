import { cx } from "./cx";

/**
 * "Clarity" as plain text styled with the tokens. Clarity's logo file is
 * not used or copied.
 */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span
      className={cx(
        "font-sans text-[1.375rem] leading-none font-semibold tracking-[-0.045em] text-foreground",
        className,
      )}
    >
      Clarity
    </span>
  );
}
