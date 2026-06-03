import { memo } from "react";
import type { Stock } from "../types";
import { nameZhFor } from "../stockNames";
import { changeClass, changeStr, formatMcap, formatTurnover24h } from "../utils";
import { StockLogo } from "./StockLogo";
import { WatchlistStar } from "./WatchlistStar";

interface StockGridRowProps {
  stock: Stock;
  rankLabel: number;
  onOpen: (stock: Stock) => void;
  watchlisted?: boolean;
  onToggleWatchlist?: (ticker: string) => void;
}

export const StockGridRow = memo(function StockGridRow({
  stock: s,
  rankLabel,
  onOpen,
  watchlisted = false,
  onToggleWatchlist,
}: StockGridRowProps) {
  return (
    <div className="stock-grid-row" role="row">
      <span className="cell-rank">{rankLabel}</span>
      <div className="cell-code">
        {onToggleWatchlist ? (
          <WatchlistStar
            active={watchlisted}
            onToggle={() => onToggleWatchlist(s.ticker)}
          />
        ) : null}
        <button
          type="button"
          className="stock-cell stock-cell-btn"
          title={s.name}
          onClick={() => onOpen(s)}
        >
          <StockLogo ticker={s.ticker} />
          <div className="stock-id">
            <div className="stock-ticker">{s.ticker}</div>
            {nameZhFor(s.ticker, s) ? (
              <div className="stock-name-zh">{nameZhFor(s.ticker, s)}</div>
            ) : null}
          </div>
        </button>
      </div>
      <span className="cell-num cell-turnover">{formatTurnover24h(s)}</span>
      <span className="cell-num">${s.price.toFixed(2)}</span>
      <span className={`cell-num ${changeClass(s.change24h)}`}>{changeStr(s.change24h)}</span>
      <span className="cell-mcap">{s.marketCap > 0 ? formatMcap(s.marketCap) : "—"}</span>
    </div>
  );
});
