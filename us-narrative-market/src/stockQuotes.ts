import type { Stock } from "./types";
import { websiteFor } from "./stockWebsites";

let map: Record<string, Partial<Stock>> | null = null;
let pending: Promise<Record<string, Partial<Stock>>> | null = null;

export function loadStockQuotesMap(): Promise<Record<string, Partial<Stock>>> {
  if (map) return Promise.resolve(map);
  if (!pending) {
    pending = fetch("/stock_quotes.json")
      .then((r) => (r.ok ? r.json() : {}))
      .then((d: Record<string, Partial<Stock>>) => {
        map = d;
        return d;
      })
      .catch(() => {
        map = {};
        return {};
      });
  }
  return pending;
}

export function quoteFor(ticker: string): Partial<Stock> | undefined {
  return map?.[ticker];
}

export function enrichStock(stock: Stock): Stock {
  const q = quoteFor(stock.ticker);
  const site = websiteFor(stock.ticker, stock);
  const vol = stock.volume || q?.volume || 0;
  const price = stock.price || 0;
  let pe = stock.pe ?? q?.pe ?? null;
  let eps = stock.eps ?? q?.eps ?? null;
  if ((eps == null || eps === 0) && price > 0 && pe != null && pe > 0) {
    eps = Math.round((price / pe) * 100) / 100;
  }
  return {
    ...stock,
    pe,
    eps,
    beta: stock.beta ?? q?.beta ?? null,
    exchange: stock.exchange || q?.exchange || "",
    volume: vol,
    turnover: stock.turnover || q?.turnover || (price && vol ? price * vol : 0),
    high52: stock.high52 || q?.high52 || 0,
    low52: stock.low52 || q?.low52 || 0,
    website: stock.website || site?.website,
    websiteLabel: stock.websiteLabel || site?.websiteLabel,
  };
}

export function enrichMarketStocks(stocks: Stock[]): Stock[] {
  return stocks.map(enrichStock);
}
