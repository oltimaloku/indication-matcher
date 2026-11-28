import type { Metadata } from "next";
import { readCopy } from "@/content/load";
import { Markdown } from "@/components/presentation/Markdown";
import { ArticleBody, PresentationFrame } from "@/components/presentation/PresentationFrame";
import { StepNav } from "@/components/presentation/StepNav";
import { GitHubButton } from "@/components/presentation/GitHubButton";
import { pageTitle, REPO_NAME, REPO_URL } from "@/lib/product";

export const metadata: Metadata = {
  title: pageTitle("Write-up"),
};

// Step 4: only what the assignment asks for. First the write-up (src/content/writeup.md, a copy of docs/WRITEUP.md
// made by scripts/sync-data.mjs), then the one-paragraph reflection (src/content/reflection.md).
export default function ReflectionPage() {
  const { meta, parts } = readCopy("reflection");
  // The write-up's own title is dropped: the page heading names it.
  const writeup = (readCopy("writeup").parts[0] ?? "").replace(/^# .*\n+/, "");
  return (
    <PresentationFrame step={4} footer={<StepNav back={{ href: "/how-it-works" }} next={{ href: "/welcome", label: "Start again" }} />}>
      <ArticleBody eyebrow={meta.eyebrow} title={meta.headline ?? "Write-up"}>
        <Markdown source={writeup} size="article" />
        <section className="mt-16">
          <Markdown source={"## Reflection\n\n" + (parts[0] ?? "")} size="article" />
        </section>
        <section aria-label="The code" className="mt-12 border-t border-zinc pt-8">
          <GitHubButton href={REPO_URL} repo={REPO_NAME} />
        </section>
      </ArticleBody>
    </PresentationFrame>
  );
}
