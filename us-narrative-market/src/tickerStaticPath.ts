const WIN_RESERVED = new Set([
  "CON",
  "PRN",
  "AUX",
  "NUL",
  ...Array.from({ length: 9 }, (_, i) => `COM${i + 1}`),
  ...Array.from({ length: 9 }, (_, i) => `LPT${i + 1}`),
]);

/** 与后端 ticker_json_basename 一致（CON → _CON.json） */
export function tickerJsonFilename(ticker: string): string {
  let safe = ticker.toUpperCase().trim().replace(/[^\w.-]/g, "_");
  if (WIN_RESERVED.has(safe)) safe = `_${safe}`;
  return `${safe}.json`;
}
