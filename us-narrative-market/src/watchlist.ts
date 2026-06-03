import { useCallback, useState } from "react";

export const WATCHLIST_FILTER_ID = "__watchlist__";

const STORAGE_KEY = "ustock-watchlist";

function normalizeTicker(ticker: string): string {
  return ticker.toUpperCase().trim();
}

export function loadWatchlist(): Set<string> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return new Set();
    const arr = JSON.parse(raw) as unknown;
    if (!Array.isArray(arr)) return new Set();
    return new Set(
      arr.map((t) => normalizeTicker(String(t))).filter((t) => t.length > 0),
    );
  } catch {
    return new Set();
  }
}

function persistWatchlist(set: Set<string>): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...set].sort()));
}

export function useWatchlist() {
  const [tickers, setTickers] = useState<Set<string>>(() => loadWatchlist());

  const toggle = useCallback((ticker: string) => {
    const key = normalizeTicker(ticker);
    if (!key) return;
    setTickers((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      persistWatchlist(next);
      return next;
    });
  }, []);

  const isIn = useCallback(
    (ticker: string) => tickers.has(normalizeTicker(ticker)),
    [tickers],
  );

  return { tickers, toggle, isIn, count: tickers.size };
}
