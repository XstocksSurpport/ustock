import type { Stock } from "./types";
import { turnover24h } from "./utils";

export type StockSortKey = "ticker" | "turnover" | "price" | "change24h" | "marketCap";
export type StockSortDir = "asc" | "desc";

export type StockSortState = {
  key: StockSortKey | null;
  dir: StockSortDir | null;
};

export function cycleSortState(prev: StockSortState, key: StockSortKey): StockSortState {
  if (prev.key !== key) return { key, dir: "asc" };
  if (prev.dir === "asc") return { key, dir: "desc" };
  return { key: null, dir: null };
}

export function applyTabDefaultSort(list: Stock[], tab: string): Stock[] {
  const copy = [...list];
  switch (tab) {
    case "trending":
      return copy.sort((a, b) => Math.abs(b.change24h) - Math.abs(a.change24h));
    case "gainers":
      return copy.sort((a, b) => b.change24h - a.change24h);
    case "losers":
      return copy.sort((a, b) => a.change24h - b.change24h);
    default:
      return copy.sort((a, b) => {
        const diff = (b.marketCap || 0) - (a.marketCap || 0);
        return diff !== 0 ? diff : a.ticker.localeCompare(b.ticker);
      });
  }
}

export function applyColumnSort(
  list: Stock[],
  key: StockSortKey,
  dir: StockSortDir
): Stock[] {
  const copy = [...list];
  const mul = dir === "asc" ? 1 : -1;
  copy.sort((a, b) => {
    let cmp = 0;
    switch (key) {
      case "ticker":
        cmp = a.ticker.localeCompare(b.ticker);
        break;
      case "turnover":
        cmp = turnover24h(a) - turnover24h(b);
        break;
      case "price":
        cmp = a.price - b.price;
        break;
      case "change24h":
        cmp = a.change24h - b.change24h;
        break;
      case "marketCap":
        cmp = (a.marketCap || 0) - (b.marketCap || 0);
        break;
    }
    if (cmp === 0) cmp = a.ticker.localeCompare(b.ticker);
    return cmp * mul;
  });
  return copy;
}
