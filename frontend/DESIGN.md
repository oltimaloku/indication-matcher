# Design rules: Indication Matcher

Three things must agree: this file (the rules), `src/styles/clarity-tokens.css` (the tokens), and `/design` (the rules rendered). Change all three together.

Every value below was measured on clarity.com on 27 Nov 2026, then re-measured independently the same day (home, /private-market-access, /clarity-liquidity-index, /buy-and-sell-pre-ipo-stock, two company pages). The method was `getComputedStyle` in a browser at 1440×900, plus the site's own `--ds-*` custom properties on `:root` and its stylesheet rules. No Clarity font, logo or image is in this repository.

## Five rules

1. **Ivory canvas, onyx ink, grey hairlines.** Colour is rare. On the C50 index page, all 47 price changes, positive and negative, are printed in onyx. Keep numbers in ink. Use colour only for status (badges, meter bands), and always pair it with a glyph or a word.
2. **Square corners, no shadows.** Buttons have radius 0, cards and tabs 2px, tags 4px. No element on any page measured had a computed `box-shadow` (the stylesheet carries an unused `hover:shadow-md` rule), so the theme deletes Tailwind's shadow scale.
3. **Numbers are mono and tabular.** Use `font-mono tabular` for PPS, dollar amounts, share counts and percents, right-aligned in tables.
4. **Labels are mono uppercase at 12px**, as Clarity labels "CLARITY PRICE" and table headers.
5. **Use tokens only.** The theme removes Tailwind's default palette, so `bg-blue-500` does not exist. Use the names below.

## Colour tokens

