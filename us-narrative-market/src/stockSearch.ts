import type { Stock } from "./types";
import { nameZhFor } from "./stockNames";
import { normalizeTicker, SECTOR_LABELS } from "./utils";

function normLatin(s: string): string {
  return s.toLowerCase().trim();
}

/** 首页搜索：代码、英文名、中文名、板块中文 */
export function stockMatchesSearch(stock: Stock, rawQuery: string): boolean {
  const q = rawQuery.trim();
  if (!q) return true;

  const qt = normalizeTicker(q);
  const ticker = normalizeTicker(stock.ticker);
  if (qt && (ticker === qt || ticker.includes(qt))) {
    return true;
  }

  const ql = normLatin(q);
  const name = stock.name || "";
  if (ql.length >= 1 && normLatin(name).includes(ql)) {
    return true;
  }

  const zh = nameZhFor(stock.ticker, stock);
  if (zh && zh.includes(q)) {
    return true;
  }

  for (const sid of stock.sectors || []) {
    const label = SECTOR_LABELS[sid];
    if (!label) continue;
    if (label.includes(q) || (ql && normLatin(label).includes(ql))) {
      return true;
    }
  }

  return false;
}
