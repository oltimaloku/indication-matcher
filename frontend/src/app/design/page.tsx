import type { Metadata } from "next";
import type { ReactNode } from "react";
import {
  Badge,
  Button,
  Card,
  ClarityPlusBadge,
  ComplianceBadge,
  ConfidenceMeter,
  CoverageBar,
  RoutingBadge,
  ShareTypeBadge,
  SpanHighlighter,
  Stat,
  StatGroup,
  Term,
  TextLink,
  Wordmark,
  withTerms,
} from "@/components/ui";
import { formatChange, formatPps, formatUsdCompact } from "@/lib/format";
import { Swatch, TableDemo } from "./ClientDemos";
import { ConversationDemos } from "./ConversationDemos";
import { PRODUCT_NAME } from "@/lib/product";
import {
  SYNTHETIC_NOTICE,
  coverage,
  coverageTarget,
  sellIndicationSpans,
  sellIndicationText,
} from "./sample-data";

export const metadata: Metadata = { title: `Design system · ${PRODUCT_NAME}` };

const swatches: Array<{ group: string; items: Array<[string, string]> }> = [
  {
    group: "Surfaces",
    items: [
      ["--cl-ivory", "Page canvas (body)"],
      ["--cl-background", "Cards, table cells"],
      ["--cl-parchment", "Quiet band"],
      ["--cl-platinum", "Hover wash, selected row"],
      ["--cl-silver", "Muted fill, tags, tab track"],
    ],
  },
  {
    group: "Ink and lines",
    items: [
      ["--cl-onyx", "Text, primary, table header"],
      ["--cl-mid-black", "Muted text, primary hover"],
      ["--cl-nickel", "Inactive text, row rules"],
      ["--cl-zinc", "Hairline borders"],
    ],
  },
  {
    group: "Feedback",
    items: [
      ["--cl-success-bg", "Pass, shortlisted fill"],
      ["--cl-success-fg", "Pass text"],
      ["--cl-warning-bg", "Needs a look fill"],
      ["--cl-warning-fg", "Needs a look text, mid meter"],
      ["--cl-error-bg", "Fail, excluded fill"],
      ["--cl-destructive", "Fail text, danger button"],
      ["--cl-destructive-hover", "Danger button hover"],
      ["--cl-info-bg", "Extracted span fill"],
      ["--cl-info-fg", "Info text"],
    ],
  },
  {
    group: "Brand accents (sparingly)",
    items: [
      ["--cl-jade-dark", "The one coloured number"],
      ["--cl-jade", "Brand jade"],
      ["--cl-jade-bg", "Jade band"],
      ["--cl-cobalt-bg", "Cobalt band"],
      ["--cl-gold-bg", "Gold band"],
      ["--cl-copper-bg", "Copper band"],
      ["--cl-chart-blue", "Chart line"],
      ["--cl-focus-ring", "3px control focus ring"],
      ["--cl-chart-green-4", "Coverage segment 1"],
      ["--cl-chart-green-3", "Coverage segment 2"],
      ["--cl-chart-green-2", "Coverage segment 3"],
      ["--cl-chart-green-1", "Coverage segment 4"],
      ["--cl-cobalt", "Selection"],
      ["--cl-gold", "Brand gold"],
      ["--cl-copper", "Brand copper"],
    ],
  },
  {
    group: "Brand steps, tags and chart (measured, mostly unused by the desk)",
    items: [
      ["--cl-cobalt-dark", "Cobalt dark"],
      ["--cl-gold-dark", "Gold dark"],
      ["--cl-copper-dark", "Copper dark"],
      ["--cl-copper-light", "Copper light"],
      ["--cl-tag-purple", "Tag purple (the only new tag fill)"],
      ["--cl-chart-green-5", "Chart green, onyx step"],
      ["--cl-chart-price-start", "Price gradient start"],
      ["--cl-chart-price-mid", "Price gradient mid"],
      ["--cl-chart-price-end", "Price gradient end"],
      ["--cl-input", "Input border (= nickel)"],
      ["--cl-input-hover", "Input and row hover wash"],
      ["--cl-destructive-focus-ring", "Danger control focus ring"],
      ["--cl-scrim", "Modal backdrop"],
    ],
  },
];

