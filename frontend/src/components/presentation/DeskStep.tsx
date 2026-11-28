"use client";

import { useState } from "react";
import { ChatDesk } from "@/components/chat/ChatDesk";
import { PresentationFrame } from "./PresentationFrame";
import { StepNav } from "./StepNav";
import { STEPS } from "./steps";

/**
 * Step 2: worker M's chat in its framed mode, inside the presentation frame. When the rep
 * finalizes the report (M's onReportAccepted), the frame's footer offers step 3. The footer
 * does not take focus: the report focuses its own heading.
 */
export function DeskStep() {
  const [accepted, setAccepted] = useState(false);
  const next = STEPS[2];
  return (
    <PresentationFrame
      step={2}
      fill
      footer={accepted ? <StepNav focus={false} next={{ href: next.href, label: next.label }} /> : undefined}
    >
      <ChatDesk framed onReportAccepted={() => setAccepted(true)} />
    </PresentationFrame>
  );
}
