"use client";

import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "./cx";

export interface TabItem {
  id: string;
  label: string;
  /** Optional count shown after the label in tabular figures. */
  count?: number;
}

export interface TabsProps {
  items: TabItem[];
  value: string;
  onValueChange: (id: string) => void;
  /** Accessible name of the tab list. */
  ariaLabel: string;
  /** Prefix for tab and panel ids. Panels use `${idPrefix}-panel-${id}`. */
  idPrefix: string;
  size?: "sm" | "md";
  /**
   * true (default): tabs that switch TabPanels (role tablist/tab).
   * false: a plain option switch with no panels (role radiogroup/radio).
   */
  panels?: boolean;
  className?: string;
}

/**
 * Segmented control, measured from the 3M / 6M / 1Y / Max switch on
 * clarity.com company pages: #e3e3e3 track, 4px padding, radius 2px,
 * active item filled #fffdfa, no shadow. Arrow keys, Home and End move.
 */
export function Tabs({
  items,
  value,
  onValueChange,
  ariaLabel,
  idPrefix,
  size = "md",
  panels = true,
  className,
}: TabsProps) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  function onKeyDown(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next = -1;
    if (e.key === "ArrowRight") next = (index + 1) % items.length;
    else if (e.key === "ArrowLeft") next = (index - 1 + items.length) % items.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = items.length - 1;
    if (next < 0) return;
    e.preventDefault();
    onValueChange(items[next].id);
    refs.current[next]?.focus();
  }

  return (
    <div
      role={panels ? "tablist" : "radiogroup"}
      aria-label={ariaLabel}
      className={cx("inline-flex items-center gap-0.5 rounded-xs bg-muted p-1", className)}
    >
      {items.map((item, i) => {
        const selected = item.id === value;
        return (
          <button
            key={item.id}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role={panels ? "tab" : "radio"}
            id={`${idPrefix}-tab-${item.id}`}
            aria-selected={panels ? selected : undefined}
            aria-checked={panels ? undefined : selected}
            aria-controls={panels ? `${idPrefix}-panel-${item.id}` : undefined}
            tabIndex={selected ? 0 : -1}
            onClick={() => onValueChange(item.id)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={cx(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-xs px-3 font-medium whitespace-nowrap",
              size === "sm" ? "h-6 text-tag" : "h-7 text-body",
              selected ? "bg-background text-foreground" : "text-foreground hover:bg-platinum/70",
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="font-mono text-label text-muted-fg tabular">{item.count}</span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

export interface TabPanelProps {
  idPrefix: string;
  id: string;
  /** The currently selected tab id. The panel renders only when it matches. */
  value: string;
  className?: string;
  children: ReactNode;
}

export function TabPanel({ idPrefix, id, value, className, children }: TabPanelProps) {
  if (id !== value) return null;
  return (
    <div
      role="tabpanel"
      id={`${idPrefix}-panel-${id}`}
      aria-labelledby={`${idPrefix}-tab-${id}`}
      tabIndex={0}
      className={className}
    >
      {children}
    </div>
  );
}
