import { redirect } from "next/navigation";

// The guided flow starts at the passcode (which steps aside when none is needed), then the
// welcome. The chat itself is step 2, at /desk.
export default function Home() {
  redirect("/passcode");
}
