"use client";

// The chat's pieces: the composer with its mode picker, pills that open a card, the seller
// profile, one draft, and the assumptions a Full auto run leaves. All data is synthetic.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Badge, Button, ComplianceBadge, withTerms } from "@/components/ui";
import { cx } from "@/components/ui/cx";
import type { Buyer, BuyerAction, Draft } from "@/lib/types";
import { CHECK_LABEL as MODEL_CHECK_LABEL } from "@/components/run/words";

/** The model's checks (E's words) and the checks code makes on every live draft. */
const CHECK_LABEL: Record<string, string> = {
  ...MODEL_CHECK_LABEL,
  terms_match: "Terms match",
  non_binding: "Says non-binding",
  risk_line: "Has a risk line",
  no_other_buyer: "No other buyer named",
  quotes_verified: "Quotes found in the notes",
  seller_not_named: "Seller not named",
  model_non_binding: "Reads as non-binding",
};
import type { CrmClient } from "./crm";
import { WHO_ROLE, tidyWork, type WorkLine } from "./workWords";

export type Mode = "interactive" | "auto";

export const MODE_LABEL: Record<Mode, string> = { interactive: "Interactive", auto: "Full auto" };

/** What each mode does, in one line. */
const MODE_LINE: Record<Mode, string> = {
  interactive: "Stops to ask when a missing fact would move a buyer, and waits for your answer.",
  auto: "Never stops. Takes the safe default and lists each one as an assumption for you to check.",
};