| Tailwind name | CSS var | Value | Measured from |
|---|---|---|---|
| `ivory` | `--cl-ivory` | `#fffaf4` | `body` background on every page; `--color-ivory` |
| `background` | `--cl-background` | `#fffdfa` | `--ds-color-background`; table cells on /browse-companies/lambda-stock |
| `parchment` | `--cl-parchment` | `#f5eee2` | `--ds-color-background-dark` |
| `platinum` | `--cl-platinum` | `#f0f0f0` | `--ds-color-outline-hover`, `--ds-color-secondary-hover` |
| `silver` / `muted` | `--cl-silver` | `#e3e3e3` | Segmented-control track and tag fill on the Lambda page; `--ds-color-muted` |
| `onyx` / `foreground` / `primary` / `inverse` | `--cl-onyx` | `#282424` | Body text; CTA fill; table header fill on the Lambda and C50 pages |
| `mid-black` / `muted-fg` / `primary-hover` | `--cl-mid-black` | `#575757` | `--ds-typography-text-muted`; `hover:bg-primary-hover` rule. **Deliberate difference:** Clarity's own `--color-muted-fg` is `#909090` (nickel); here `muted-fg` is the darker `#575757` because `#909090` on ivory is about 3:1 contrast, too low for 12px text. |
| `nickel` / `inactive` / `rule` / `input` | `--cl-nickel` | `#909090` | Lambda table row `border-bottom`; the 1px section rule on company pages; `--ds-color-input`. The "AS OF" line is onyx in the glance block and mid-black under the price, not nickel |
| `zinc` / `border` | `--cl-zinc` | `#bababa` | `--ds-color-border`; C50 row rules; sector cards on /buy-and-sell-pre-ipo-stock |
| `destructive` / `error-fg` | `--cl-destructive` | `#c3311d` | `--ds-color-destructive` |
| `destructive-hover` | `--cl-destructive-hover` | `#9a2513` | `--ds-color-destructive-hover` |
| `error` | `--cl-error-bg` | `#f7d5cf` | `--ds-color-error` |
| `success` / `success-fg` | `--cl-success-bg` / `--cl-success-fg` | `#e4ffed` / `#09532e` | `--ds-color-success(-foreground)` |
| `warning` / `warning-fg` | `--cl-warning-bg` / `--cl-warning-fg` | `#fff7c5` / `#856300` | `--ds-color-warning(-foreground)` |
| `info` / `info-fg` | `--cl-info-bg` / `--cl-info-fg` | `#dbf8ff` / `#295a65` | `--ds-color-information(-foreground)` |
| `jade-dark` | `--cl-jade-dark` | `#0f9251` | The only coloured number seen: "+275.54% ALL TIME" on the Lambda page |
| `jade`, `jade-bg` | `--cl-jade`, `--cl-jade-bg` | `#aaf0c0`, `#09532e` | Brand palette; the jade band on the home page |
| `cobalt`, `cobalt-bg` | `--cl-cobalt`, `--cl-cobalt-bg` | `#9ddfee`, `#295a65` | Brand palette; a home-page band |
| `gold`, `gold-bg` | `--cl-gold`, `--cl-gold-bg` | `#ffe56f`, `#856300` | Brand palette |
| `copper`, `copper-bg` | `--cl-copper`, `--cl-copper-bg` | `#f29a68`, `#6b2c00` | "C50" mark; copper band on the home page |
| `chart-blue` | `--cl-chart-blue` | `#0ea8cc` | `--ds-color-chart-blue` |
| `chart-green-1…5` | `--cl-chart-green-1…5` | `#aaf0c0` `#85b394` `#597863` `#3b5142` `#282424` | `--ds-color-chart-green-1…5` |
| `chart-price-start/mid/end` | `--cl-chart-price-*` | `#026232` `#ffe56f` `#f29a68` | `--ds-color-chart-price-*`: the price gradient. Not used yet |
| `cobalt-dark`, `gold-dark`, `copper-dark`, `copper-light` | `--cl-*-dark`, `--cl-copper-light` | `#5facbe` `#dbb300` `#a65416` `#ffdbbf` | `--ds-color-branded-*-dark` and `-light`. Not used yet |
| `tag-gray/red/blue/green/amber/orange/teal/purple` | `--cl-tag-purple`, rest alias existing tokens | purple `#ede9fe`; the others equal silver, error, cobalt, jade, gold, copper, info | `--ds-color-tag-*`. `Badge` tones `gray`…`purple` use them for categories, never status |
| `input-hover` | `--cl-input-hover` | `#f0f0f0` | `--ds-color-input-hover`; also the table row hover (`bg-secondary-hover`) |
| `destructive-focus-ring`, `scrim` | `--cl-destructive-focus-ring`, `--cl-scrim` | `#dc262633`, `#0003` | `--ds-color-destructive-focus-ring`, `--ds-color-scrim`. Not used yet |
| `focus-ring` | `--cl-focus-ring` | `#a3a3a380` | `--ds-color-focus-ring` (3px ring on controls) |
| (outline) | `--cl-focus-outline` | onyx | Site rule `:focus-visible { outline: 2px solid var(--focus-ring) [= onyx]; outline-offset: 2px }`. Sortable table headers instead use a 3px inset outline (`-outline-offset-3`) in `focus-ring` |

## Type

**Families.** The site's `body` default is Bureau Serif (14px); its components set Roobert explicitly. This tool sets Roobert on `body`, so unstyled text is sans, not serif. Clarity uses three commercial faces: **Roobert** for UI and headings, **Roobert SemiMono** for labels and numbers, and **Bureau Serif** (`stkBureauSerif`) for display headlines. Each stack names Clarity's face first, so it renders wherever the face is installed. The free face after it is loaded with `next/font/google`.

