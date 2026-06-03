import { useEffect, useState } from "react";
import type { ChartRange } from "../chartRanges";
import { initialCandles, loadChart } from "../detailCache";
import type { Candle, Stock } from "../types";
import { ChartOverlayBar } from "./ChartOverlayBar";
import { MiniChart } from "./MiniChart";

interface NativeStockChartProps {
  ticker: string;
  stock: Stock;
  exchange?: string;
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
}

export function NativeStockChart({
  ticker,
  stock,
  range,
  onRangeChange,
}: NativeStockChartProps) {
  const [candles, setCandles] = useState<Candle[]>(() => initialCandles(stock));
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const seed = initialCandles(stock);
    setCandles(seed);
    setLoading(true);
    let cancelled = false;

    loadChart(ticker, range)
      .then((data) => {
        if (cancelled) return;
        if (data.candles?.length >= 2) setCandles(data.candles);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [ticker, range, stock.price, stock.change24h]);

  return (
    <div className="chart-box tv-chart-box native-chart-box">
      <div className="native-chart-body">
        <MiniChart
          candles={candles}
          range={range}
          onRangeChange={onRangeChange}
          loading={loading}
          variant="modal"
          hideToolbar
        />
      </div>
      <ChartOverlayBar range={range} onRangeChange={onRangeChange} />
    </div>
  );
}
