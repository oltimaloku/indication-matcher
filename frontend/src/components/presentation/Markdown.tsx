import type { ReactNode } from "react";
import { cx } from "@/components/ui";

// A small Markdown reader for the presentation copy in src/content/. It knows only what the
// copy uses: paragraphs, "## " headings, "- " lists, "| a | b |" tables (the first row is the header,
// the "|---|" row is skipped), **bold**, *italics*, `code`, "quotes" and [links](https://…) to other sites.

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(
      m[1] !== undefined ? (
        <strong key={m.index} className="font-semibold text-foreground">
          {m[1]}
        </strong>
      ) : m[2] !== undefined ? (
        <em key={m.index}>{m[2]}</em>
      ) : m[3] !== undefined ? (
        <code key={m.index} className="font-mono text-[0.9em] text-foreground">
          {m[3]}
        </code>
      ) : (
        <a key={m.index} href={m[5]} target="_blank" rel="noreferrer" className="text-foreground underline underline-offset-4">
          {m[4]}
        </a>
      ),
    );
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** The article size: the long-read pages (the problem, how it was built, the reflection). */
export const ARTICLE_TEXT = "text-[1.125rem] leading-[1.65] tracking-[-0.005em] text-foreground";

export function Markdown({ source, className, size = "lead" }: { source: string; className?: string; size?: "lead" | "body" | "article" }) {
  const blocks = source.split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  const article = size === "article";
  const p = article ? ARTICLE_TEXT : size === "lead" ? "text-[1.0625rem] leading-[1.55] tracking-[-0.01em]" : "text-body leading-[1.5]";
  return (
    <div className={cx("flex flex-col text-mid-black", article ? "gap-5" : "gap-4", className)}>
      {blocks.map((block, i) => {
        if (article && block.startsWith("## ")) {
          return (
            <h2 key={i} className="mt-8 text-[1.625rem] leading-[1.2] font-semibold tracking-[-0.02em] text-foreground first:mt-0">
              {block.slice(3)}
            </h2>
          );
        }
        if (article && block.startsWith("### ")) {
          return (
            <h3 key={i} className="mt-3 text-[1.1875rem] leading-[1.3] font-semibold text-foreground">
              {block.slice(4)}
            </h3>
          );
        }
        if (block.startsWith("## ")) {
          return (
            <h2 key={i} className="mt-4 font-mono text-label text-foreground uppercase">
              {block.slice(3)}
            </h2>
          );
        }
        const lines = block.split("\n");
        if (lines.every((l) => l.startsWith("|"))) {
          const cells = (l: string) => l.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
          const [head, ...rest] = lines.filter((l) => !/^\|[\s:|-]+\|$/.test(l)).map(cells);
          return (
            <div key={i} className="overflow-x-auto">
              {/* The Clarity table, as in EvalTable: onyx header, hairline rules, the first cell a row header. */}
              <table className="w-full min-w-[28rem] border-collapse text-left">
                <thead>
                  <tr className="bg-onyx text-ivory">
                    {head.map((c, j) => (
                      <th key={j} scope="col" className={cx("py-2.5 pr-3 font-mono text-label font-medium uppercase", j === 0 ? "pl-5" : "pl-3")}>
                        {inline(c)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rest.map((row, r) => (
                    <tr key={r} className="border-b border-rule">
                      {row.map((c, j) =>
                        j === 0 ? (
                          <th key={j} scope="row" className="py-3 pr-3 pl-5 align-top text-data font-normal text-foreground">
                            {inline(c)}
                          </th>
                        ) : (
                          <td key={j} className={cx(p, "py-3 pr-3 pl-3 align-top")}>
                            {inline(c)}
                          </td>
                        ),
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (lines.every((l) => l.startsWith("- "))) {
          return (
            <ul key={i} className="flex flex-col gap-2.5">
              {lines.map((l, j) => (
                <li key={j} className={cx(p, "relative pl-5")}>
                  <span aria-hidden="true" className="absolute top-[0.72em] left-0 h-px w-2.5 bg-onyx" />
                  {inline(l.slice(2))}
                </li>
              ))}
            </ul>
          );
        }
        return (
          <p key={i} className={p}>
            {inline(lines.join(" "))}
          </p>
        );
      })}
    </div>
  );
}