const typeRows: Array<{ token: string; className: string; sample: string; spec: string }> = [
  { token: "text-display · serif", className: "font-serif text-display", sample: "Clarity moves capital.", spec: "73px / 0.94 / 300 / -0.04em" },
  { token: "text-title", className: "text-title", sample: "Northwind Robotics", spec: "64px / 1.02 / 400 / -0.04em" },
  { token: "text-h1 · serif", className: "font-serif text-h1", sample: "Sell indication matcher", spec: "45px / 0.94 / 300 / -0.04em" },
  { token: "text-h2", className: "text-h2", sample: "Buyers for this sell indication", spec: "40px / 1.06 / 400 / -0.02em" },
  { token: "text-h3", className: "text-h3", sample: "Draft introduction", spec: "28px / 1.1 / 400 / -0.03em" },
  { token: "text-section", className: "text-section", sample: "Northwind Robotics stock price", spec: "24px / 1.1 / 600 / -0.03em" },
  { token: "text-kpi", className: "text-kpi tabular", sample: "$82.50", spec: "36px / 1.25 / 500" },
  { token: "text-data · mono", className: "font-mono text-data tabular", sample: "$1,485,000   18,000   +5.19%", spec: "16px / 1.5 / 500, tabular" },
  { token: "text-data", className: "text-data", sample: "Halden Secondary Partners", spec: "16px / 1.5 / 500" },
  { token: "text-body", className: "text-body", sample: "Direct investment only, partial fill is fine. ROFR applies.", spec: "14px / 1.3 / 400 / -0.02em" },
  { token: "text-eyebrow", className: "text-eyebrow", sample: "Institutional Markets", spec: "14px / 1.1 / 700" },
  { token: "text-cta", className: "text-cta", sample: "Approve draft", spec: "14px / 1.1 / 500" },
  { token: "text-tag", className: "text-tag", sample: "ClarityPlus · Shortlisted", spec: "12px / 1.1 / 600" },
  { token: "text-label · mono", className: "font-mono text-label uppercase", sample: "Clarity Price · Highest bid · Lowest ask", spec: "12px / 16px / 500, uppercase" },
  { token: "text-fine-print", className: "text-fine-print text-muted-fg", sample: "Indications of interest are non-binding. Synthetic sample.", spec: "12px / 1.5 / 400" },
];

