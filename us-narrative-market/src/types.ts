export interface Stock {
  rank: number;
  ticker: string;
  name: string;
  nameZh?: string;
  price: number;
  change24h: number;
  marketCap: number;
  marketCapLabel: string;
  sectors: string[];
  volume?: number;
  turnover?: number;
  pe?: number | null;
  eps?: number | null;
  beta?: number | null;
  exchange?: string;
  high52?: number;
  low52?: number;
  website?: string;
  websiteLabel?: string;
  spark?: { t: number; c: number; o?: number; h?: number; l?: number; v?: number }[];
}

export interface SectorStat {
  id: string;
  label: string;
  color: string;
  count: number;
  avgChange24h: number;
  flow24h: number;
  topGainers: { ticker: string; change24h: number }[];
}

export interface Narrative {
  id: string;
  label: string;
  count: number;
  stocks: Stock[];
}

export interface HistoryPoint {
  t: number;
  avgChange: number;
  mcapT: number;
}

export interface MarketMeta {
  source: string;
  count: number;
  universe?: number;
  updated: string | null;
  totalMarketCap: number;
  totalMarketCapSource?: string;
  computedMarketCap?: number;
  wilshire5000?: { asOf?: string; source?: string; referenceUrl?: string };
  avgChange24h: number;
  advancers: number;
  decliners: number;
  refreshSec?: number;
  hasSectorData?: boolean;
  fmpConfigured?: boolean;
}

export interface MarketData {
  meta: MarketMeta;
  history?: HistoryPoint[];
  sectors: SectorStat[];
  narratives: Narrative[];
  hot: Stock[];
  gainers: Stock[];
  losers: Stock[];
  stocks: Stock[];
}

export interface MarketApiResponse {
  data: MarketData;
  loading: boolean;
  rebuilding?: boolean;
  error: string | null;
}

export interface Candle {
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
}

export interface StockDetail {
  ticker: string;
  name: string;
  price: number;
  change24h: number;
  marketCap: number;
  pe: number | null;
  eps: number | null;
  beta: number | null;
  divYield: number | null;
  volume: number;
  turnover: number;
  high52: number;
  low52: number;
  exchange: string;
  currency: string;
  sectors: string[];
  candles: Candle[];
  range?: string;
  links?: {
    website?: string;
    websiteLabel?: string;
  };
}

export interface StockDetailResponse {
  data?: StockDetail;
  error?: string;
}
