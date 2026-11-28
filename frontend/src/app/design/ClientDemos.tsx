"use client";

import { useEffect, useRef, useState } from "react";
import {
  ClarityPlusBadge,
  DataTable,
  RoutingBadge,
  ShareTypeBadge,
  TabPanel,
  Tabs,
  type DataColumn,
} from "@/components/ui";
import { formatPercent, formatPps, formatUsdCompact } from "@/lib/format";
import { buyers, type BuyerRow } from "./sample-data";

/** A colour swatch that prints the value the browser actually resolved. */
export function Swatch({ token, note }: { token: string; note: string }) {
  const valueRef = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    // Write the resolved value straight into the DOM: it comes from the CSS,
    // not from React state.
    const v = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
    if (valueRef.current) valueRef.current.textContent = v;
  }, [token]);
  return (
    <div className="flex flex-col border border-zinc bg-background">
      <div className="h-14 border-b border-zinc" style={{ background: `var(${token})` }} />
      <div className="flex flex-col gap-0.5 p-2">
        <code className="font-mono text-label">{token}</code>
        <span ref={valueRef} className="font-mono text-label text-muted-fg uppercase tabular" data-token-value={token}>
          …
        </span>
        <span className="text-fine-print text-muted-fg">{note}</span>
      </div>
    </div>
  );
}

const columns: DataColumn<BuyerRow>[] = [
  { key: "rank", header: "Rank", numeric: true, width: "4.5rem", sortValue: (r) => r.rank },
  {
    key: "institution",
    header: "Institution",
    sortValue: (r) => r.institution,
    render: (r) => (
      <div className="flex flex-col gap-1">
        <span className="whitespace-nowrap">{r.institution}</span>
        <span className="flex items-center gap-2 text-fine-print whitespace-nowrap text-muted-fg">
          {r.segment}
          {r.clarityPlus ? <ClarityPlusBadge /> : null}
        </span>
      </div>
    ),
  },
  { key: "status", header: "Routing", render: (r) => <RoutingBadge status={r.status} /> },
  { key: "shareType", header: "Share type", render: (r) => <ShareTypeBadge type={r.shareType} /> },
  { key: "maxPps", header: "Max PPS", numeric: true, sortValue: (r) => r.maxPps, render: (r) => formatPps(r.maxPps) },
  { key: "ticket", header: "Est. ticket", numeric: true, sortValue: (r) => r.ticket, render: (r) => formatUsdCompact(r.ticket) },
  { key: "score", header: "Score", numeric: true, sortValue: (r) => r.score },
  {
    key: "minConfidence",
    header: "Min conf.",
    numeric: true,
    sortValue: (r) => r.minConfidence,
    render: (r) => formatPercent(r.minConfidence),
  },
  {
    key: "allocation",
    header: "Allocation",
    numeric: true,
    sortValue: (r) => r.allocation,
    render: (r) => (r.allocation ? formatUsdCompact(r.allocation) : "—"),
  },
];

const filters = [
  { id: "all", label: "All", count: buyers.length },
  { id: "shortlisted", label: "Shortlisted", count: buyers.filter((b) => b.status === "shortlisted").length },
  { id: "needs_review", label: "Needs a human look", count: buyers.filter((b) => b.status === "needs_review").length },
  { id: "excluded", label: "Excluded", count: buyers.filter((b) => b.status === "excluded" || b.status === "not_a_fit").length },
];

/** Tabs filtering a DataTable, with row selection and sorting. */
export function TableDemo() {
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState<string | null>("b1");
  const [density, setDensity] = useState("compact");
  const rows = buyers.filter((b) =>
    filter === "all" ? true : filter === "excluded" ? b.status === "excluded" || b.status === "not_a_fit" : b.status === filter,
  );
  const selectedBuyer = buyers.find((b) => b.id === selected);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs items={filters} value={filter} onValueChange={setFilter} ariaLabel="Filter buyers" idPrefix="buyers" />
        <Tabs
          items={[
            { id: "compact", label: "Compact" },
            { id: "comfortable", label: "Comfortable" },
          ]}
          value={density}
          onValueChange={setDensity}
          ariaLabel="Row density"
          idPrefix="density"
          size="sm"
          panels={false}
        />
      </div>
      {filters.map((f) => (
        <TabPanel key={f.id} idPrefix="buyers" id={f.id} value={filter}>
          <DataTable
            columns={columns}
            rows={rows}
            getRowId={(r) => r.id}
            caption="Buyers ranked for the sell indication (synthetic)"
            selectedId={selected}
            onSelect={(id) => setSelected(id)}
            density={density === "compact" ? "compact" : "comfortable"}
            maxHeight="22rem"
          />
        </TabPanel>
      ))}
      <p className="font-mono text-label text-muted-fg uppercase" aria-live="polite">
        Selected: {selectedBuyer ? selectedBuyer.institution : "none"}
      </p>
    </div>
  );
}