// Rule above (1px nickel, as on Clarity's company pages), then 54px of space.
function Section({ id, title, note, children }: { id: string; title: string; note?: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="grid gap-6 border-t border-rule pt-section pb-section md:grid-cols-[14rem_1fr]">
      <div>
        <h2 id={id} className="text-section">{title}</h2>
        {note ? <p className="mt-2 text-body text-muted-fg">{note}</p> : null}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

export default function DesignPage() {
  return (
    <div className="mx-auto w-full max-w-[1280px] px-5 pb-24">
      <header className="flex flex-wrap items-center justify-between gap-4 py-4">
        <div className="flex items-baseline gap-3">
          <Wordmark />
          <span className="text-body text-muted-fg">Institutional Markets · {PRODUCT_NAME}</span>
        </div>
        <Badge tone="outline">Internal rep tool · Non-advisory</Badge>
      </header>

      <div className="py-12">
        <p className="font-mono text-label text-muted-fg uppercase">Design system</p>
        <h1 className="mt-3 font-serif text-display">Clarity, for the desk.</h1>
        <p className="mt-5 max-w-2xl text-data font-normal text-mid-black">
          Tokens and primitives measured from clarity.com on 27 Nov 2026. Rules live in
          <code className="mx-1 font-mono text-label">frontend/DESIGN.md</code>; values live in
          <code className="mx-1 font-mono text-label">clarity-tokens.css</code>. {SYNTHETIC_NOTICE}
        </p>
      </div>

      <Section id="colour" title="Colour" note="Ivory canvas, onyx ink, grey hairlines. Colour is rare: price changes stay in onyx. The values printed are read from the live CSS.">
        <div className="flex flex-col gap-8">
          {swatches.map((g) => (
            <div key={g.group}>
              <h3 className="mb-3 font-mono text-label uppercase">{g.group}</h3>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {g.items.map(([token, note]) => (
                  <Swatch key={token} token={token} note={note} />
                ))}
              </div>
            </div>
          ))}
        </div>
      </Section>

      <Section id="type" title="Type" note="Roobert for UI, Roobert SemiMono for labels and numbers, Bureau Serif for display. Free stand-ins: Manrope, IBM Plex Mono, Newsreader.">
        <div className="flex flex-col">
          {typeRows.map((t) => (
            <div key={t.token} className="grid items-baseline gap-2 border-b border-zinc py-4 md:grid-cols-[11rem_1fr_13rem]">
              <code className="font-mono text-label text-muted-fg">{t.token}</code>
              <p className={`${t.className} min-w-0 truncate`}>{t.sample}</p>
              <span className="font-mono text-label text-muted-fg md:text-right">{t.spec}</span>
            </div>
          ))}
        </div>
      </Section>

      <Section id="shape" title="Shape and lines" note="Square corners, 1px hairlines, no shadows anywhere.">
        <div className="flex flex-wrap gap-6">
          {[
            ["rounded-none", "0px · buttons, CTAs"],
            ["rounded-xs", "2px · cards, tabs"],
            ["rounded-sm", "4px · tags, badges"],
          ].map(([cls, label]) => (
            <div key={cls} className="flex flex-col items-start gap-2">
              <div className={`size-20 border border-onyx bg-background ${cls}`} />
              <code className="font-mono text-label">{cls}</code>
              <span className="text-fine-print text-muted-fg">{label}</span>
            </div>
          ))}
          <div className="flex flex-col gap-3">
            <div className="w-56 border-t border-zinc pt-1 font-mono text-label">border-zinc · card hairline</div>
            <div className="w-56 border-t border-rule pt-1 font-mono text-label">border-rule · table row</div>
            <div className="w-56 border-t border-rule pt-1 font-mono text-label">border-rule · section rule, 54px below</div>
            <div className="w-56 border-t border-onyx pt-1 font-mono text-label">border-onyx · secondary button only</div>
          </div>
        </div>
      </Section>

      <Section id="buttons" title="Button and TextLink" note="Primary is the onyx CTA. One primary per view. The arrow form is Clarity's split CTA: hover it to see the label widen and the divider grow.">
        <div className="flex flex-col gap-4">
          {(["sm", "md", "lg"] as const).map((size) => (
            <div key={size} className="flex flex-wrap items-center gap-3">
              <Button size={size} arrow>Approve draft</Button>
              <Button size={size} variant="secondary">Edit draft</Button>
              <Button size={size} variant="ghost">Skip buyer</Button>
              <Button size={size} variant="danger">Flag for compliance</Button>
              <Button size={size} disabled>Disabled</Button>
              <span className="font-mono text-label text-muted-fg uppercase">size {size}</span>
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-6">
            <TextLink href="#buttons" arrow>Log in</TextLink>
            <TextLink href="#buttons" className="font-medium">Nav link</TextLink>
            <TextLink href="#buttons" variant="underline" className="text-fine-print text-mid-black">FINRA BrokerCheck</TextLink>
            <span className="font-mono text-label text-muted-fg uppercase">TextLink: arrow, plain, underline</span>
          </div>
        </div>
      </Section>

      <Section id="badges" title="Badge" note="Every badge carries a glyph or words, never colour alone.">
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <ClarityPlusBadge />
            <Badge>Clarity Liquidity Index</Badge>
            <Badge tone="outline">Direct investment</Badge>
            <Badge tone="outline">Fund investment</Badge>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <RoutingBadge status="shortlisted" />
            <RoutingBadge status="needs_review" />
            <RoutingBadge status="excluded" />
            <RoutingBadge status="not_a_fit" />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ComplianceBadge pass>No recommendation</ComplianceBadge>
            <ComplianceBadge pass>Risk disclosure included</ComplianceBadge>
            <ComplianceBadge pass={false}>Return projection found</ComplianceBadge>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(["gray", "red", "blue", "green", "amber", "orange", "teal", "purple"] as const).map((tone) => (
              <Badge key={tone} tone={tone}>{tone}</Badge>
            ))}
            <span className="font-mono text-label text-muted-fg uppercase">tag tones: categories, not status</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(["Common", "Preferred", "Vested options", "RSUs", "Fund units"] as const).map((t) => (
              <ShareTypeBadge key={t} type={t} />
            ))}
          </div>
        </div>
      </Section>

      <Section id="cards" title="Card and Stat" note="Cards are a hairline box. Stats use the mono label and plain-ink values. Left and right cards use the two StatGroup variants: hairline dividers (desk) and Clarity's single top rule.">
        <div className="grid gap-4 lg:grid-cols-2">
          <Card eyebrow="Sell indication · synthetic" title="Northwind Robotics · Common" aside={<Badge tone="outline">ROFR applies</Badge>}>
            <StatGroup className="-mx-5 mb-0 border-b-0">
              <Stat label="Ask PPS" value={formatPps(82.5)} />
              <Stat label="Quantity" value="18,000" />
              <Stat label="Total" value={formatUsdCompact(1_485_000)} />
            </StatGroup>
          </Card>
          <Card eyebrow="Clarity Price · synthetic" title="Reference" padding="md">
            <StatGroup variant="clarity" className="-mx-5 -mb-5">
              <Stat size="lg" label="Clarity Price" value={formatPps(79.9)} sub={`${formatChange(5.19)} · 30 days`} />
              <Stat size="lg" label="Spread to ask" value={formatChange(3.25)} sub="ask vs Clarity Price" />
            </StatGroup>
          </Card>
          <Card
            eyebrow="Buy indication · synthetic"
            title="Halden Secondary Partners"
            aside={<ClarityPlusBadge />}
            className="lg:col-span-2"
          >
            <StatGroup className="-mx-5 border-b-0">
              <Stat label="Max PPS" value={formatPps(85)} />
              <Stat label="Ticket" value={formatUsdCompact(600_000)} />
              <Stat label="Structure" value="Direct investment" />
              <Stat label="Also takes" value="Fund investment" />
            </StatGroup>
          </Card>
        </div>
      </Section>

      <Section id="meter" title="ConfidenceMeter" note="0 to 1 in, whole percent out. Ink above high, gold-brown between, red below low. Ticks mark the thresholds.">
        <div className="flex max-w-xl flex-col gap-3">
          <ConfidenceMeter label="issuer_interest" value={0.97} />
          <ConfidenceMeter label="structure_fit" value={0.88} />
          <ConfidenceMeter label="price_fit" value={0.72} />
          <ConfidenceMeter label="readiness" value={0.48} />
          <ConfidenceMeter label="custom 0.5 / 0.9" value={0.86} low={0.5} high={0.9} />
        </div>
      </Section>

      <Section id="spans" title="SpanHighlighter" note="Hover or tab to a highlight to see the field and confidence. Gold means below 70%.">
        <Card eyebrow="Seller message · synthetic" padding="lg">
          <SpanHighlighter text={sellIndicationText} spans={sellIndicationSpans} />
        </Card>
      </Section>

      <Section id="term" title="Term" note="A plain-language definition on hover and focus. withTerms(text) wraps every known term in a string, once each.">
        <p className="max-w-2xl text-body leading-6">
          {withTerms("The seller asks for a cashless exercise, so the buyer pays the exercise cost. Some buyers take only an SPV, and some refuse RSUs. A ClarityPlus buyer may still need a human look.")}
        </p>
        <p className="mt-3 text-body">
          By hand: <Term k="rofr">ROFR</Term> and <Term k="qp" />.
        </p>
      </Section>

      <Section id="coverage" title="CoverageBar" note="How shortlisted buyers fill a sell indication, against its size.">
        <div className="flex max-w-3xl flex-col gap-8">
          <CoverageBar label="Partial-fill coverage" target={coverageTarget} segments={coverage} />
          <CoverageBar label="Partial-fill coverage · short" target={coverageTarget} segments={coverage.slice(0, 2)} />
        </div>
      </Section>

      <Section id="table" title="Tabs and DataTable" note="Segmented tabs filter the table. Click a row or use arrows and Enter. Headers with ↕ sort.">
        <TableDemo />
      </Section>

      <Section id="talk" title="Talking at any time" note="The rep can type whenever: a held message waits for the agent's next stop. Rep statements and call outcomes sit in the thread with a left rule and a mono label naming whose words they are. A what-if is always marked as not the real terms.">
        <ConversationDemos />
      </Section>
    </div>
  );
}
