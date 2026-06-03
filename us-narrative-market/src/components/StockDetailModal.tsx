import { useEffect, useState } from "react";
import type { Stock } from "../types";
import { stockToDetail } from "../detailCache";
import { DEFAULT_CHART_RANGE, type ChartRange } from "../chartRanges";
import { enrichStock, loadStockQuotesMap } from "../stockQuotes";
import { nameZhFor } from "../stockNames";
import {
  changeClass,
  changeStr,
  formatMcap,
  formatPrice,
  formatVolume,
} from "../utils";
import { FilingsSheet } from "./FilingsSheet";
import { ShareholderSheet } from "./ShareholderSheet";
import { StockDetailChart } from "./StockDetailChart";
import { StockLogo } from "./StockLogo";
import { WatchlistStar } from "./WatchlistStar";

interface StockDetailModalProps {
  stock: Stock;
  onClose: () => void;
  watchlisted?: boolean;
  onToggleWatchlist?: () => void;
}

type LiveFundamentals = {
  pe?: number | null;
  eps?: number | null;
  beta?: number | null;
  marketCap?: number;
  volume?: number;
  turnover?: number;
};

export function StockDetailModal({
  stock,
  onClose,
  watchlisted = false,
  onToggleWatchlist,
}: StockDetailModalProps) {
  const [range, setRange] = useState<ChartRange>(DEFAULT_CHART_RANGE);
  const [quotesReady, setQuotesReady] = useState(0);
  const [liveFund, setLiveFund] = useState<LiveFundamentals | null>(null);
  const [shareholderOpen, setShareholderOpen] = useState(false);
  const [filingsOpen, setFilingsOpen] = useState(false);

  useEffect(() => {
    loadStockQuotesMap().then(() => setQuotesReady((n) => n + 1));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLiveFund(null);
    fetch(`/api/stock/${encodeURIComponent(stock.ticker)}/quote`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((body) => {
        if (!cancelled && body?.data) setLiveFund(body.data);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [stock.ticker]);

  useEffect(() => {
    setRange(DEFAULT_CHART_RANGE);
  }, [stock.ticker, quotesReady]);

  useEffect(() => {
    setShareholderOpen(false);
    setFilingsOpen(false);
  }, [stock.ticker]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (shareholderOpen) {
        setShareholderOpen(false);
        return;
      }
      if (filingsOpen) {
        setFilingsOpen(false);
        return;
      }
      onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, shareholderOpen, filingsOpen]);

  const detail = stockToDetail(enrichStock(stock), range);
  const pe = liveFund?.pe ?? detail.pe;
  const eps = liveFund?.eps ?? detail.eps;
  const marketCap = liveFund?.marketCap ?? detail.marketCap;
  const volume = liveFund?.volume ?? detail.volume;
  const turnover = liveFund?.turnover ?? detail.turnover;
  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="modal-panel"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label={stock.ticker}
      >
        <button type="button" className="modal-close" onClick={onClose} aria-label="关闭">
          ×
        </button>

        <div className="modal-head">
          <StockLogo ticker={stock.ticker} size={36} />
          {onToggleWatchlist ? (
            <WatchlistStar
              active={watchlisted}
              onToggle={onToggleWatchlist}
              size="md"
              className="modal-watchlist-star"
            />
          ) : null}
          <div className="modal-head-mid">
            <div className="modal-ticker">{stock.ticker}</div>
            <div className="modal-name">{nameZhFor(stock.ticker, stock) || detail.name}</div>
          </div>
          <div className="modal-price-block">
            <div className="modal-price">{formatPrice(detail.price, detail.currency)}</div>
            <div className={`modal-chg ${changeClass(detail.change24h)}`}>
              {changeStr(detail.change24h)}
            </div>
          </div>
        </div>

        <div className="chart-wrap">
          <StockDetailChart
            ticker={stock.ticker}
            stock={enrichStock(stock)}
            exchange={detail.exchange}
            range={range}
            onRangeChange={setRange}
          />
        </div>

        <div className="modal-panel-scroll">
        <div className="modal-stats">
          <div className="modal-stat">
            <span>市值</span>
            <strong>{marketCap > 0 ? formatMcap(marketCap) : "—"}</strong>
          </div>
          <div className="modal-stat">
            <span>市盈率</span>
            <strong>{pe != null ? pe.toFixed(2) : "—"}</strong>
          </div>
          <div className="modal-stat">
            <span>成交量</span>
            <strong>{volume ? formatVolume(volume) : "—"}</strong>
          </div>
          <div className="modal-stat">
            <span>成交额</span>
            <strong>{turnover ? formatMcap(turnover) : "—"}</strong>
          </div>
          <div className="modal-stat">
            <span>每股收益</span>
            <strong>{eps != null ? `$${eps.toFixed(2)}` : "—"}</strong>
          </div>
          <div className="modal-stat">
            <span>52周</span>
            <strong>
              {detail.low52 && detail.high52
                ? `${detail.low52.toFixed(0)}–${detail.high52.toFixed(0)}`
                : "—"}
            </strong>
          </div>
          {detail.links?.website ? (
            <div className="modal-stat modal-stat--website">
              <span>官网</span>
              <a
                className="modal-stat-link"
                href={detail.links.website}
                target="_blank"
                rel="noopener noreferrer"
              >
                {detail.links.websiteLabel || "官网"}
              </a>
            </div>
          ) : null}
          <button
            type="button"
            className="modal-stat modal-stat--ownership"
            onClick={() => setFilingsOpen(true)}
          >
            <span>财报</span>
            <strong className="modal-stat-action">查看</strong>
          </button>
          <button
            type="button"
            className="modal-stat modal-stat--ownership"
            onClick={() => setShareholderOpen(true)}
          >
            <span>股权结构</span>
            <strong className="modal-stat-action">查看</strong>
          </button>
        </div>
        </div>

        {filingsOpen ? (
          <>
            <button
              type="button"
              className="modal-shareholder-scrim"
              aria-label="关闭财报披露"
              onClick={() => setFilingsOpen(false)}
            />
            <FilingsSheet ticker={stock.ticker} onClose={() => setFilingsOpen(false)} />
          </>
        ) : null}
        {shareholderOpen ? (
          <>
            <button
              type="button"
              className="modal-shareholder-scrim"
              aria-label="关闭股权结构"
              onClick={() => setShareholderOpen(false)}
            />
            <ShareholderSheet ticker={stock.ticker} onClose={() => setShareholderOpen(false)} />
          </>
        ) : null}
      </div>
    </div>
  );
}
