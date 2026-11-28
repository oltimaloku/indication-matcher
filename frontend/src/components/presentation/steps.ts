// The four steps of the guided flow. The passcode screen comes before step 1 and has no number.

export const STEPS = [
  { n: 1, label: "Welcome", href: "/welcome" },
  { n: 2, label: "The desk", href: "/desk" },
  { n: 3, label: "How it was built", href: "/how-it-works" },
  { n: 4, label: "Write-up", href: "/reflection" },
] as const;

export type StepNumber = (typeof STEPS)[number]["n"];

export const DESK_HREF = STEPS[1].href;
