import { cx } from "@/components/ui";

/** GitHub's mark, drawn in currentColor. */
function GitHubMark({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" fill="currentColor" className={cx("size-[1.125rem] shrink-0", className)}>
      <path d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z" />
    </svg>
  );
}

/**
 * A link to the public repository, in the primary button's style: the mark, "View on GitHub",
 * and the repository's name beside it. Opens in a new tab.
 */
export function GitHubButton({ href, repo, className }: { href: string; repo: string; className?: string }) {
  return (
    <div className={cx("flex flex-wrap items-center gap-x-4 gap-y-2", className)}>
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className="inline-flex min-h-10 items-center gap-2.5 bg-primary px-5 text-[0.9375rem] font-medium text-primary-fg transition-colors hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        <GitHubMark />
        View on GitHub
      </a>
      <span className="font-mono text-data text-mid-black">{repo}</span>
    </div>
  );
}
