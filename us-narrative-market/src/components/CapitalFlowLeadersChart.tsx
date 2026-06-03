import { useMemo } from "react";
import {
  flowAxisGridTicks,
  flowAxisLabelAlign,
  flowAxisLabelTicks,
  flowAxisLimit,
  formatFlowAxisUsd,
} from "../capitalFlowLeaders";
import {
  useCapitalFlowLeaders,
  type CapitalFlowLeaderRow,
} from "../useCapitalFlowLeaders";

interface CapitalFlowLeadersChartProps {
  onOpenTicker?: (ticker: string) => void;
}

export function CapitalFlowLeadersChart({
  onOpenTicker,
}: CapitalFlowLeadersChartProps) {
  const { data: zone, loading } = useCapitalFlowLeaders();
  const rows = zone?.leaders ?? [];
  const source = zone?.source ?? "Yahoo Finance · Chaikin 资金流向";

  const maxAbs = useMemo(() => {
    if (!rows.length) return 1;
    return Math.max(...rows.map((r) => Math.abs(r.flowUsd)), 1);
  }, [rows]);

  const axisMax = useMemo(() => flowAxisLimit(maxAbs), [maxAbs]);
  const gridTicks = useMemo(() => flowAxisGridTicks(axisMax), [axisMax]);
  const labelTicks = useMemo(() => flowAxisLabelTicks(axisMax), [axisMax]);

  if (!rows.length) {
    return (
      <div className="capital-flow-panel">
        <div className="capital-flow-head">
          <h2 className="capital-flow-title">资金流向领跑者</h2>
          <p className="capital-flow-sub">
            {loading ? "后台拉取行情中，约需数十秒…" : source}
          </p>
        </div>
        <p className="capital-flow-empty">
          {loading ? "首次加载或缓存过期，请稍候" : "暂无资金流向数据"}
        </p>
      </div>
    );
  }

  return (
    <div className="capital-flow-panel">
      <div className="capital-flow-head">
        <div>
          <h2 className="capital-flow-title">资金流向领跑者</h2>
          <p className="capital-flow-sub">
            右侧净流入、左侧净流出 · {source}
            {loading ? " · 更新中" : ""}
          </p>
        </div>
      </div>

      <div className="capital-flow-plot" role="img" aria-label="个股资金流向对比图">
        <div className="capital-flow-grid" aria-hidden>
          {gridTicks.map((t) => {
            const pct = ((t + axisMax) / (axisMax * 2)) * 100;
            return (
              <span
                key={t}
                className={`capital-flow-grid-line ${t === 0 ? "is-zero" : ""}`}
                style={{ left: `${pct}%` }}
              />
            );
          })}
        </div>

        <div className="capital-flow-rows">
          {rows.map((row: CapitalFlowLeaderRow) => {
            const pct = (Math.abs(row.flowUsd) / (axisMax * 2)) * 100;
            const positive = row.flowUsd >= 0;
            return (
              <div className="capital-flow-row" key={row.ticker}>
                {onOpenTicker ? (
                  <button
                    type="button"
                    className="capital-flow-ticker"
                    onClick={() => onOpenTicker(row.ticker)}
                  >
                    {row.ticker}
                  </button>
                ) : (
                  <span className="capital-flow-ticker">{row.ticker}</span>
                )}
                <div className="capital-flow-bar-track">
                  <span className="capital-flow-zero" aria-hidden />
                  <span
                    className={`capital-flow-bar ${positive ? "in" : "out"}`}
                    style={
                      positive
                        ? { width: `${pct}%`, left: "50%" }
                        : { width: `${pct}%`, right: "50%" }
                    }
                    title={formatFlowAxisUsd(row.flowUsd)}
                  />
                </div>
              </div>
            );
          })}
        </div>

        <div className="capital-flow-axis" aria-hidden>
          {labelTicks.map((t) => {
            const pct = ((t + axisMax) / (axisMax * 2)) * 100;
            const align = flowAxisLabelAlign(t, axisMax);
            return (
              <span
                key={`lbl-${t}`}
                className={`capital-flow-axis-tick align-${align}`}
                style={{ left: `${pct}%` }}
              >
                {formatFlowAxisUsd(t)}
              </span>
            );
          })}
        </div>
      </div>
    </div>
  );
}
