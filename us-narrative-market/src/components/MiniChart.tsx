import { useMemo, useState } from "react";
import { CHART_RANGE_OPTIONS, type ChartRange } from "../chartRanges";
import type { Candle } from "../types";

export type { ChartRange } from "../chartRanges";

type ChartMode = "line" | "candle";

interface MiniChartProps {
  candles: Candle[];
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
  loading?: boolean;
  /** 弹窗大图：白底、默认 K 线 */
  variant?: "default" | "modal";
  /** 使用图表顶部悬浮周期栏时隐藏底部工具条 */
  hideToolbar?: boolean;
}

export function MiniChart({
  candles,
  range,
  onRangeChange,
  loading = false,
  variant = "default",
  hideToolbar = false,
}: MiniChartProps) {
  const [mode, setMode] = useState<ChartMode>(variant === "modal" ? "candle" : "line");

  const bars = useMemo(() => candles.filter((b) => b.c > 0), [candles]);

  const layout = useMemo(() => {
    if (bars.length < 2) return null;
    const w = 100;
    const h = 100;
    const pad = { t: 6, r: 2, b: 2, l: 2 };
    const innerW = w - pad.l - pad.r;
    const innerH = h - pad.t - pad.b;
    const minV = Math.min(...bars.map((b) => b.l));
    const maxV = Math.max(...bars.map((b) => b.h));
    const span = maxV - minV || 1;
    const y = (v: number) => pad.t + innerH - ((v - minV) / span) * innerH;
    const bw = innerW / bars.length;
    const bodyW = Math.max(0.8, bw * 0.55);
    const path = bars
      .map((b, i) => {
        const x = pad.l + (i / (bars.length - 1)) * innerW;
        return `${x},${y(b.c)}`;
      })
      .join(" ");
    const steps = 4;
    const yLabels = Array.from({ length: steps + 1 }, (_, i) => maxV - (span * i) / steps);
    return { path, yLabels, y, bw, bodyW, pad, innerH, minV, maxV };
  }, [bars]);

  const boxClass = variant === "modal" ? "chart-box modal-chart" : "chart-box";

  return (
    <div className={boxClass}>
      {loading && (
        <div className="chart-loading-overlay" aria-busy="true">
          <div className="chart-spinner" />
        </div>
      )}
      {!layout ? (
        <div className="mini-chart-empty">{loading ? "" : "—"}</div>
      ) : (
        <>
          <div className="chart-y-labels">
            {layout.yLabels.map((v) => (
              <span key={v}>{v.toFixed(2)}</span>
            ))}
          </div>
          <svg className="mini-chart" viewBox="0 0 100 100" preserveAspectRatio="none">
            {[0.25, 0.5, 0.75].map((f) => (
              <line
                key={f}
                x1={0}
                x2={100}
                y1={layout.pad.t + layout.innerH * f}
                y2={layout.pad.t + layout.innerH * f}
                className="chart-grid"
              />
            ))}
            {mode === "line" ? (
              <polyline points={layout.path} className="chart-line" fill="none" />
            ) : (
              bars.map((b, i) => {
                const cx = layout.pad.l + i * layout.bw + layout.bw / 2;
                const up = b.c >= b.o;
                const color = up ? "#16c784" : "#ea3943";
                const top = layout.y(Math.max(b.o, b.c));
                const bot = layout.y(Math.min(b.o, b.c));
                return (
                  <g key={b.t}>
                    <line
                      x1={cx}
                      x2={cx}
                      y1={layout.y(b.h)}
                      y2={layout.y(b.l)}
                      stroke={color}
                      strokeWidth={0.4}
                    />
                    <rect
                      x={cx - layout.bodyW / 2}
                      y={top}
                      width={layout.bodyW}
                      height={Math.max(0.5, bot - top)}
                      fill={color}
                    />
                  </g>
                );
              })
            )}
          </svg>
        </>
      )}
      {!hideToolbar ? (
        <div className="chart-toolbar">
          <div className="chart-ranges">
            {CHART_RANGE_OPTIONS.map((r) => (
              <button
                key={r}
                type="button"
                className={range === r ? "active" : ""}
                onClick={() => onRangeChange(r)}
              >
                {r}
              </button>
            ))}
          </div>
          <div className="chart-modes">
            <button
              type="button"
              className={mode === "line" ? "active" : ""}
              onClick={() => setMode("line")}
              aria-label="折线"
            >
              ∿
            </button>
            <button
              type="button"
              className={mode === "candle" ? "active" : ""}
              onClick={() => setMode("candle")}
              aria-label="K线"
            >
              ▮
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
