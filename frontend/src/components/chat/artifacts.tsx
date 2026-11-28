"use client";

// The desk's artifacts: the list on the left of everything the run made (profile, email, sell
// indication, buyers, rules, what-ifs, drafts, report), and the panel on the right that opens one.
// The pills in the thread open the same panel; both read one registry of PillSpecs, so nothing
// shows twice. The panel can be made wider or narrower by dragging its edge or with the arrow keys.

import { useCallback, useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";
import { cx } from "@/components/ui/cx";
import { Icon, type PillSpec } from "./pieces";

/** One entry in the list: a pill's spec, or an action (the report opens in the main column). */
export interface ArtifactItem {
  id: string;
  spec?: PillSpec;
  /** Shown instead of the spec's label, for items with several pills (the buyers). */
  label?: string;
  meta?: string;
  icon?: PillSpec["icon"];
  onOpen?: () => void;
}

export function ArtifactsSidebar({ items, active, onOpen }: { items: ArtifactItem[]; active: string | null; onOpen: (id: string) => void }) {
  const list = (
    <ol className="flex gap-1 max-lg:overflow-x-auto max-lg:pb-1 lg:flex-col">
      {items.map((it) => {
        const on = active != null && (active === it.id || active === it.spec?.id);
        return (
          <li key={it.id} className="shrink-0">
            <button
              type="button"
              aria-pressed={on}
              onClick={() => (it.onOpen ? it.onOpen() : onOpen(it.spec?.id ?? it.id))}
              className={cx(
                "flex w-full cursor-pointer items-start gap-2 rounded-xs px-2 py-1.5 text-left text-fine-print max-lg:border max-lg:border-zinc",
                on ? "bg-inverse text-inverse-fg" : "hover:bg-platinum",
              )}
            >
              <Icon name={it.icon ?? it.spec?.icon ?? "doc"} className="mt-0.5 shrink-0" />
              <span className="min-w-0">
                <span className="block truncate font-medium">{it.label ?? it.spec?.label}</span>
                {(it.meta ?? it.spec?.meta) ? (
                  <span className={cx("block truncate font-mono max-lg:hidden", on ? "text-silver" : "text-muted-fg")}>{it.meta ?? it.spec?.meta}</span>
                ) : null}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
  return (
    <nav
      aria-label="Artifacts"
      className="shrink-0 border-zinc bg-ivory max-lg:border-b max-lg:px-5 max-lg:py-2 lg:h-full lg:w-56 lg:overflow-y-auto lg:border-r lg:px-3 lg:py-5"
    >
      <h2 className="px-2 font-mono text-label text-foreground uppercase max-lg:sr-only">Artifacts</h2>
      <p className="mb-3 px-2 text-fine-print text-muted-fg max-lg:hidden">
        {items.length ? "What this run made, in order. Click one to open it." : "Empty. The profile, email, buyers and drafts appear here as the run makes them."}
      </p>
      {list}
    </nav>
  );
}

const MIN = 320;
const STEP = 32;
const KEY = "desk-panel-width";

function maxWidth() {
  return typeof window === "undefined" ? 900 : Math.max(MIN, window.innerWidth - 224 - 440);
}

/** The panel's width: remembered in this browser, kept between the minimum and what leaves the thread readable. */
function usePanelWidth() {
  const [width, setWidth] = useState<number>(() => {
    if (typeof window === "undefined") return 560;
    try {
      const saved = Number(window.localStorage.getItem(KEY));
      if (saved) return Math.min(Math.max(saved, MIN), maxWidth());
    } catch {
      /* storage blocked: use the default */
    }
    return Math.min(Math.max(Math.round(window.innerWidth * 0.4), MIN), maxWidth());
  });
  const set = useCallback((w: number) => {
    const next = Math.round(Math.min(Math.max(w, MIN), maxWidth()));
    setWidth(next);
    try {
      window.localStorage.setItem(KEY, String(next));
    } catch {
      /* storage blocked: the width still changes */
    }
  }, []);
  return [width, set] as const;
}

export function ArtifactPanel({ spec, onClose }: { spec: PillSpec; onClose: () => void }) {
  const closeBtn = useRef<HTMLButtonElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const idRef = useRef(spec.id);
  const [width, setWidth] = usePanelWidth();
  const drag = useRef<{ x: number; w: number } | null>(null);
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
      const now = document.activeElement;
      const from = document.querySelector<HTMLElement>(`[data-pill="${idRef.current}"]`);
      if (from && (!now || now === document.body || btn?.closest("aside")?.contains(now))) from.focus({ preventScroll: true });
    };
  }, []);

  // A new card starts at the top.
  useEffect(() => {
    scroller.current?.scrollTo({ top: 0 });
  }, [spec.id]);

  // A narrower window keeps the panel inside it.
  useEffect(() => {
    const onResize = () => setWidth(width);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [width, setWidth]);

  function down(e: ReactPointerEvent<HTMLDivElement>) {
    drag.current = { x: e.clientX, w: width };
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function move(e: ReactPointerEvent<HTMLDivElement>) {
    if (drag.current) setWidth(drag.current.w + (drag.current.x - e.clientX));
  }
  function up() {
    drag.current = null;
  }
  function key(e: ReactKeyboardEvent<HTMLDivElement>) {
    if (e.key === "ArrowLeft") setWidth(width + STEP);
    else if (e.key === "ArrowRight") setWidth(width - STEP);
    else if (e.key === "Home") setWidth(MIN);
    else if (e.key === "End") setWidth(maxWidth());
    else return;
    e.preventDefault();
  }

  return (
    <aside
      id="side-panel"
      aria-label={spec.title ?? spec.label}
      style={{ "--panel-w": `${width}px` } as React.CSSProperties}
      className="relative flex h-full w-[var(--panel-w)] shrink-0 flex-col border-l border-zinc bg-background max-lg:fixed max-lg:inset-0 max-lg:z-40 max-lg:h-auto max-lg:w-full max-lg:border-l-0"
    >
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Panel width. Drag, or use the left and right arrow keys."
        aria-valuenow={width}
        aria-valuemin={MIN}
        aria-valuemax={maxWidth()}
        tabIndex={0}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onKeyDown={key}
        className="group absolute inset-y-0 -left-1.5 z-10 w-3 cursor-col-resize touch-none max-lg:hidden"
      >
        <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-transparent transition-colors group-hover:bg-onyx group-focus-visible:bg-onyx" />
      </div>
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
