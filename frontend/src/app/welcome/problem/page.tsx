import type { Metadata } from "next";
import { readCopy } from "@/content/load";
import { Markdown } from "@/components/presentation/Markdown";
import { ArticleBody, PresentationFrame } from "@/components/presentation/PresentationFrame";
import { StepNav } from "@/components/presentation/StepNav";
import { DESK_HREF } from "@/components/presentation/steps";
import { pageTitle } from "@/lib/product";

export const metadata: Metadata = {
  title: pageTitle("The problem"),
};

// Step 1, second half: the problem, my assumptions, what the prototype does and how it works.
// One column, top to bottom. Words: src/content/problem.md.
export default function ProblemPage() {
  const { meta, parts } = readCopy("problem");
  return (
    <PresentationFrame
      step={1}
      footer={<StepNav back={{ href: "/welcome" }} next={{ href: DESK_HREF, label: meta.continue ?? "Continue" }} />}
    >
      <ArticleBody eyebrow={meta.eyebrow} title={meta.headline ?? "The problem"}>
        <Markdown source={parts[0] ?? ""} size="article" />
      </ArticleBody>
    </PresentationFrame>
  );
}