/** The message box: the text on top, then a bar with the mode picker and Send. */
export function Composer({
  value,
  onChange,
  onSend,
  mode,
  onMode,
  placeholder,
  disabled,
  big,
  autoFocus,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  mode: Mode;
  onMode: (m: Mode) => void;
  placeholder: string;
  disabled?: boolean;
  big?: boolean;
  autoFocus?: boolean;
}) {
  const [menu, setMenu] = useState(false);
  const wrap = useRef<HTMLFormElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  // The box grows with the text, up to about six lines.
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, [value]);

  // The mode menu closes on a click outside it, and on Escape (focus goes back to its button).
  useEffect(() => {
    if (!menu) return;
    const items = () => Array.from(wrap.current?.querySelectorAll<HTMLElement>('[role="menuitemradio"]') ?? []);
    (items().find((el) => el.getAttribute("aria-checked") === "true") ?? items()[0])?.focus();
    const onDown = (e: MouseEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setMenu(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setMenu(false);
        trigger.current?.focus();
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const list = items();
        const at = list.indexOf(document.activeElement as HTMLElement);
        list[(at + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length]?.focus();
      } else if (e.key === "Tab") {
        setMenu(false);
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey, true);
    };
  }, [menu]);

  return (
    <form
      ref={wrap}
      className={cx(
        "relative rounded-xs border border-input bg-background focus-within:border-onyx focus-within:ring-3 focus-within:ring-focus-ring",
        disabled && "bg-parchment",
      )}
      onSubmit={(e) => {
        e.preventDefault();
        onSend();
      }}
    >
      <textarea
        ref={field}
        aria-label="Message to the agent"
        autoFocus={autoFocus}
        value={value}
        disabled={disabled}
        rows={big ? 3 : 1}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            onSend();
          }
        }}
        className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-[0.9375rem] leading-6 outline-none placeholder:text-muted-fg disabled:opacity-50"
      />
      <div className="flex items-center gap-2 px-3 pt-1 pb-2.5">
        <button
          ref={trigger}
          type="button"
          aria-haspopup="menu"
          aria-expanded={menu}
          aria-label={`Mode: ${MODE_LABEL[mode]}. Change mode`}
          disabled={disabled}
          onClick={() => setMenu((v) => !v)}
          className={cx(
            "inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-xs border px-2.5 text-fine-print font-medium disabled:cursor-default disabled:opacity-50",
            menu ? "border-onyx bg-platinum" : "border-zinc hover:bg-platinum",
          )}
        >
          {MODE_LABEL[mode]} <span aria-hidden="true">▾</span>
        </button>
        <span className="flex-1" />
        <button
          type="submit"
          aria-label="Send"
          title="Send (Enter)"
          disabled={disabled || !value.trim()}
          className="inline-flex size-8 cursor-pointer items-center justify-center bg-inverse text-inverse-fg hover:bg-primary-hover disabled:cursor-default disabled:opacity-40"
        >
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M7 12V2M2.5 6.5 7 2l4.5 4.5" stroke="currentColor" fill="none" strokeWidth="1.6" />
          </svg>
        </button>
      </div>
      {menu ? (
        <div role="menu" aria-label="Mode" className={cx("absolute left-0 z-30 w-[min(28rem,100%)]", big ? "top-full mt-1.5" : "bottom-full mb-1.5", " rounded-xs border border-onyx bg-background p-1.5")}>
          {(["interactive", "auto"] as Mode[]).map((m) => (
            <button
              key={m}
              type="button"
              role="menuitemradio"
              aria-checked={mode === m}
              onClick={() => {
                onMode(m);
                setMenu(false);
                field.current?.focus();
              }}
              className={cx("flex w-full cursor-pointer gap-3 rounded-xs px-3 py-2.5 text-left hover:bg-platinum focus-visible:bg-platinum", mode === m && "bg-platinum")}
            >
              <span aria-hidden="true" className="w-3.5">
                {mode === m ? "✓" : ""}
              </span>
              <span>
                <span className="font-semibold">{MODE_LABEL[m]}</span>
                <span className="mt-0.5 block text-fine-print text-muted-fg">{MODE_LINE[m]}</span>
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </form>
  );
}

export type IconName = "person" | "mail" | "doc" | "users" | "draft" | "close";

const ICON_PATHS: Record<IconName, ReactNode> = {
  person: (
    <>
      <circle cx="8" cy="5.5" r="2.75" />
      <path d="M2.75 14c.7-2.6 2.75-4 5.25-4s4.55 1.4 5.25 4" />
    </>
  ),
  mail: (
    <>
      <rect x="1.75" y="3.25" width="12.5" height="9.5" rx="1" />
      <path d="m2.25 4 5.75 4.75L13.75 4" />
    </>
  ),
  doc: (
    <>
      <path d="M4 1.75h5.5L12.5 4.75v9.5H4z" />
      <path d="M9.5 1.75v3h3M6 8h4.5M6 10.5h4.5" />
    </>
  ),
  users: (
    <>
      <circle cx="6" cy="5.5" r="2.25" />
      <path d="M1.75 13.5c.55-2.2 2.2-3.5 4.25-3.5s3.7 1.3 4.25 3.5" />
      <path d="M10.25 3.5a2.25 2.25 0 0 1 0 4.25M12 10.25c1.1.45 1.9 1.6 2.25 3.25" />
    </>
  ),
  draft: (
    <>
      <path d="M2 4.25h8.5M2 7.25h6M2 10.25h4" />
      <path d="m9.5 13.5.5-2.25 4-4 1.75 1.75-4 4z" />
    </>
  ),
  close: <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />,
};

/** Small stroke icons, drawn in the current text colour. */
export function Icon({ name, className }: { name: IconName; className?: string }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={cx("size-4 shrink-0", className)} fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round">
      {ICON_PATHS[name]}
    </svg>
  );
}

export interface PillSpec {
  id: string;
  icon: IconName;
  label: string;
  meta?: ReactNode;
  /** The side panel's heading and the line under it. */
  title?: string;
  subtitle?: string;
  content: ReactNode;
}

/** A row of pills under one message. Each opens its card in the side panel. */
export function Pills({ pills, active, onOpen }: { pills: PillSpec[]; active: string | null; onOpen: (id: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {pills.map((p) => {
        const on = active === p.id;
        return (
          <button
            key={p.id}
            type="button"
            aria-pressed={on}
            data-pill={p.id}
            onClick={() => onOpen(p.id)}
            className={cx(
              "inline-flex h-8 cursor-pointer items-center gap-2 rounded-sm border px-2.5 text-fine-print font-medium",
              on ? "border-onyx bg-inverse text-inverse-fg" : "border-zinc bg-background hover:border-onyx",
            )}
          >
            <Icon name={p.icon} />
            {p.label}
            {p.meta ? <span className={cx("font-mono", on ? "text-silver" : "text-muted-fg")}>{p.meta}</span> : null}
          </button>
        );
      })}
    </div>
  );
}

/** The side panel a pill opens, beside the conversation (like an artifact pane). */
export function SidePanel({ spec, onClose }: { spec: PillSpec; onClose: () => void }) {
  const closeBtn = useRef<HTMLButtonElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const idRef = useRef(spec.id);
  useEffect(() => {
    onCloseRef.current = onClose;
    idRef.current = spec.id;
  });

  // Focus moves to the panel when it opens, Escape closes it, and focus goes back to the pill.
  useEffect(() => {
    const btn = closeBtn.current;
    btn?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) onCloseRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      // Back to the pill that was open, unless the rep already moved focus somewhere else.
      const now = document.activeElement;
      const from = document.querySelector<HTMLElement>(`[data-pill="${idRef.current}"]`);
      if (from && (!now || now === document.body || btn?.closest("aside")?.contains(now))) from.focus({ preventScroll: true });
    };
  }, []);

  // A new card starts at the top.
  useEffect(() => {
    scroller.current?.scrollTo({ top: 0 });
  }, [spec.id]);

  return (
    <aside
      id="side-panel"
      aria-label={spec.title ?? spec.label}
      className="sticky top-[3.5625rem] flex h-[calc(100dvh-3.5625rem)] w-[min(38rem,46vw)] shrink-0 flex-col border-l border-zinc bg-background max-lg:fixed max-lg:inset-0 max-lg:z-40 max-lg:h-auto max-lg:w-full max-lg:border-l-0"
    >
      <header className="flex items-start justify-between gap-3 border-b border-zinc px-5 py-3.5">
        <div className="flex min-w-0 items-start gap-2.5">
          <Icon name={spec.icon} className="mt-1" />
          <div className="min-w-0">
            <h2 className="truncate text-data font-semibold">{spec.title ?? spec.label}</h2>
            {spec.subtitle ? <p className="text-fine-print text-muted-fg">{spec.subtitle}</p> : null}
          </div>
        </div>
        <button
          ref={closeBtn}
          type="button"
          onClick={onClose}
          aria-label="Close the panel"
          title="Close (Esc)"
          className="inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-xs hover:bg-platinum"
        >
          <Icon name="close" />
        </button>
      </header>
      {/* The panel already has its border: the card inside drops its own. */}
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto overscroll-contain [&>*]:rounded-none [&>*]:border-0">
        {spec.content}
      </div>
    </aside>
  );
}

export function Say({ children }: { children: ReactNode }) {
  return <div className="flex max-w-[42.5rem] flex-col gap-2.5 text-[1rem] leading-[1.55]">{children}</div>;
}

export function RepSays({ children, note }: { children: ReactNode; note?: string }) {
  return (
    <div className="flex max-w-[80%] flex-col items-end gap-1.5 self-end">
      <div className="rounded-xs bg-inverse px-3.5 py-2.5 text-[0.9375rem] leading-6 text-inverse-fg">{children}</div>
      {note ? <span className="text-fine-print text-muted-fg">{note}</span> : null}
    </div>
  );
}

/** Short done/working lines while the agent works. */
function Step({ line, seen }: { line: WorkLine; seen?: Set<string> }) {
  return (
    <>
      {line.who ? (
        <span className="cursor-help font-medium text-foreground" title={WHO_ROLE[line.who]}>
          {line.who}{" "}
        </span>
      ) : null}
      {withTerms(line.text, seen ?? ["sell", "buy", "pps", "needsLook"])}
    </>
  );
}

/** The agent's work, one line per step, each naming who did it. Runs of one kind are merged; the steps open under the line. */
export function WorkLines({ lines, working, seen }: { lines: string[]; working: string | null; seen?: Set<string> }) {
  const shown = tidyWork(lines);
  if (!shown.length && !working) return null;
  return (
    <ul className="flex flex-col gap-0.5 text-fine-print text-muted-fg" aria-live="polite">
      {shown.map(({ line, detail }, i) => (
        <li key={`${i}-${line.text}`} className="flex gap-2">
          <span aria-hidden="true">✓</span>
          {detail.length ? (
            <details className="group min-w-0">
              <summary className="cursor-pointer list-none">
                <Step line={line} />
                <span className="ml-1.5 underline decoration-zinc underline-offset-2 group-open:hidden">show each</span>
              </summary>
              <ul className="mt-0.5 flex flex-col gap-0.5 border-l border-zinc pl-3">
                {detail.map((d, j) => (
                  <li key={j}>
                    <Step line={d} />
                  </li>
                ))}
              </ul>
            </details>
          ) : (
            <span className="min-w-0">
              <Step line={line} seen={seen} />
            </span>
          )}
        </li>
      ))}
      {working ? (
        <li className="flex items-center gap-2 text-foreground">
          <span aria-hidden="true" className="relative inline-flex size-2">
            <span className="absolute inset-0 animate-ping rounded-full bg-nickel opacity-60" />
            <span className="relative inline-flex size-2 rounded-full bg-onyx" />
          </span>
          {working}
        </li>
      ) : null}
    </ul>
  );
}

/** A question waiting on the rep, with plain answers. */
export function AskCard({
  kind,
  question,
  quote,
  options,
  onPick,
  footer,
  recorded,
  children,
}: {
  kind: string;
  question: string;
  quote?: string;
  options: { label: string; hint?: string }[];
  onPick: (label: string) => void;
  footer?: string;
  /** In a replay: the rep's recorded answer (null if none). Set means nothing can be clicked. */
  recorded?: string | null;
  /** What the question is about, shown between the question and the answers (e.g. the terms). */
  children?: ReactNode;
}) {
  return (
    <section aria-label={`Question: ${question}`} className="flex flex-col gap-3 rounded-xs border border-onyx bg-background p-4">
      <p className="font-mono text-label uppercase">Question · {kind}</p>
      <p className="text-data font-semibold">{withTerms(question, ["sell", "buy", "pps"])}</p>
      {quote ? <blockquote className="border-l-2 border-onyx bg-parchment px-3 py-1.5 text-body">“{quote}”</blockquote> : null}
      {children}
      <ul className="flex flex-col gap-1.5">
        {options.map((o) => (
          <li key={o.label}>
            <button
              type="button"
              disabled={recorded !== undefined}
              aria-pressed={recorded === o.label}
              onClick={() => onPick(o.label)}
              className={cx(
                "group flex w-full items-center justify-between gap-3 rounded-xs border px-3 py-2.5 text-left",
                recorded !== undefined ? "cursor-default" : "cursor-pointer hover:border-onyx hover:bg-platinum",
                recorded === o.label ? "border-onyx bg-platinum" : "border-zinc",
              )}
            >
              <span className="text-body font-medium">
                {recorded === o.label ? "✓ " : ""}
                {o.label}
              </span>
              <span className="flex items-center gap-3">
                {o.hint ? <span className="text-fine-print text-muted-fg">{o.hint}</span> : null}
                <span aria-hidden="true" className="text-muted-fg opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100">→</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {recorded !== undefined ? (
        <p className="text-fine-print text-muted-fg">
          {recorded == null ? "Waiting for the recorded answer." : options.some((o) => o.label === recorded) ? `In the recording, the rep answered “${recorded}”.` : `In the recording, the rep answered in their own words: “${recorded}”.`}
        </p>
      ) : null}
      {footer ? <p className="text-fine-print text-muted-fg">{footer}</p> : null}
    </section>
  );
}

/** A question the rep has answered, folded to one line. */
export function Answered({ question, answer, recorded = false }: { question: string; answer: string; recorded?: boolean }) {
  return (
    <p className="border-b border-silver pb-2 text-body text-muted-fg">
      <span aria-hidden="true">✓ </span>
      {question} <span className="font-semibold text-foreground">{answer}</span>
      {recorded ? <span className="text-fine-print"> · recorded answer</span> : null}
    </p>
  );
}

export function SellerProfile({ c }: { c: CrmClient }) {
  return (
    <aside aria-label={`Seller profile: ${c.name}`} className="rounded-xs border border-zinc bg-background">
      <header className="flex flex-col gap-2 p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="font-mono text-label text-muted-fg uppercase">Seller · {c.id}</p>
            <h3 className="text-section">{c.name}</h3>
          </div>
          <Badge tone="warning">Synthetic</Badge>
        </div>
        <p className="text-body text-muted-fg">{c.about}</p>
        <p className="border-l-2 border-onyx bg-parchment px-2.5 py-1.5 text-fine-print">Only reps see this. Introductions never name or describe the seller.</p>
      </header>
      <Block title="Our relationship">
        <dl className="grid grid-cols-[8.5rem_1fr] gap-x-3 gap-y-1 text-body">
          <dt className="text-muted-fg">Owner</dt>
          <dd>{c.owner}</dd>
          <dt className="text-muted-fg">Also worked with</dt>
          <dd>{c.alsoWorkedWith}</dd>
          <dt className="text-muted-fg">Last contact</dt>
          <dd>{c.lastEmailDate} · email</dd>
          <dt className="text-muted-fg">Prefers</dt>
          <dd>{c.prefers}</dd>
          <dt className="text-muted-fg">KYC</dt>
          <dd>
            <Badge tone="success" icon="✓">
              {c.kyc}
            </Badge>
          </dd>
        </dl>
      </Block>
      <Block title="Past sales on Clarity">
        <ul className="flex flex-col">
          {c.sales.map((s) => (
            <li key={s.when} className="grid grid-cols-[4.5rem_1fr_auto] gap-x-3 gap-y-0.5 border-b border-silver py-2 last:border-0">
              <span className="font-mono text-label">{s.when}</span>
              <span className="text-body">{s.what}</span>
              <Badge tone={s.outcome.startsWith("Closed") ? "success" : "neutral"}>{s.outcome}</Badge>
              <span />
              <span className="col-span-2 text-fine-print text-muted-fg">{s.detail}</span>
            </li>
          ))}
        </ul>
      </Block>
      <Block title="Contact history">
        <ul className="flex flex-col">
          {c.contacts.map((x) => (
            <li key={x.when + x.who} className="grid grid-cols-[4.5rem_1fr] gap-x-3 border-b border-silver py-2 last:border-0">
              <span className="font-mono text-label">{x.when}</span>
              <span className="text-body">
                <span className="font-medium">{x.who}</span>
                <br />
                <span className="text-muted-fg">{x.text}</span>
              </span>
            </li>
          ))}
        </ul>
      </Block>
    </aside>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2 border-t border-zinc px-5 py-4">
      <h4 className="font-mono text-label text-muted-fg uppercase">{title}</h4>
      {children}
    </section>
  );
}

/** One buyer's draft with the rep's three actions. */
/** "28 Nov, 14:02" in the reader's time zone. */
export function whenShort(iso?: string): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return `${d.toLocaleDateString("en-US", { day: "numeric", month: "short" })}, ${d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}`;
}

const ACTED: Record<BuyerAction, string> = { approve: "Approved", flag: "Flagged for compliance", dismiss: "Dismissed" };

export function DraftView({
  buyer,
  draft,
  action,
  actedBy,
  onAction,
  saved = true,
}: {
  buyer: Buyer;
  draft: Draft;
  action?: BuyerAction;
  /** Who took the action, and when. */
  actedBy?: { rep: string; at?: string };
  onAction?: (id: string, a: BuyerAction) => void;
  /** False on a replay: the click is kept in this tab only. */
  saved?: boolean;
}) {
  const when = whenShort(actedBy?.at);
  return (
    <section className="flex flex-col gap-4 rounded-xs border border-zinc bg-background p-4">
      <div className="flex flex-col gap-2 border-b border-zinc pb-3">
        {!onAction ? (
          <p className="text-body text-muted-fg">Approving is not on buyer-first drafts yet. Read the draft, and send it yourself if it is correct.</p>
        ) : action ? (
          <p className="flex flex-wrap items-center gap-2 text-body">
            <Badge tone={action === "approve" ? "success" : action === "flag" ? "warning" : "neutral"} icon={action === "approve" ? "✓" : action === "flag" ? "!" : "–"}>
              {ACTED[action]}
            </Badge>
            <span>
              {actedBy ? `By ${actedBy.rep}${when ? `, ${when}` : ""}.` : null} {saved ? "Written to the audit log." : "A replay saves nothing: this approval stays in this tab."} Nothing was sent.
            </span>
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="warning" icon="◐">
                Not reviewed yet
              </Badge>
              <Button size="sm" onClick={() => onAction(buyer.account_id, "approve")}>
                Approve draft
              </Button>
              <Button size="sm" variant="secondary" onClick={() => onAction(buyer.account_id, "flag")}>
                Flag for compliance
              </Button>
            </div>
            <p className="text-fine-print text-muted-fg">Approving records that you read and accepted this draft. Nothing is sent. You send the introduction yourself.</p>
          </>
        )}
      </div>
      {buyer.status === "needs_look" ? (
        <Badge tone="warning" icon="◐">
          Drafted for a human look, not suggested
        </Badge>
      ) : null}
      <ul className="flex list-disc flex-col gap-1 pl-5 text-body">
        {draft.brief.map((line) => (
          <li key={line}>{withTerms(line, ["sell", "buy"])}</li>
        ))}
      </ul>
      <div className="rounded-xs border border-zinc">
        <p className="border-b border-zinc px-3 py-2 text-body font-semibold">{draft.subject}</p>
        <p className="px-3 py-2 text-body leading-5 whitespace-pre-wrap">{draft.body}</p>
      </div>
      <div className="flex flex-col gap-1.5">
        <p className="font-mono text-label text-muted-fg uppercase">Checks · Clef reads for advice and projections, code checks the facts</p>
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(draft.checks).map(([k, c]) => (
            <ComplianceBadge key={k} pass={c.pass}>
              {CHECK_LABEL[k] ?? k}
            </ComplianceBadge>
          ))}
        </div>
      </div>
    </section>
  );
}

export interface Assumption {
  id: string;
  title: ReactNode;
  why: string;
  asked: string;
  state: "open" | "confirmed" | "answered";
  /** Set when the rep has settled it: what they said. */
  result?: string;
}

export function AssumptionsCard({ items, onConfirm }: { items: Assumption[]; onConfirm: (id: string) => void }) {
  const open = items.filter((a) => a.state === "open").length;
  return (
    <section aria-label="Assumptions" className="rounded-xs border border-onyx bg-background">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc px-4 py-2.5">
        <span className="font-mono text-label uppercase">
          Assumptions · {open} to check
        </span>
      </header>
      <ol className="flex flex-col">
        {items.map((a, i) => (
          <li key={a.id} className="grid grid-cols-[1.75rem_1fr_auto] items-start gap-x-3 gap-y-1 border-b border-silver px-4 py-3.5 last:border-0">
            <span className="font-mono text-body">{i + 1}</span>
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-1.5 font-semibold">{a.title}</div>
              <p className="text-fine-print text-muted-fg">{a.why}</p>
              {a.state === "open" ? (
                <p className="text-fine-print text-muted-fg">Would have asked: {a.asked}</p>
              ) : (
                <p className="text-fine-print">{a.result}</p>
              )}
            </div>
            {a.state === "open" ? (
              <Button size="sm" variant="secondary" aria-label={`Confirm assumption ${i + 1}`} onClick={() => onConfirm(a.id)}>
                Confirm
              </Button>
            ) : (
              <Badge tone="success" icon="✓">
                {a.state === "confirmed" ? "Confirmed" : "Answered"}
              </Badge>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
