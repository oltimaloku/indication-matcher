import type { Metadata } from "next";
import { readCopy } from "@/content/load";
import { EvalTable } from "@/components/presentation/EvalTable";
import { loadEval, loadScenarios } from "@/components/presentation/evalResults";
import { FlowDiagram } from "@/components/presentation/FlowDiagram";
import { Markdown } from "@/components/presentation/Markdown";
import { ArticleBody, PresentationFrame } from "@/components/presentation/PresentationFrame";
import { ScenarioList } from "@/components/presentation/ScenarioList";
import { StepNav } from "@/components/presentation/StepNav";
import { DESK_HREF } from "@/components/presentation/steps";
import { ClassifyExample, DataExample, ExtractExample, PickExample } from "@/components/presentation/BuiltExamples";
import { pageTitle } from "@/lib/product";

export const metadata: Metadata = {
  title: pageTitle("How it was built"),
};


// Step 3: one article. The flow diagram is the map; then the data, extraction, classification, how the
// candidates are picked (each with a real example), the agent, the MCP servers, inside Clarity, the evals. Words: src/content/how-it-works.md. Numbers: backend/data/eval_results.json and
// backend/data/scenarios.json, read when the site is built.
export default function HowItWorksPage() {
  const { meta, parts } = readCopy("how-it-works");
  const e = loadEval();
  const scenarios = loadScenarios();
  return (
    <PresentationFrame
      step={3}
      footer={<StepNav back={{ href: DESK_HREF, label: "Back to the desk" }} next={{ href: "/reflection", label: meta.continue ?? "Continue" }} />}
    >
      <ArticleBody eyebrow={meta.eyebrow} title={meta.headline ?? "How it was built"}>
        <Markdown source={parts[0] ?? ""} size="article" />
        <div className="mt-8">
          <FlowDiagram />
        </div>

        <Part source={parts[1]}>
          <DataExample />
        </Part>
        <Part source={parts[2]}>
          <ExtractExample />
        </Part>
        <Part source={parts[3]}>
          <ClassifyExample />
        </Part>
        <Part source={parts[4]}>
          <PickExample />
        </Part>
        <Part source={parts[5]} />
        <Part source={parts[6]} />
        <Part source={parts[7]} />

        <section aria-labelledby="evals" className="mt-16">
          <Markdown source={parts[8] ?? ""} size="article" />
          <div className="mt-8">
            <EvalTable e={e} />
          </div>
          <p className="mt-3 text-fine-print text-mid-black">
            Round {e.round}, run on {e.runAt.slice(0, 10)}. Six scenarios, one live run each.
          </p>

          <h3 className="mt-12 text-[1.1875rem] leading-[1.3] font-semibold text-foreground">The six scenarios</h3>
          <p className="mt-2 mb-5 text-body text-mid-black">
            Each scenario has one planted hard case. The numbers on the right are the checks passed before and after the rep answers. Open a row to
            read the case.
          </p>
          <ScenarioList rows={scenarios} />

          <Markdown source={parts[9] ?? ""} size="article" className="mt-12" />
        </section>

      </ArticleBody>
    </PresentationFrame>
  );
}

/** One section of the article: its words, then its real example. */
function Part({ source, children }: { source?: string; children?: React.ReactNode }) {
  if (!source) return null;
  return (
    <section className="mt-16">
      <Markdown source={source} size="article" />
      {children}
    </section>
  );
}
