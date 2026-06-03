/** 美股 ticker → TradingView 交易所（NASDAQ Trader 官方名录） */

let exchangeMap: Record<string, string> | null = null;
let loadPromise: Promise<Record<string, string>> | null = null;

export async function loadExchangeMap(): Promise<Record<string, string>> {
  if (exchangeMap) return exchangeMap;
  if (loadPromise) return loadPromise;
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), 4000);
  loadPromise = fetch("/api/exchange-directory", { signal: ctrl.signal })
    .then((r) => r.json())
    .then((data) => {
      if (data && typeof data === "object" && !data.error) {
        exchangeMap = data as Record<string, string>;
      } else {
        exchangeMap = {};
      }
      return exchangeMap;
    })
    .catch(() => {
      exchangeMap = {};
      return exchangeMap;
    })
    .finally(() => {
      window.clearTimeout(timer);
    });
  return loadPromise;
}

function normalizeTvExchange(raw?: string): string {
  const u = (raw || "").toUpperCase().trim();
  if (!u) return "";
  if (u.includes("NYSE") || u === "NYQ") return "NYSE";
  if (u.includes("NASDAQ") || ["NMS", "NGM", "NCM", "NAS"].includes(u)) return "NASDAQ";
  if (u.includes("AMEX") || u.includes("ARCA") || u === "ASE") return "AMEX";
  if (u.includes("BATS")) return "BATS";
  if (u.includes("OTC") || u.includes("PINK")) return "OTC";
  return "";
}

export function tradingViewSymbol(
  ticker: string,
  exchangeHint?: string,
  exMap?: Record<string, string> | null
): string {
  const t = ticker.toUpperCase().trim();
  const map = exMap ?? exchangeMap;
  let ex = "";
  if (map) {
    for (const key of [t, t.replace(/\./g, "-"), t.replace(/-/g, "."), t.replace(/\//g, ".")]) {
      if (map[key]) {
        ex = map[key];
        break;
      }
    }
  }
  if (!ex) ex = normalizeTvExchange(exchangeHint);
  if (!ex) ex = "NASDAQ";
  return `${ex}:${t}`;
}
