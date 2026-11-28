// Number formatting in Clarity's style: "$48.82", "$1.5B", "+5.19%".

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const pps = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const int = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

/** Whole dollars: $1,500,000 */
export function formatUsd(value: number): string {
  return usd.format(value);
}

/** Compact dollars as on company pages: $480M, $1.5B, $205.1M, $800K */
export function formatUsdCompact(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  const fmt = (n: number, suffix: string) =>
    `${sign}$${Number(n.toFixed(1)).toString()}${suffix}`;
  if (abs >= 1e9) return fmt(abs / 1e9, "B");
  if (abs >= 1e6) return fmt(abs / 1e6, "M");
  if (abs >= 1e3) return fmt(abs / 1e3, "K");
  return `${sign}$${int.format(abs)}`;
}

/** Price per share, two decimals: $48.82 */
export function formatPps(value: number): string {
  return pps.format(value);
}

/** Share counts: 12,500 */
export function formatShares(value: number): string {
  return int.format(value);
}

/** Signed percent change, two decimals: +5.19%, -26.50% */
export function formatChange(value: number, digits = 2): string {
  const s = value.toFixed(digits);
  return value > 0 ? `+${s}%` : `${s}%`;
}

/** 0..1 to a whole percent: 0.82 -> "82%" */
export function formatPercent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}
