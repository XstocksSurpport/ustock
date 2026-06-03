import { useEffect, useRef, useState } from "react";
import type { Stock } from "../types";
import { StockGridRow } from "./StockGridRow";

/** 与 .stock-grid-row 固定行高一致，供虚拟滚动计算 */
export const STOCK_ROW_HEIGHT = 54;

const OVERSCAN = 10;

interface VirtualStockGridBodyProps {
  stocks: Stock[];
  rankByIndex: boolean;
  onOpen: (stock: Stock) => void;
  listKey: string;
  emptyMessage?: string;
  isWatchlisted?: (ticker: string) => boolean;
  onToggleWatchlist?: (ticker: string) => void;
}

export function VirtualStockGridBody({
  stocks,
  rankByIndex,
  onOpen,
  listKey,
  emptyMessage = "未找到相关股票",
  isWatchlisted,
  onToggleWatchlist,
}: VirtualStockGridBodyProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewportH, setViewportH] = useState(480);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const measure = () => {
      const h = el.clientHeight;
      if (h > 0) setViewportH(h);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [listKey]);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = 0;
    setScrollTop(0);
  }, [listKey]);

  if (stocks.length === 0) {
    return <div className="stock-grid-empty">{emptyMessage}</div>;
  }

  const totalH = stocks.length * STOCK_ROW_HEIGHT;
  const start = Math.max(0, Math.floor(scrollTop / STOCK_ROW_HEIGHT) - OVERSCAN);
  const visibleCount = Math.ceil(viewportH / STOCK_ROW_HEIGHT) + OVERSCAN * 2;
  const end = Math.min(stocks.length, start + visibleCount);
  const slice = stocks.slice(start, end);
  const offsetY = start * STOCK_ROW_HEIGHT;

  return (
    <div
      ref={scrollRef}
      className="stock-grid-scroll"
      onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
    >
      <div className="stock-grid-virtual-spacer" style={{ height: totalH }}>
        <div
          className="stock-grid-virtual-window"
          style={{ transform: `translateY(${offsetY}px)` }}
        >
          {slice.map((s, i) => {
            const index = start + i;
            return (
              <StockGridRow
                key={s.ticker}
                stock={s}
                rankLabel={rankByIndex ? index + 1 : s.rank}
                onOpen={onOpen}
                watchlisted={isWatchlisted?.(s.ticker)}
                onToggleWatchlist={onToggleWatchlist}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
}