| Role | Stack | Free fallback, and why |
|---|---|---|
| `font-sans` | `"Roobert", Manrope, ui-sans-serif, system-ui` | **Manrope.** Measured width of the sample "Sell indication 1,234,567.89 PPS $48.82" at 16px: Roobert 282.0px (on clarity.com), Manrope 283.1px (+0.4%). The other candidates: Hanken Grotesk 279.6, Instrument Sans 278.8, Schibsted 286.6, Inter 299.0, Space Grotesk 298.1. Manrope has a real `tnum` feature (proportional "1111" 49.9px; tabular 79.4px, the same as "0000") and weights 200 to 800. |
| `font-mono` | `"Roobert SemiMono", "IBM Plex Mono", ui-monospace` | **IBM Plex Mono** (400 and 500). Quiet shapes, with weight 500 as used on the site. Roobert SemiMono is not a true monospace. At 500 / 16px on a Lambda page: "0" is 10.13px, "1" 8.37px, "W" 12.4px, "i" 7.7px, and "$1,234,567.89 +5.19% -26.50%" is 255.7px. Plex Mono is 9.6px per character, so the same string is 268.8px (+5.1%). Digit-heavy text in Plex runs about 5% wider. No candidate free face was measured, so Plex stays. Manrope re-measured: 283.1px vs Roobert 282.1px for the mixed sample (+0.4%), but 220.9px vs 212.2px for an all-number sample (+4.1%). |
| `font-serif` | `"Bureau Serif", Newsreader, ui-serif, Georgia` | **Newsreader** (300 and 400). Sample width 278.6px against Bureau Serif's 283.0px (−1.6%). It also has a light 300 cut, matching the site's light display weight. Use it for display only. |

The stacks live in `--cl-font-sans`, `--cl-font-mono` and `--cl-font-serif` and map to `font-sans`, `font-mono` and `font-serif`. Use `tabular` (a utility defined in `globals.css`) for tabular figures.

**Scale.** Utilities `text-<name>` set size, line height, tracking and weight together.

| Token | Size / line height / weight / tracking | Measured from |
|---|---|---|
| `text-display` | 73px / 0.94 / 300 / −0.04em | `--text-display`; serif h1 on /private-market-access, 70px at 1440 wide |
| `text-title` | 64px / 1.02 / 400 / −0.04em | h1 "Lambda stock" |
| `text-h1` | 45px / 0.94 / 300 / −0.04em | `--text-h1` (serif) |
| `text-h2` | 40px / 1.06 / 400 / −0.02em | `--text-h2`; h2 on /private-market-access, 40/42.4 |
| `text-h3` | 28px / 1.1 / 400 / −0.03em | `--text-h3` |
| `text-section` | 24px / 1.1 / 600 / −0.03em | h2 "Lambda stock price" |
| `text-kpi` | 36px / 1.25 / 500 / −0.28px | Clarity Price value "$48.82" |
| `text-data` | 16px / 1.5 / 500 | Lambda funding table cells, 16/24 |
| `text-body` | 14px / 1.3 / 400 / −0.02em | `body`, 14px / 18.2px / −0.28px |
| `text-eyebrow` | 14px / 1.1 / 700 | `--text-eyebrow` |
| `text-cta` | 14px / 1.1 / 500 | `--text-cta` |
| `text-label` | 12px / 16px / 500 | "CLARITY PRICE" label and table `th`, SemiMono, uppercase |
| `text-tag` | 12px / 1.1 / 600 (badges use 500) | `--text-tag` token is 600, but the tags measured on the page are 12px / 500 |
| `text-fine-print` | 12px / 1.5 / 400 | `--text-fine-print` |

## Spacing

