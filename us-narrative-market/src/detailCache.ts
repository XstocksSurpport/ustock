import { DEFAULT_CHART_RANGE } from "./chartRanges";
import type { Candle, Stock, StockDetail } from "./types";
import { enrichStock } from "./stockQuotes";
import { websiteFor } from "./stockWebsites";

const detailCache = new Map<string, StockDetail>();
const chartCache = new Map<string, Candle[]>();
const inflight = new Map<
  string,
  Promise<{ candles: Candle[]; high52?: number; low52?: number }>
>();

const CHART_MAX_CONCURRENT = 2;
let chartSlots = 0;
const chartWaiters: Array<() => void> = [];

function chartDiskName(ticker: string, range: string): string {
  return `${ticker.toUpperCase().replace(/[^\w.-]/g, "_")}_${range}.json`;
}

async function acquireChartSlot(): Promise<void> {
  if (chartSlots < CHART_MAX_CONCURRENT) {
    chartSlots += 1;
    return;
  }
  await new Promise<void>((resolve) => chartWaiters.push(resolve));
  chartSlots += 1;
}

function releaseChartSlot(): void {
  chartSlots = Math.max(0, chartSlots - 1);
  const next = chartWaiters.shift();
  if (next) next();
}

export function sparkToCandles(
  spark: { t: number; c: number; o?: number; h?: number; l?: number; v?: number }[]
): Candle[] {
  return spark.map((p) => ({
    t: p.t,
    o: p.o ?? p.c,
    h: p.h ?? p.c,
    l: p.l ?? p.c,
    c: p.c,
    v: p.v ?? 0,
  }));
}

export function placeholderCandles(price: number, change24h: number, points = 24): Candle[] {
  const prev = change24h ? price / (1 + change24h / 100) : price * 0.995;
  const now = Math.floor(Date.now() / 1000);
  const step = 86400;
  return Array.from({ length: points }, (_, i) => {
    const ratio = i / (points - 1);
    const c = prev + (price - prev) * ratio;
    return {
      t: now - (points - 1 - i) * step,
      o: c,
      h: c,
      l: c,
      c,
      v: 0,
    };
  });
}

export function initialCandles(
  stock: { price: number; change24h: number; spark?: { t: number; c: number }[] }
): Candle[] {
  if (stock.spark && stock.spark.length >= 2) {
    return sparkToCandles(stock.spark);
  }
  return placeholderCandles(stock.price, stock.change24h);
}

/** 列表 spark 可立即绘制，无需等待 Yahoo chart */
export function hasInstantChart(
  stock: { price: number; change24h: number; spark?: { t: number; c: number }[] }
): boolean {
  return initialCandles(stock).length >= 2;
}

export function stockToDetail(stock: Stock, range: string): StockDetail {
  const s = enrichStock(stock);
  const ex = s.exchange || "NASDAQ";
  const vol = s.volume ?? 0;
  const price = s.price;
  const site = websiteFor(s.ticker, s);
  return {
    ticker: s.ticker,
    name: s.name,
    price,
    change24h: s.change24h,
    marketCap: s.marketCap,
    pe: s.pe ?? null,
    eps: s.eps ?? null,
    beta: s.beta ?? null,
    divYield: null,
    volume: vol,
    turnover: s.turnover ?? (price && vol ? price * vol : 0),
    high52: s.high52 ?? 0,
    low52: s.low52 ?? 0,
    exchange: ex,
    currency: "USD",
    sectors: s.sectors,
    candles: initialCandles(s),
    range,
    links: site
      ? { website: site.website, websiteLabel: site.websiteLabel }
      : undefined,
  };
}

export function getCachedDetail(ticker: string, range: string): StockDetail | null {
  return detailCache.get(`${ticker}:${range}`) ?? null;
}

export function getCachedChart(ticker: string, range: string): Candle[] | null {
  return chartCache.get(`${ticker}:${range}`) ?? null;
}

export function buildInitialDetail(stock: Stock, range: string): StockDetail {
  return getCachedDetail(stock.ticker, range) ?? stockToDetail(stock, range);
}

export function setCachedDetail(ticker: string, range: string, detail: StockDetail): void {
  detailCache.set(`${ticker}:${range}`, detail);
  if (detail.candles?.length) {
    chartCache.set(`${ticker}:${range}`, detail.candles);
  }
}

export function setCachedChart(ticker: string, range: string, candles: Candle[]): void {
  chartCache.set(`${ticker}:${range}`, candles);
}

async function fetchChartDisk(
  ticker: string,
  range: string,
  ms: number
): Promise<{ candles: Candle[]; high52?: number; low52?: number } | null> {
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), ms);
  try {
    const res = await fetch(`/chart-cache/${chartDiskName(ticker, range)}`, {
      signal: ctrl.signal,
      cache: "default",
    });
    if (!res.ok) return null;
    const body = await res.json();
    const candles = body.candles as Candle[] | undefined;
    if (!candles?.length) return null;
    return {
      candles,
      high52: body.high52,
      low52: body.low52,
    };
  } catch {
    return null;
  } finally {
    window.clearTimeout(timer);
  }
}

async function fetchChart(ticker: string, range: string): Promise<{
  candles: Candle[];
  high52?: number;
  low52?: number;
}> {
  await acquireChartSlot();
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(
      `/api/stock/${encodeURIComponent(ticker)}/chart?range=${range}`,
      { signal: ctrl.signal, cache: "default" }
    );
    if (res.ok) {
      const body = await res.json();
      const data = body.data ?? { candles: [] };
      if (data.candles?.length >= 2) return data;
    }
    const disk = await fetchChartDisk(ticker, range, 4000);
    return disk ?? { candles: [] };
  } catch {
    const disk = await fetchChartDisk(ticker, range, 4000);
    return disk ?? { candles: [] };
  } finally {
    window.clearTimeout(timer);
    releaseChartSlot();
  }
}

function fetchChartDeduped(
  ticker: string,
  range: string
): Promise<{ candles: Candle[]; high52?: number; low52?: number }> {
  const key = `${ticker}:${range}`;
  const cached = chartCache.get(key);
  if (cached) return Promise.resolve({ candles: cached });

  const pending = inflight.get(key);
  if (pending) return pending;

  const task = fetchChart(ticker, range)
    .then((data) => {
      if (data.candles?.length) chartCache.set(key, data.candles);
      return data;
    })
    .finally(() => {
      inflight.delete(key);
    });
  inflight.set(key, task);
  return task;
}

export function prefetchChart(ticker: string, range = DEFAULT_CHART_RANGE): void {
  const key = `${ticker}:${range}`;
  if (chartCache.has(key) || inflight.has(key)) return;
  fetchChartDeduped(ticker, range).catch(() => {});
}

/** 空闲时预热头部股票 K 线 */
export function prefetchTopCharts(stocks: { ticker: string }[], limit = 20): void {
  const top = stocks.slice(0, limit);
  top.forEach((s, i) => {
    window.setTimeout(() => prefetchChart(s.ticker, DEFAULT_CHART_RANGE), i * 120);
  });
}

/** @deprecated use prefetchChart */
export function prefetchQuote(ticker: string): void {
  prefetchChart(ticker, DEFAULT_CHART_RANGE);
}

export function prefetchDetail(ticker: string, range = DEFAULT_CHART_RANGE): void {
  prefetchChart(ticker, range);
}

export async function loadChart(
  ticker: string,
  range: string
): Promise<{ candles: Candle[]; high52?: number; low52?: number }> {
  return fetchChartDeduped(ticker, range);
}
