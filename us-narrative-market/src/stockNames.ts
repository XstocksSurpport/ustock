let map: Record<string, string> | null = null;
let pending: Promise<Record<string, string>> | null = null;

/** 与 home_zones.KNOWN_TICKER_ZH 保持一致 */
const KNOWN_TICKER_ZH: Record<string, string> = {
  AVGO: "博通",
  MDT: "美敦力",
  CRWD: "CrowdStrike",
  VEEV: "Veeva",
  PANW: "Palo Alto",
  IDEXY: "艺达思",
  IDEXF: "艺达思",
  DIDIY: "滴滴",
  PAYP: "PayPay",
  NJDCY: "日本电产",
  NNDNF: "卫宁",
  NVDA: "英伟达",
  MSFT: "微软",
  AAPL: "苹果",
  AMZN: "亚马逊",
  META: "Meta",
  GOOG: "谷歌",
  GOOGL: "谷歌",
  FIVE: "Five Below",
  DSGX: "笛卡尔物流",
  M: "梅西百货",
  OLLI: "奥利折扣",
  PVH: "普维士",
  MH: "麦格劳希尔",
  AI: "C3.ai",
  LOT: "路特斯",
  IDT: "万威",
};

export function loadNameZhMap(): Promise<Record<string, string>> {
  if (map) return Promise.resolve(map);
  if (!pending) {
    pending = fetch("/stock_names_zh.json")
      .then((r) => (r.ok ? r.json() : {}))
      .then((d: Record<string, string>) => {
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

export function isMostlyChinese(text: string): boolean {
  const s = text.trim();
  if (!s) return false;
  const cjk = (s.match(/[\u4e00-\u9fff]/g) || []).length;
  return cjk >= Math.max(2, s.length * 0.2);
}

export function nameZhFor(ticker: string, stock?: { nameZh?: string }): string {
  const sym = ticker.toUpperCase().split("/")[0];
  if (KNOWN_TICKER_ZH[sym]) return KNOWN_TICKER_ZH[sym];
  const fromStock = stock?.nameZh?.trim();
  if (fromStock && isMostlyChinese(fromStock)) return fromStock;
  const fromMap = map?.[sym]?.trim();
  if (fromMap && isMostlyChinese(fromMap)) return fromMap;
  if (fromStock) return fromStock;
  return "";
}

/** 财报专区等：优先中文名，否则 ticker */
export function nameZhDisplay(ticker: string, stock?: { nameZh?: string }): string {
  const zh = nameZhFor(ticker, stock);
  if (zh) return zh.length > 12 ? `${zh.slice(0, 11)}…` : zh;
  return "—";
}
