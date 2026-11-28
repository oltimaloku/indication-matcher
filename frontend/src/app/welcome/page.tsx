import type { Metadata } from "next";
import { readCopy } from "@/content/load";
import { PresentationFrame, presentationStyles as s } from "@/components/presentation/PresentationFrame";
import { StepNav } from "@/components/presentation/StepNav";
import { WelcomeBackdrop } from "@/components/presentation/WelcomeBackdrop";
import { cx } from "@/components/ui";
import { PRODUCT_LINE, PRODUCT_NAME, pageTitle } from "@/lib/product";

export const metadata: Metadata = {
  title: pageTitle("Welcome"),
  description: `${PRODUCT_LINE} A prototype built for Clarity's AI Builder take-home.`,
};

// Step 1, first half. The name is in src/lib/product.ts. Other words: src/content/welcome.md.
export default function WelcomePage() {
  const { meta } = readCopy("welcome");
  return (
    <PresentationFrame step={1} fineprint={false} footer={<StepNav next={{ href: "/welcome/problem", label: meta.continue ?? "Continue" }} />}>
      <div className="relative flex flex-1 flex-col">
        <WelcomeBackdrop />
        <div className="relative mx-auto flex w-full max-w-[1280px] flex-1 flex-col justify-center px-5 py-16 md:px-10">
          <h1 className={cx(s.enter, "max-w-[11ch] font-serif text-[clamp(3.5rem,11vw,9.5rem)] leading-[0.92] font-light tracking-[-0.045em] text-foreground")}>
            {PRODUCT_NAME}
          </h1>
          <p className={cx(s.enterLate, "mt-8 max-w-[34ch] text-[1.25rem] leading-[1.4] text-foreground md:mt-10 md:text-[1.5rem]")}>{PRODUCT_LINE}</p>
        </div>
      </div>
    </PresentationFrame>
  );
}
