import { useEffect, useRef, useState } from "react";
import { CHART_RANGE_OPTIONS, type ChartRange } from "../chartRanges";

interface ChartOverlayBarProps {
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
}

export function ChartOverlayBar({ range, onRangeChange }: ChartOverlayBarProps) {
  const rangeMenuRef = useRef<HTMLDivElement>(null);
  const [rangeMenuOpen, setRangeMenuOpen] = useState(false);

  useEffect(() => {
    setRangeMenuOpen(false);
  }, [range]);

  useEffect(() => {
    if (!rangeMenuOpen) return;
    const onPointerDown = (e: PointerEvent) => {
      if (rangeMenuRef.current && !rangeMenuRef.current.contains(e.target as Node)) {
        setRangeMenuOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [rangeMenuOpen]);

  return (
    <div className="chart-overlay-bar">
      <select
        className="chart-range-select chart-range-select--desktop"
        value={range}
        aria-label="K线周期"
        onChange={(e) => onRangeChange(e.target.value as ChartRange)}
      >
        {CHART_RANGE_OPTIONS.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      <div className="chart-range-menu chart-range-menu--mobile" ref={rangeMenuRef}>
        <button
          type="button"
          className="chart-range-trigger"
          aria-label="K线周期"
          aria-expanded={rangeMenuOpen}
          onClick={() => setRangeMenuOpen((o) => !o)}
        >
          {range}
        </button>
        {rangeMenuOpen ? (
          <ul className="chart-range-popover" role="listbox" aria-label="K线周期">
            {CHART_RANGE_OPTIONS.map((r) => (
              <li key={r} role="option" aria-selected={r === range}>
                <button
                  type="button"
                  className={r === range ? "active" : ""}
                  onClick={() => {
                    onRangeChange(r);
                    setRangeMenuOpen(false);
                  }}
                >
                  {r}
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </div>
  );
}
