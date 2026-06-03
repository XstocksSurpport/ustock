import type { ChartRange } from "../chartRanges";
import type { Stock } from "../types";
import { TradingViewChart } from "./TradingViewChart";

interface StockDetailChartProps {
  ticker: string;
  stock: Stock;
  exchange?: string;
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
}

/** 详情 K 线：TradingView 高级图表嵌入 */
export function StockDetailChart({
  ticker,
  exchange,
  range,
  onRangeChange,
}: StockDetailChartProps) {
  return (
    <TradingViewChart
      ticker={ticker}
      exchange={exchange}
      range={range}
      onRangeChange={onRangeChange}
    />
  );
}
