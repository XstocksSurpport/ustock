import { useEffect, useRef, useState } from "react";
import {
  prefetchFlashNewsFull,
  sanitizeNewsRow,
  type PolicyNewsItem,
} from "../flashNews";
import { hydrateZoneSnapshot, readZoneSession, refreshZoneLive } from "../zoneSnapshot";
import { FlashNewsPopover } from "./FlashNewsPopover";
import { ZonePanel } from "./ZonePanel";

export type { PolicyNewsItem } from "../flashNews";

export interface PolicyZoneData {
  fingerprint?: string;
  items: PolicyNewsItem[];
  news?: PolicyNewsItem[];
}

const STORAGE_KEY = "zone-policy";
const FP_KEY = "zone-policy-fp";
const POLL_MS = 90 * 1000;
const HISTORY_MAX = 100;
const PREFETCH_FULL = 12;

function isMostlyChinese(s: string): boolean {
  const cjk = (s.match(/[\u4e00-\u9fff]/g) || []).length;
  return cjk >= Math.max(4, s.length * 0.2);
}

function rowTitle(row: PolicyNewsItem): string {
  const zh = row.titleZh?.trim();
  if (zh && isMostlyChinese(zh)) {
    return zh.length > 30 ? `${zh.slice(0, 29)}…` : zh;
  }
  const v = (row.value || row.title || "—").trim();
  return v.length > 30 ? `${v.slice(0, 29)}…` : v;
}

function prepareRows(raw: PolicyNewsItem[]): PolicyNewsItem[] {
  const out: PolicyNewsItem[] = [];
  const seen = new Set<string>();
  for (const row of raw) {
    if (!row.id || seen.has(row.id)) continue;
    seen.add(row.id);
    const clean = sanitizeNewsRow(row);
    if (!clean.value || clean.value === "—") continue;
    if (!clean.titleZh && !clean.body && !clean.title) continue;
    out.push(clean);
    if (out.length >= HISTORY_MAX) break;
  }
  return out;
}

export function PolicyZoneCard() {
  const [data, setData] = useState<PolicyZoneData | null>(() =>
    readZoneSession<PolicyZoneData>(STORAGE_KEY)
  );
  const [hasNew, setHasNew] = useState(false);
  const [selected, setSelected] = useState<PolicyNewsItem | null>(null);
  const fpRef = useRef<string | null>(
    typeof sessionStorage !== "undefined" ? sessionStorage.getItem(FP_KEY) : null
  );

  const applyData = (next: PolicyZoneData) => {
    const fp = next.fingerprint ?? "";
    if (fp && fpRef.current && fp !== fpRef.current) {
      setHasNew(true);
    }
    if (fp) {
      fpRef.current = fp;
      try {
        sessionStorage.setItem(FP_KEY, fp);
      } catch {
        /* ignore */
      }
    }
    setData(next);
    const rows = prepareRows(next.news ?? next.items ?? []);
    prefetchFlashNewsFull(rows.slice(0, PREFETCH_FULL));
  };

  useEffect(() => {
    hydrateZoneSnapshot<PolicyZoneData>(
      STORAGE_KEY,
      "/policy_zone.json",
      "/api/macro/policy-zone",
      applyData
    );
    const id = window.setInterval(() => {
      refreshZoneLive<PolicyZoneData>(
        STORAGE_KEY,
        "/api/macro/policy-zone",
        applyData
      );
    }, POLL_MS);
    return () => window.clearInterval(id);
  }, []);

  const rows = prepareRows(data?.news ?? data?.items ?? []);

  return (
    <>
      <ZonePanel title="快讯" badge={hasNew}>
        <div className="zone-policy-scroll">
          <ul className="zone-rows zone-rows--policy">
            {rows.length ? (
              rows.map((row, index) => (
                <li key={row.id} className="zone-rows-item zone-policy-row">
                  <button
                    type="button"
                    className="zone-policy-hit"
                    onClick={() => {
                      setHasNew(false);
                      setSelected(row);
                    }}
                    title="点击查看全文"
                  >
                    <span
                      className={
                        index < 3
                          ? "zone-policy-idx zone-policy-idx--blue"
                          : "zone-policy-idx zone-policy-idx--muted"
                      }
                      aria-hidden
                    >
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span className="zone-rows-v">{rowTitle(row)}</span>
                    {row.sub ? (
                      <span className="zone-rows-s">{row.sub}</span>
                    ) : null}
                  </button>
                </li>
              ))
            ) : (
              <li className="zone-rows-item zone-policy-row">
                <span className="zone-rows-v">暂无</span>
              </li>
            )}
          </ul>
        </div>
      </ZonePanel>
      {selected ? (
        <FlashNewsPopover item={selected} onClose={() => setSelected(null)} />
      ) : null}
    </>
  );
}
