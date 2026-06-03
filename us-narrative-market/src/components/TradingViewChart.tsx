import { useEffect, useRef, useState } from "react";
import type { ChartRange } from "../chartRanges";
import { loadExchangeMap, tradingViewSymbol } from "../tickerExchange";
import { ChartOverlayBar } from "./ChartOverlayBar";

export type { ChartRange } from "../chartRanges";

/** TradingView 周期：interval + 可见历史范围 */
const RANGE_CONFIG: Record<ChartRange, { interval: string; range: string }> = {
  "1h": { interval: "60", range: "5D" },
  "4h": { interval: "240", range: "1M" },
  "1D": { interval: "D", range: "12M" },
  "1w": { interval: "W", range: "60M" },
  "1M": { interval: "M", range: "120M" },
  "1y": { interval: "W", range: "120M" },
};

const MIN_CHART_PX = { w: 160, h: 120 };
const FALLBACK_PX = { w: 380, h: 300 };

interface TradingViewChartProps {
  ticker: string;
  exchange?: string;
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
}

export function TradingViewChart({
  ticker,
  exchange,
  range,
  onRangeChange,
}: TradingViewChartProps) {
  const boxRef = useRef<HTMLDivElement>(null);
  const hostRef = useRef<HTMLDivElement>(null);
  const [hostPx, setHostPx] = useState<{ w: number; h: number } | null>(null);
  const [embedFailed, setEmbedFailed] = useState(false);

  useEffect(() => {
    setHostPx(null);
    setEmbedFailed(false);
    void loadExchangeMap();
  }, [ticker]);

  useEffect(() => {
    const box = boxRef.current;
    if (!box) return;

    const measure = () => {
      const w = Math.floor(box.clientWidth);
      const h = Math.floor(box.clientHeight);
      if (w >= MIN_CHART_PX.w && h >= MIN_CHART_PX.h) {
        setHostPx((prev) => (prev?.w === w && prev?.h === h ? prev : { w, h }));
      }
    };

    measure();
    const ro = new ResizeObserver(() => measure());
    ro.observe(box);
    const fallback = window.setTimeout(() => {
      setHostPx((prev) => {
        if (prev) return prev;
        const w = Math.floor(box.clientWidth) || FALLBACK_PX.w;
        const h = Math.floor(box.clientHeight) || FALLBACK_PX.h;
        return {
          w: Math.max(MIN_CHART_PX.w, w),
          h: Math.max(MIN_CHART_PX.h, h),
        };
      });
    }, 400);
    return () => {
      ro.disconnect();
      window.clearTimeout(fallback);
    };
  }, [ticker]);

  useEffect(() => {
    if (!hostPx) return;
    const host = hostRef.current;
    if (!host) return;

    let cancelled = false;
    let failTimer = 0;
    setEmbedFailed(false);

    host.innerHTML = "";
    const container = document.createElement("div");
    container.className = "tradingview-widget-container";
    container.style.height = `${hostPx.h}px`;
    container.style.width = `${hostPx.w}px`;

    const widget = document.createElement("div");
    widget.className = "tradingview-widget-container__widget";
    widget.style.height = `${hostPx.h}px`;
    widget.style.width = `${hostPx.w}px`;
    container.appendChild(widget);

    const script = document.createElement("script");
    script.type = "text/javascript";
    script.src =
      "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
    script.async = true;
    script.onerror = () => {
      if (!cancelled) setEmbedFailed(true);
    };

    const cfg = RANGE_CONFIG[range];

    const mountWidget = (symbol: string) => {
      if (cancelled) return;
      script.textContent = JSON.stringify({
        autosize: false,
        width: hostPx.w,
        height: hostPx.h,
        symbol,
        interval: cfg.interval,
        range: cfg.range,
        timezone: "exchange",
        theme: "light",
        backgroundColor: "#ffffff",
        gridColor: "rgba(46, 46, 46, 0.08)",
        style: "1",
        locale: "zh_CN",
        enable_publishing: false,
        allow_symbol_change: false,
        hide_side_toolbar: true,
        hide_top_toolbar: true,
        hide_legend: true,
        save_image: false,
        withdateranges: false,
        details: false,
        hotlist: false,
        calendar: false,
        show_popup_button: false,
        support_host: "https://www.tradingview.com",
      });
      container.appendChild(script);
      host.appendChild(container);

      failTimer = window.setTimeout(() => {
        if (cancelled) return;
        const iframe = host.querySelector("iframe");
        if (!iframe) setEmbedFailed(true);
      }, 12000);
    };

    void loadExchangeMap().then((map) => {
      if (cancelled) return;
      mountWidget(tradingViewSymbol(ticker, exchange, map));
    });

    return () => {
      cancelled = true;
      window.clearTimeout(failTimer);
      host.innerHTML = "";
    };
  }, [ticker, exchange, range, hostPx]);

  const chartLoading = !hostPx;

  return (
    <div ref={boxRef} className="chart-box tv-chart-box">
      <div ref={hostRef} className="tv-chart-host" />
      {chartLoading ? (
        <div className="tv-chart-loading" aria-hidden>
          <div className="chart-spinner" />
        </div>
      ) : null}
      {embedFailed ? (
        <div className="tv-chart-fallback" role="status">
          TradingView 加载失败，请检查网络或切换周期后重试
        </div>
      ) : null}
      <ChartOverlayBar range={range} onRangeChange={onRangeChange} />
    </div>
  );
}