- The base unit is 4px (`--spacing: .25rem`, Tailwind's default, the same on clarity.com).
- The page gutter and margin are 20px (`--spacing-gutter` and `--spacing-margin`, 1.25rem). Use `px-5` for page edges.
- Card padding: 20px by default (`padding="md"`). Clarity's sector cards use 32px (`padding="lg"`).
- Table cells: Clarity uses 24px × 12px (`density="comfortable"`); the desk default is 8px × 12px. Header cells are 12px × 8px, with 20px on the first.
- Section rhythm: on a company page a section is a 1px `rule` (`#909090`) line, 54px of space, then a 24px / 600 heading (`--cl-section-gap`, utility `pt-section`). Marketing bands use 65px to 86px of padding. The `Section` primitive and `/design` use the 54px.
- KPI rows: a single 1px `zinc` rule above, 20px padding, 20px gaps, no dividers between cells (`StatGroup variant="clarity"`). The desk default adds hairlines between cells so dense values stay separated.

## Shape, lines and states

- Radius: `rounded-none` 0 (buttons, CTAs), `rounded-xs` 2px (cards, tabs, controls), `rounded-sm` 4px (tags, badges), `rounded-md` 6px (unused). The source is `--radius-*` and the measured elements.
- Lines: `border-zinc` for card hairlines and the KPI-row rule, `border-rule` (nickel, 1px) for table rows and section rules, `border-onyx` for secondary buttons only. (Earlier versions of this file said onyx for section rules; the live site uses nickel.)
- Hover: primary goes to `mid-black`; secondary and ghost to `platinum`; danger to `destructive-hover`. Measured from the site's `hover:not-disabled:*` rules.
- CTA with arrow: Clarity's "label | divider | arrow" link. The label cell has 8px side padding, the divider is 1px at 20% ink and 28px tall, the arrow is a 12×10 SVG in a cell with 8px side padding. On hover the label gains `--cl-cta-hover-grow` (4px) of padding each side, and the divider grows to 32px and to full ink. Transition: `--cl-cta-duration` (744ms) on `--ease-cta-spring`, which is Clarity's own `linear()` spring, copied as a number list. The arrow itself does not move. Earlier versions said it translated 4px; that was wrong.
- Links: nav links are 14px / 500 ink with no underline; "Log in" is 14px / 400 with an arrow and a 4px gap; footnote links are 12px mid-black and underlined; copy links are underlined. `TextLink` covers these.
- Table row hover: every row washes to `#f0f0f0` (`bg-secondary-hover` on the cells). Sticky headers: not on Clarity (headers scroll away on the Lambda and C50 pages), but kept here, because a rep desk scrolls long lists.
- Disabled: 50% opacity (`--opacity-disabled`).
- Focus: a 2px onyx outline at 2px offset, set globally in `globals.css`.
- **Inputs are token-derived, not observed.** No form field was measured on the public pages (the only inputs found were a company search and a cookie banner). If one is needed, use a `nickel` border (`--ds-color-input`), a `background` fill, `input-hover` on hover and the `focus-ring`.

## Primitives (`src/components/ui/`)

| Component | Use it for | Notes |
|---|---|---|
| `Button` | Actions. `variant`: primary, secondary, ghost, danger. `size`: sm 28px, md 32px (the measured CTA), lg 40px. `arrow` makes it Clarity's split CTA (label, divider, arrow). | Use one primary per view. Labels are verbs naming the result ("Approve draft"). |
| `Badge` | Short status. `tone`: neutral, outline, inverse, success, warning, error, info, plus the category tags gray, red, blue, green, amber, orange, teal, purple. | Helpers: `ClarityPlusBadge`, `RoutingBadge status` (shortlisted, needs_review, excluded, not_a_fit), `ComplianceBadge pass`, `ShareTypeBadge type`. Each one carries a glyph or words. |
| `Card` | A hairline box. Optional `eyebrow` (a mono label), `title` and `aside`. | No shadow. `padding` none, sm, md or lg. |
| `ConfidenceMeter` | A probability bar with its percent. `value` runs from 0 to 1. `high` defaults to 0.85 and `low` to 0.6. | Onyx at or above `high`, warning-fg between, destructive below `low`. Has `role="meter"` and `aria-valuetext`. |
| `SpanHighlighter` | Source text with extracted ranges. `spans: {start, end, field, confidence}[]`; `end` is exclusive. | Spans are sorted and clamped; where two overlap, the earlier one keeps the shared text. Each highlight can take focus and shows its tooltip on hover or focus. Spans below `lowConfidence` (0.7) are drawn gold. |
| `DataTable` | Rankings and lists. `columns` with `numeric`, `sortValue` and `render`; `selectedId` and `onSelect`; `density`. | Sticky onyx header. Rows are focusable: arrow keys move, Enter selects. It is a client component, so pass render functions from client code only. |
| `Tabs` + `TabPanel` | A segmented control, either for top-level tabs or as a filter. Pass `panels={false}` for a plain option switch with no panels; it then uses radio roles. | Measured from the 3M/6M/1Y/Max switch. Arrow, Home and End keys work. |
| `Stat` + `StatGroup` | KPI cells. Put `Stat` inside `StatGroup`, which is a `<dl>`. `variant`: rules (default) or clarity. | Values stay in ink, including changes. |
| `Section` | A page section: 1px rule, 54px gap, 24px / 600 heading, optional `aside`. | Pass `rule={false}` for the first section. |
| `TextLink` | Links. `variant`: plain or underline; `arrow`. | Renders a plain `<a>`; wrap a router link around it if needed. |
| `CoverageBar` | Partial-fill coverage of a sell indication by buyers, against its size. | Uses the chart-green ramp, dark first, with a legend and an uncovered remainder. |
| `Wordmark` | "Clarity" as text. | Not the logo. The presentation header shows the product name (`src/lib/product.ts`) instead. |
| `Term` | A plain-language definition on hover and focus: `<Term k="cashless">cashless exercise</Term>`. `withTerms(text, skip?)` wraps every known term in a string, once each. | Dotted `nickel` underline, `inverse` tooltip. Definitions come from `GLOSSARY.md`; `READER_TERMS` is the list on the problem page. |

## Presentation pages

- **Long reads are one article column.** The problem, "How it was built" and the reflection use `ArticleBody` (`components/presentation/PresentationFrame.tsx`): 44rem (704px) wide, a serif title, 18px body at 1.65 line height (`ARTICLE_TEXT`), sans section headings at 26px / 600. One idea per paragraph.
- **Welcome background.** `WelcomeBackdrop` draws thin straight lines between two wave-shaped rails in `cobalt-dark` at 34 to 62% opacity, with an ivory wash behind the words. It drifts over 38 to 52 seconds and stops under `prefers-reduced-motion`. It is an original drawing in the spirit of the thin line bands on clarity.com's home page; no Clarity image, video or font is used. It uses existing tokens only.
- **Flow diagram.** `FlowDiagram` is boxes and arrows in HTML: rep steps on `parchment` with an onyx border, code steps with an onyx border, model names in `cobalt-bg`. The one loop is a dashed onyx bracket.

## Conversation patterns (`src/components/chat/`)

These are built from the primitives. `/design` draws each one under "Talking at any time".

| Pattern | Where | Rule |
|---|---|---|
| Message box, always there | `Conversation.tsx` | The rep can type at any point: during a question, between steps, after the report. While the agent works, the message shows as the rep's bubble with "Waiting · sends when I stop" under it, and is sent at the next stop. |
| Chips | `talk.tsx` `Chips` | After a report only: three quiet chips (a price what-if, "why isn't … on the list?", a call outcome). 28px, `zinc` border, muted text. A click fills the box; it never sends. |
| What-if card | `talk.tsx` `WhatIfCard` | Closed behind a pill; the agent's sentence carries the headline. Opens in the side panel. Always says "What-if · not the real terms" and has a parchment line saying the sell indication did not change. |
| Rep statement, call outcome | `talk.tsx` `RepFactNote`, `OutcomeNote` | A 2px onyx left rule and a mono label naming whose words they are ("Your statement · Duskfield Ventures", "Call outcome · …"). Then the status before and after, or the outcome badge. |
| Outcome badge, CRM mark | `talk.tsx` `OutcomeBadge`, `CrmMark` | Passed is a neutral badge with ✕ and replaces the status in lists; the rule status stays in the trail. "✓ Written to CRM" is a mono label, never a colour. |
| Trail | `run/Inspector.tsx` | Each line names its source in a mono column: "Rep said", "Rep note" (earlier runs), "Agent read", "Model answers". Rep lines are parchment with an onyx rule; the rest are quiet. CRM notes stay their own section. |
| Buyer first | `buyerFirst.tsx` `MatchesCard`, `BuyerReport` | The same `RankTable` as the buyer list, with sell indications as rows: issuer and id, share type, structure, PPS, expiry, the first reason, status, size, score, piece. The buyer's profile is a pill; there is no second interface. |
| Recordings list | `ChatDesk.tsx` | On the replay the "Try" lines are one per recording, with a muted tail naming the mode and what the rep did after the report. |
| In progress | `InProgress.tsx` | Live only, on the empty desk. Rows with a `silver` rule: who, issuer, status in words; mono "time ago · expires" on the right. Absent on the replay. |
| Artifacts list | `artifacts.tsx` `ArtifactsSidebar` | Left of the thread: everything the run made, in order (profile, email, sell indication, buyers, rules, what-ifs, drafts, report). It reads the same registry as the pills, so nothing shows twice. Below `lg` it becomes a strip that scrolls left and right above the thread. |
| Artifact panel | `artifacts.tsx` `ArtifactPanel` | Right of the thread. Drag the left edge, or focus it and use the arrow keys, Home or End, to resize (320 px up to what leaves the thread readable). The width is kept per browser. Escape or × closes it. Below `lg` it covers the screen. |
| Work lines | `workWords.ts`, `pieces.tsx` `WorkLines` | Each line starts with who did the step, in medium ink: Claude, Clairic, Clef-flash, Clef, Code or You. Hover the name to see that model's job. Runs of per-buyer lines merge into one line with "show each". |
| Plain terms | `ui/Term.tsx` `Term`, `withTerms` | A dotted `nickel` underline. Hover or focus shows one line from `GLOSSARY.md`, below the word. In the thread, each term is marked where it first appears. |
| Draft approval | `pieces.tsx` `DraftView` | The state comes first: "Not reviewed yet" (warning badge), then **Approve draft** (primary, sm) and **Flag for compliance** (secondary). One line says that approving records the read and sends nothing. After approval: who and when. |
| In short | `Report.tsx` `InShortBlock` | The report's top block: mono labels (Call, Check first, Still open, Next) beside one line each, built from run state. The agent's own words sit behind one quiet pill. |
| Rules card | `RulesCard.tsx` | The rules in five numbered blocks with the real numbers from `public/data/rules.json`, then "In this run". |

Formatting helpers live in `src/lib/format.ts`. They produce `$48.82` (PPS), `$1.5M` and `$480M` (compact, as on company pages), `$1,500,000`, and `+5.19%` / `-26.50%`. Clarity prints two decimals for returns in tables ("+5.19%"), one on ticker cards ("-3.9%"), a bare "$1B" when the compact figure is whole, and signs only on gains. Price changes are onyx with no arrow glyph.

## What does not match clarity.com, and why

- **Faces.** Roobert, Roobert SemiMono and Bureau Serif are commercial and are not shipped. Manrope is close in width but rounder in shape. Plex Mono is a true monospace.
- **Header height.** Table headers here are 40px; Clarity's are 44px (Lambda) and 46px (C50; `h-10 py-3`, 8px side padding). Left as is for density.
- **App header.** Clarity's header is sticky, ivory, 54px, with no border. The app header here keeps a 1px `zinc` rule, because long tables scroll under it.
- **C50 tables** use a 100px row: 18px mono numbers at −0.03em, 22px / 600 names, 16px / 700 rank, 8px side and 16–24px vertical cell padding, and their empty cells inherit the serif `body`. Only the Lambda table (16px mono, 24px × 12px padding) is reproduced by `density="comfortable"`.
- **Table density.** Clarity's rows are 73px (Lambda) and 100px (C50), on marketing pages. A rep desk needs more rows on screen, so `DataTable` defaults to `compact` (14px text, 8px vertical padding). `density="comfortable"` reproduces the measured 24px padding and 16px text.
- **The serif is used less.** On clarity.com Bureau Serif carries big headlines and some body copy. In this tool it is limited to display headings on `/design`, because data screens read better in one sans.
- **Wordmark.** Clarity's logo is an image. Here the name is plain semibold text.
- **Status colours.** The site rarely shows status. The badge colours are Clarity's own feedback tokens (`--ds-color-success`, `--ds-color-warning`, `--ds-color-error`), applied to statuses that the site does not show.
- **Charts.** Clarity's company chart is an onyx line over cobalt (`#9ddfee`) fills. No chart component exists here yet; the chart tokens are defined for it.
- **Not matched.** The large serif statistics ("$6B+", 71px / 300) and collection cards with brand-colour fills have no primitive here; the desk does not need them.
- **Not measured.** Inputs (no public form), dark mode (clarity.com has no dark mode, so this tool has none). Ticker cards on /buy-and-sell-pre-ipo-stock show "-3.9%" in onyx, 14px / 400.
