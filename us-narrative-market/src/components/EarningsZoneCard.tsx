import { useEffect, useMemo, useState } from "react";
import { loadNameZhMap, nameZhDisplay } from "../stockNames";
import type { Stock } from "../types";
import {
  hydrateZoneSnapshot,
  readZoneSession,
  refreshZoneLive,
} from "../zoneSnapshot";
import { EarnHighlightText } from "./EarnHighlightText";
import type { EarnHighlightPart } from "../earnHighlight";
import { ZonePanel } from "./ZonePanel";

export interface EarningsItem {
  ticker: string;
  nameEn: string;
  nameZh?: string;
  when: string;
  highlight?: string;
  highlightParts?: EarnHighlightPart[];
  summary?: string;
}

export interface EarningsZoneData {
  todayCount?: number;
  items: EarningsItem[];
  universeOnly?: boolean;
}

const STORAGE_KEY = "zone-earnings";
const POLL_MS = 90 * 1000;

interface EarningsZoneCardProps {
  stocks: Stock[];
  onOpenTicker: (ticker: string) => void;
}

export function EarningsZoneCard({ stocks, onOpenTicker }: EarningsZoneCardProps) {
  const [data, setData] = useState<EarningsZoneData | null>(() =>
    readZoneSession<EarningsZoneData>(STORAGE_KEY)
  );
  const [, setZhReady] = useState(0);

  const siteTickers = useMemo(
    () => new Set(stocks.map((s) => s.ticker.toUpperCase())),
    [stocks]
  );

  useEffect(() => {
    loadNameZhMap().then(() => setZhReady((n) => n + 1));
  }, []);

  useEffect(() => {
    hydrateZoneSnapshot<EarningsZoneData>(
      STORAGE_KEY,
      "/earnings_zone.json",
      "/api/market/earnings-zone",
      setData
    );
    const id = window.setInterval(() => {
      refreshZoneLive<EarningsZoneData>(
        STORAGE_KEY,
        "/api/market/earnings-zone",
        setData
      );
    }, POLL_MS);
    return () => window.clearInterval(id);
  }, []);

  const rows = useMemo(() => {
    const seen = new Set<string>();
    const out: EarningsItem[] = [];
    for (const row of data?.items ?? []) {
      const tk = row.ticker.split("/")[0].toUpperCase();
      if (!tk || seen.has(tk)) continue;
      if (siteTickers.size > 0 && !siteTickers.has(tk)) continue;
      seen.add(tk);
      out.push(row);
    }
    return out;
  }, [data, siteTickers]);

  return (
    <ZonePanel title="最新财报">
      <div className="zone-earn-scroll">
        <ul className="zone-earn-list zone-lane-table">
          {rows.length ? (
            rows.map((row) => {
              const tk = row.ticker.split("/")[0].toUpperCase();
              const name = nameZhDisplay(row.ticker, row);
              const hl = row.highlight?.trim() || row.when;
              const inSite = siteTickers.has(tk);
              return (
                <li key={`${row.ticker}-${row.when}`} className="zone-lane-row zone-earn-item">
                  <span className="zone-lane-k zone-earn-co" title={`${tk} ${name}`}>
                    {inSite ? (
                      <button
                        type="button"
                        className="zone-earn-link"
                        onClick={() => onOpenTicker(tk)}
                        title={`查看 ${tk} 行情与资料`}
                      >
                        <span className="zone-earn-tk">{tk}</span>
                        {name !== "—" ? (
                          <span className="zone-earn-name">{name}</span>
                        ) : null}
                      </button>
                    ) : (
                      <>
                        <span className="zone-earn-tk">{tk}</span>
                        {name !== "—" ? (
                          <span className="zone-earn-name">{name}</span>
                        ) : null}
                      </>
                    )}
                  </span>
                  <span
                    className="zone-lane-v zone-earn-hl"
                    title={row.summary?.trim() || hl}
                  >
                    <EarnHighlightText
                      highlight={hl}
                      parts={row.highlightParts}
                    />
                  </span>
                </li>
              );
            })
          ) : (
            <li className="zone-earn-empty">暂无收录股票近期财报</li>
          )}
        </ul>
      </div>
    </ZonePanel>
  );
}
