import { useEffect, useState } from "react";
import { hydrateZoneSnapshot, readZoneSession } from "../zoneSnapshot";
import { ZonePanel } from "./ZonePanel";

export interface MacroItem {
  id: string;
  label: string;
  value: string;
  sub: string;
  meta?: string;
  asOf?: string;
  trend?: "up" | "down" | "flat";
}

export interface CpiZoneData {
  items: MacroItem[];
}

const STORAGE_KEY = "zone-cpi";
const ROW_ORDER = ["cpi", "core_cpi", "nfp", "unrate", "fomc"] as const;

const ROW_LABEL: Record<string, string> = {
  cpi: "CPI",
  core_cpi: "Core",
  nfp: "非农",
  unrate: "失业",
  fomc: "FOMC",
};

function yoyFromRow(row: MacroItem): string {
  if (row.meta?.trim()) return row.meta.trim();
  const m = row.sub.match(/([+-]?\d+\.?\d*)%/);
  return m ? `${m[1]}%` : "—";
}

function rowDisplay(row: MacroItem): string {
  if (row.id === "cpi" || row.id === "core_cpi") return yoyFromRow(row);
  return row.value || "—";
}

function rowTrend(row: MacroItem): "up" | "down" | "flat" {
  const t = row.trend;
  if (t === "up" || t === "down" || t === "flat") return t;
  const m = row.sub.match(/环比\s*([+-]?\d+\.?\d*)\s*pp/);
  if (m) {
    const d = parseFloat(m[1]);
    if (d > 0.005) return "up";
    if (d < -0.005) return "down";
    return "flat";
  }
  const v = rowDisplay(row);
  if (v.startsWith("+")) return "up";
  if (v.startsWith("−") || v.startsWith("-")) return "down";
  return "flat";
}

/** FRED asOf → YYYY/MM/DD（优先完整日期） */
export function formatMacroAsOf(row: MacroItem): string {
  const raw = (row.asOf || "").trim();
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (iso) return `${iso[1]}/${iso[2]}/${iso[3]}`;
  const ym = raw.match(/^(\d{4})-(\d{2})$/);
  if (ym) return `${ym[1]}/${ym[2]}/01`;
  const fromSub = row.sub.match(/(\d{4})-(\d{2})(?:-(\d{2}))?/);
  if (fromSub) {
    const d = fromSub[3] || "01";
    return `${fromSub[1]}/${fromSub[2]}/${d}`;
  }
  const fromMeta = (row.meta || "").match(/^(\d{4})-(\d{2})$/);
  if (fromMeta) return `${fromMeta[1]}/${fromMeta[2]}/01`;
  return "—";
}

export function CpiZoneCard() {
  const [data, setData] = useState<CpiZoneData | null>(() =>
    readZoneSession<CpiZoneData>(STORAGE_KEY)
  );

  useEffect(() => {
    hydrateZoneSnapshot<CpiZoneData>(
      STORAGE_KEY,
      "/cpi_zone.json",
      "/api/macro/cpi-zone",
      setData
    );
  }, []);

  const items = data?.items ?? [];
  const rows = ROW_ORDER.map((id) => items.find((x) => x.id === id)).filter(Boolean) as MacroItem[];

  return (
    <ZonePanel title="金融数据">
      <ul className="zone-cpi-table" role="list">
        {rows.map((row) => {
          const trend = rowTrend(row);
          const display = rowDisplay(row);
          return (
          <li key={row.id} className="zone-cpi-row" role="listitem">
            <span className="zone-cpi-k">{ROW_LABEL[row.id] ?? row.label}</span>
            <span className="zone-cpi-v">
              {trend !== "flat" ? (
                <span
                  className={`zone-cpi-arrow ${trend === "up" ? "up" : "down"}`}
                  aria-hidden
                >
                  {trend === "up" ? "↑" : "↓"}
                </span>
              ) : null}
              <span className="zone-cpi-num">{display}</span>
            </span>
            <time className="zone-cpi-d" dateTime={row.asOf || undefined}>
              {formatMacroAsOf(row)}
            </time>
          </li>
          );
        })}
      </ul>
    </ZonePanel>
  );
}
