import { Fragment, type ReactNode } from "react";
import { cx } from "./cx";

// Plain-language terms. A <Term> shows a quiet dotted underline; hover or focus shows a one-line
// definition. The words come from GLOSSARY.md at the repo root. `withTerms(text)` wraps every
// known term in a string, so agent words and work lines get the same help.

export interface TermDef {
  /** The name to show in a list. */
  name: string;
  /** One line, in plain words. */
  def: string;
  /** Lower-case forms to find in text, longest first. */
  match: string[];
}

export const TERMS: Record<string, TermDef> = {
  sell: { name: "Sell indication", def: "A seller's non-binding order: issuer, price per share, number of shares, share type and expiry date.", match: ["sell indications", "sell indication"] },
  buy: { name: "Buy indication", def: "A buyer's non-binding order for one issuer. Clarity also calls it a bid.", match: ["buy indications", "buy indication"] },
  fund: { name: "SPV or fund investment", def: "The buyer gets an interest in a fund (an SPV, special purpose vehicle) that holds the shares, not the shares themselves.", match: ["fund investment", "spv"] },
  direct: { name: "Direct investment", def: "The buyer gets the issuer's shares in their own name.", match: ["direct investment"] },
  rsu: { name: "RSU", def: "Restricted stock unit: shares an employer gives an employee, which vest over time.", match: ["rsus", "rsu"] },
  cashless: { name: "Cashless exercise", def: "The buyer pays the seller's option exercise cost and taxes. The exercise and the sale then close one after the other.", match: ["cashless exercise"] },
  rofr: { name: "ROFR", def: "Right of first refusal: the issuer or its investors can buy the shares at the matched price first.", match: ["rofr"] },
  qp: { name: "Qualified purchaser", def: "A higher eligibility level than accredited investor. Some sell indications require it.", match: ["qualified purchasers", "qualified purchaser"] },
  plus: { name: "ClarityPlus", def: "A tier for buyers with US$500,000 or more in closed volume in the last 12 months.", match: ["clarityplus"] },
  pps: { name: "PPS", def: "Price per share.", match: ["pps"] },
  suitability: { name: "Suitability flag", def: "A Canadian buyer who is not a permitted client. Compliance must look before anything goes ahead.", match: ["suitability flags", "suitability flag"] },
  needsLook: { name: "Needs a human look", def: "A large buyer whose notes the tool could not read with confidence. The rep sees the exact doubt.", match: ["needs a human look", "need a human look"] },
};

/** The terms the problem page lists, in order. */
export const READER_TERMS = ["sell", "buy", "fund", "rsu", "cashless", "rofr", "qp", "plus"] as const;

export function Term({ k, children, className }: { k: keyof typeof TERMS | string; children?: ReactNode; className?: string }) {
  const t = TERMS[k];
  if (!t) return <>{children}</>;
  return (
    <span
      tabIndex={0}
      className={cx("group/term relative cursor-help border-b border-dotted border-nickel outline-offset-1 focus-visible:outline-2", className)}
    >
      {children ?? t.name}
      <span
        role="tooltip"
        className="pointer-events-none absolute top-full left-0 z-30 mt-1.5 hidden w-[min(17rem,60vw)] rounded-xs bg-inverse px-2.5 py-1.5 text-left font-sans text-fine-print font-normal normal-case tracking-normal text-inverse-fg group-hover/term:block group-focus/term:block"
      >
        <span className="font-semibold">{t.name}.</span> {t.def}
      </span>
    </span>
  );
}

// One pattern for every term; words only (so "spv" does not match inside another word).
const INDEX: { form: string; key: string }[] = Object.entries(TERMS)
  .flatMap(([key, t]) => t.match.map((form) => ({ form, key })))
  .sort((a, b) => b.form.length - a.form.length);
const PATTERN = new RegExp(`\\b(${INDEX.map((x) => x.form.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\b`, "gi");

/**
 * The text with each known term wrapped in <Term>. Each term is marked once per call, so a
 * paragraph is not full of underlines. `skip` leaves out terms the reader already sees explained;
 * pass a Set to share it across calls.
 */
export function withTerms(text: string, skip: string[] | Set<string> = []): ReactNode {
  // A Set is shared and kept: a thread passes one, so each term is marked where it first appears.
  const used = skip instanceof Set ? skip : new Set(skip);
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(PATTERN)) {
    const key = INDEX.find((x) => x.form === m[0].toLowerCase())?.key;
    if (!key || used.has(key)) continue;
    used.add(key);
    out.push(text.slice(last, m.index), <Term key={`${key}-${m.index}`} k={key}>{m[0]}</Term>);
    last = (m.index ?? 0) + m[0].length;
  }
  if (!out.length) return text;
  out.push(text.slice(last));
  return out.map((x, i) => <Fragment key={i}>{x}</Fragment>);
}
