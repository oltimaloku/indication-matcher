import type { Metadata } from "next";
import { pageTitle } from "@/lib/product";
import { DeskStep } from "@/components/presentation/DeskStep";

export const metadata: Metadata = {
  title: pageTitle("The desk"),
};

// Step 2: worker M's chat, inside the presentation frame. On a recording of a real run by
// default, or on the live agent. Finalizing the report offers step 3.
export default function DeskPage() {
  return <DeskStep />;
}
