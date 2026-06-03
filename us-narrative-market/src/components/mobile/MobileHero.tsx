import type { SectorStat } from "../../types";
import { changeClass, changeStr, fearGreedLabel } from "../../utils";

interface MobileHeroProps {
  sectors: SectorStat[];
  avgChange24h: number;
  fearScore: number | null;
  onSectorTap: (id: string) => void;
}

export function MobileHero({
  sectors,
  avgChange24h,
  fearScore,
  onSectorTap,
}: MobileHeroProps) {
  const top = [...sectors]
    .sort((a, b) => b.avgChange24h - a.avgChange24h)
    .slice(0, 8);
  const lead = top[0];

  return (
    <section className="mobile-hero" id="section-hero" aria-label="市场叙事热度">
      <div className="mobile-hero-head">
        <div>
          <p className="mobile-hero-eyebrow">Market Narrative Heat</p>
          <h2 className="mobile-hero-title">市场叙事热度</h2>
          {lead ? (
            <p className="mobile-hero-lead">
              领涨赛道 <strong>{lead.label}</strong>{" "}
              <span className={changeClass(lead.avgChange24h)}>
                {changeStr(lead.avgChange24h)}
              </span>
            </p>
          ) : null}
        </div>
        <div className="mobile-hero-metrics">
          <div className="mobile-hero-metric">
            <span className="mobile-hero-metric-label">全市场 24h</span>
            <span className={`mobile-hero-metric-val ${changeClass(avgChange24h)}`}>
              {changeStr(avgChange24h)}
            </span>
          </div>
          <div className="mobile-hero-metric">
            <span className="mobile-hero-metric-label">情绪指数</span>
            <span className="mobile-hero-metric-val">
              {fearScore != null ? `${fearScore}%` : "—"}
            </span>
            <span className="mobile-hero-metric-sub">
              {fearScore != null ? fearGreedLabel(fearScore) : ""}
            </span>
          </div>
        </div>
      </div>

      <div className="mobile-hero-carousel" role="list">
        {top.map((s) => (
          <button
            key={s.id}
            type="button"
            role="listitem"
            className="mobile-hero-chip"
            onClick={() => onSectorTap(s.id)}
          >
            <span className="mobile-hero-chip-dot" style={{ background: s.color }} />
            <span className="mobile-hero-chip-label">{s.label}</span>
            <span className={`mobile-hero-chip-chg ${changeClass(s.avgChange24h)}`}>
              {changeStr(s.avgChange24h)}
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}
