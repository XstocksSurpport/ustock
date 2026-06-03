export function normalizeTicker(t: string): string {
  return t.toUpperCase().trim().replace(/\./g, "-");
}

export function formatMcap(n: number): string {
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}万亿`;
  if (n >= 1e8) return `$${(n / 1e8).toFixed(2)}亿`;
  if (n >= 1e4) return `$${(n / 1e4).toFixed(2)}万`;
  if (n > 0) return `$${n.toLocaleString("zh-CN")}`;
  return "—";
}

export function formatFlow(n: number): string {
  const abs = Math.abs(n);
  const sign = n >= 0 ? "+" : "−";
  if (abs >= 1e12) return `${sign}$${(abs / 1e12).toFixed(2)}万亿`;
  if (abs >= 1e8) return `${sign}$${(abs / 1e8).toFixed(2)}亿`;
  if (abs >= 1e4) return `${sign}$${(abs / 1e4).toFixed(2)}万`;
  return `${sign}$${abs.toLocaleString("zh-CN")}`;
}

export function changeClass(v: number): string {
  if (v > 0) return "up";
  if (v < 0) return "down";
  return "flat";
}

export function changeStr(v: number): string {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(2)}%`;
}

/** CNN Fear & Greed Index 分档（0–100） */
export function fearGreedLabel(pct: number): string {
  const v = Math.max(0, Math.min(100, Math.round(pct)));
  if (v <= 25) return "极度恐慌";
  if (v <= 50) return "恐慌";
  if (v <= 75) return "贪婪";
  return "极度贪婪";
}

export function formatVolume(n: number): string {
  if (n >= 1e8) return `${(n / 1e8).toFixed(2)}亿股`;
  if (n >= 1e4) return `${(n / 1e4).toFixed(2)}万股`;
  if (n > 0) return `${n.toLocaleString("zh-CN")}股`;
  return "—";
}

export function formatPrice(n: number, currency = "USD"): string {
  if (!n) return "—";
  const sym = currency === "USD" ? "$" : `${currency} `;
  return `${sym}${n.toFixed(2)}`;
}

/** 近 24h 成交额（美元），优先 turnover，否则 价格×成交量 */
export function turnover24h(stock: {
  turnover?: number;
  volume?: number;
  price?: number;
}): number {
  const t = stock.turnover ?? 0;
  if (t > 0) return t;
  const v = stock.volume ?? 0;
  const p = stock.price ?? 0;
  return p > 0 && v > 0 ? p * v : 0;
}

export function formatTurnover24h(stock: {
  turnover?: number;
  volume?: number;
  price?: number;
}): string {
  const n = turnover24h(stock);
  return n > 0 ? formatMcap(n) : "—";
}

export const SECTOR_LABELS: Record<string, string> = {
  ai: "AI",
  optical: "光通信",
  power: "电力",
  nuclear: "核电",
  rwa: "RWA",
  robotics: "机器人",
  datacenter: "数据中心",
  enterprise: "企业软件",
  other: "其他",
};

const TAG_SLOT_ORDER = [
  "ai",
  "enterprise",
  "optical",
  "power",
  "nuclear",
  "robotics",
  "datacenter",
  "rwa",
  "other",
];

const TICKER_THEME_OVERRIDE: Record<string, string[]> = {
  NVDA: ["ai"],
  AMD: ["ai"],
  AVGO: ["ai"],
  INTC: ["ai"],
  QCOM: ["ai"],
  GOOGL: ["ai", "enterprise"],
  GOOG: ["ai", "enterprise"],
  META: ["ai", "enterprise"],
  AAPL: ["enterprise"],
  MSFT: ["ai", "enterprise"],
  AMZN: ["enterprise"],
  TSLA: ["enterprise"],
  ORCL: ["enterprise"],
  CRM: ["enterprise"],
};

/** 去重后的展示标签（最多 2 个，按固定列顺序：左 AI / 右 企业软件等） */
export function displaySectorIds(ticker: string, sectors: string[]): string[] {
  const override = TICKER_THEME_OVERRIDE[ticker];
  const src = override ?? sectors;
  const seen = new Set<string>();
  const raw: string[] = [];
  for (const id of src) {
    if (!id || seen.has(id)) continue;
    seen.add(id);
    raw.push(id);
    if (raw.length >= 2) break;
  }
  const sorted = TAG_SLOT_ORDER.filter((id) => raw.includes(id));
  return (sorted.length ? sorted : raw).slice(0, 2);
}
