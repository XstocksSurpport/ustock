import type { SectorStat } from "../../types";
import { changeClass, changeStr, formatFlow } from "../../utils";

interface MobileNarrativeListProps {
  sectors: SectorStat[];
  activeId: string | null;
  onSectorTap: (id: string) => void;
}

export function MobileNarrativeList({
  sectors,
  activeId,
  onSectorTap,
}: MobileNarrativeListProps) {
  const items = [...sectors]
    .sort((a, b) => b.avgChange24h - a.avgChange24h)
    .slice(0, 6);

  return (
    <section className="mobile-narrative-list" id="section-narratives" aria-label="热门赛道">
      <h3 className="mobile-section-title">热门赛道</h3>
      <ul className="mobile-narrative-cards">
        {items.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              className={`mobile-narrative-card ${activeId === s.id ? "is-active" : ""}`}
              onClick={() => onSectorTap(s.id)}
            >
              <span
                className="mobile-narrative-icon"
                style={{ background: `${s.color}22`, color: s.color }}
                aria-hidden
              >
                {s.label.slice(0, 1)}
              </span>
              <span className="mobile-narrative-body">
                <span className="mobile-narrative-name">{s.label}</span>
                <span className="mobile-narrative-meta">
                  {s.count} 只 · 24h 资金流 {formatFlow(s.flow24h)}
                </span>
              </span>
              <span className="mobile-narrative-right">
                <span className={`mobile-narrative-chg ${changeClass(s.avgChange24h)}`}>
                  {changeStr(s.avgChange24h)}
                </span>
                <MiniSpark positive={s.avgChange24h >= 0} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function MiniSpark({ positive }: { positive: boolean }) {
  const h = positive ? [35, 42, 38, 55, 48, 70, 65, 85] : [80, 72, 68, 55, 50, 42, 38, 30];
  return (
    <span className={`mobile-mini-spark ${positive ? "up" : "down"}`} aria-hidden>
      {h.map((v, i) => (
        <span key={i} style={{ height: `${v}%` }} />
      ))}
    </span>
  );
}
