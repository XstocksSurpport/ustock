export interface StockWebsite {
  website: string;
  websiteLabel?: string;
}

let map: Record<string, StockWebsite> | null = null;
let pending: Promise<Record<string, StockWebsite>> | null = null;

export function loadWebsitesMap(): Promise<Record<string, StockWebsite>> {
  if (map) return Promise.resolve(map);
  if (!pending) {
    pending = fetch("/stock_websites.json")
      .then((r) => (r.ok ? r.json() : {}))
      .then((d: Record<string, StockWebsite>) => {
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

export function websiteFor(
  ticker: string,
  stock?: { website?: string; websiteLabel?: string }
): StockWebsite | null {
  if (stock?.website) {
    return {
      website: stock.website,
      websiteLabel: stock.websiteLabel,
    };
  }
  return map?.[ticker] ?? null;
}
