// Reads the presentation's Markdown copy from this folder. Server-only: it runs when the
// site is built (and in dev), so the owner edits words in the .md files, not in components.
import { readFileSync } from "node:fs";
import path from "node:path";

export interface Copy {
  /** The key: value lines between the opening "---" lines. */
  meta: Record<string, string>;
  /** The body with HTML comments removed, split on lines that are exactly "+++". */
  parts: string[];
  /** True while the front matter says "status: draft". */
  draft: boolean;
}

const DIR = path.join(process.cwd(), "src", "content");

export function readCopy(name: "welcome" | "problem" | "how-it-works" | "reflection" | "writeup"): Copy {
  const raw = readFileSync(path.join(DIR, `${name}.md`), "utf8").replace(/\r\n/g, "\n");
  const meta: Record<string, string> = {};
  let body = raw;
  const fm = raw.match(/^---\n([\s\S]*?)\n---\n?/);
  if (fm) {
    for (const line of fm[1].split("\n")) {
      const i = line.indexOf(":");
      if (i > 0) meta[line.slice(0, i).trim()] = line.slice(i + 1).trim();
    }
    body = raw.slice(fm[0].length);
  }
  body = body.replace(/<!--[\s\S]*?-->/g, "");
  const parts = body.split(/\n\+\+\+\n/).map((p) => p.trim());
  return { meta, parts, draft: meta.status?.toLowerCase() === "draft" };
}
