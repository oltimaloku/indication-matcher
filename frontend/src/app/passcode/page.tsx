import type { Metadata } from "next";
import { PasscodeForm } from "./PasscodeForm";
import { pageTitle } from "@/lib/product";

export const metadata: Metadata = {
  title: pageTitle("Passcode"),
};

// Step 0: one field, one button. It opens the welcome as soon as the server lets it.
export default function PasscodePage() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-ivory px-5">
      <PasscodeForm />
    </main>
  );
}
