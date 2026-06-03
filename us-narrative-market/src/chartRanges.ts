/** K 线周期（与 /api/stock/{ticker}/chart?range= 一致） */
export type ChartRange = "1h" | "4h" | "1D" | "1w" | "1M" | "1y";

export const CHART_RANGE_OPTIONS: ChartRange[] = [
  "1h",
  "4h",
  "1D",
  "1w",
  "1M",
  "1y",
];

export const DEFAULT_CHART_RANGE: ChartRange = "1D";

export function normalizeChartRange(raw: string | undefined): ChartRange {
  const s = (raw || "").trim();
  if (CHART_RANGE_OPTIONS.includes(s as ChartRange)) return s as ChartRange;
  const map: Record<string, ChartRange> = {
    "1H": "1h",
    "4H": "4h",
    "1d": "1D",
    "1W": "1w",
    "1m": "1M",
    "1Y": "1y",
    "6M": "1D",
    "5Y": "1y",
  };
  return map[s] ?? map[s.toUpperCase()] ?? DEFAULT_CHART_RANGE;
}
