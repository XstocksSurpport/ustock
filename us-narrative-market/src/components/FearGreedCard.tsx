import { useFearGreed } from "../useFearGreed";
import { ZonePanel } from "./ZonePanel";

function fgToneClass(score: number | null): string {
  if (score == null) return "";
  if (score <= 25) return "zone-fg--extreme-fear";
  if (score <= 50) return "zone-fg--fear";
  if (score <= 75) return "zone-fg--greed";
  return "zone-fg--extreme-greed";
}

export function FearGreedCard() {
  const { score, label } = useFearGreed();
  const pct = score != null ? Math.max(0, Math.min(100, score)) : 0;

  return (
    <ZonePanel title="情绪指数">
      <div className={`zone-fg ${fgToneClass(score)}`}>
        <div
          className="zone-fg-ring"
          style={{
            background: `conic-gradient(#f59e0b ${pct * 3.6}deg, var(--border) 0)`,
          }}
        >
          <span>{score != null ? `${score}` : "—"}</span>
        </div>
        <div className="zone-fg-text">
          <div className="zone-fg-label">{label}</div>
          <div className="zone-fg-src">CNN Fear & Greed</div>
        </div>
      </div>
    </ZonePanel>
  );
}
