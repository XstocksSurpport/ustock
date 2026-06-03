import { ZonePanel } from "./ZonePanel";

/** 推特监控专区（占位，待接入 X API / 爬虫） */
export function TwitterMonitorCard() {
  return (
    <ZonePanel title="推特监控">
      <div className="zone-body">
      <div className="zone-tw">
        <div className="zone-tw-icon" aria-hidden>
          𝕏
        </div>
        <div className="zone-tw-text">
          <div className="zone-tw-label">即将上线</div>
          <div className="zone-tw-src">热门话题 · KOL · 舆情</div>
        </div>
      </div>
      </div>
    </ZonePanel>
  );
}
