import { useEffect, useState } from "react";
import { fetchJson, readZoneSession, writeZoneSession } from "./zoneSnapshot";

export interface CapitalFlowLeaderRow {
  ticker: string;
  flowUsd: number;
  sessionDate?: string;
}

export interface CapitalFlowLeadersData {
  leaders: CapitalFlowLeaderRow[];
  asOf?: string;
  updated?: string;
  source?: string;
  method?: string;
  note?: string;
}

const STORAGE_KEY = "zone-capital-flow";
const SNAP_MS = 2000;
const API_MS = 4000;
const POLL_MS = 5 * 60 * 1000;

export function useCapitalFlowLeaders(): {
  data: CapitalFlowLeadersData | null;
  loading: boolean;
} {
  const [data, setData] = useState<CapitalFlowLeadersData | null>(() => {
    const cached = readZoneSession<CapitalFlowLeadersData>(STORAGE_KEY);
    return cached?.leaders?.length ? cached : null;
  });
  const [loading, setLoading] = useState(() => !data);

  useEffect(() => {
    const apply = (body: CapitalFlowLeadersData | null | undefined, isLoading: boolean) => {
      if (body?.leaders?.length) {
        setData(body);
        writeZoneSession(STORAGE_KEY, body);
        setLoading(isLoading);
      } else {
        setLoading(isLoading || !body);
      }
    };

    const cached = readZoneSession<CapitalFlowLeadersData>(STORAGE_KEY);
    if (cached?.leaders?.length) {
      setData(cached);
      setLoading(false);
    }

    void (async () => {
      const snap = await fetchJson<{ data?: CapitalFlowLeadersData }>(
        "/capital_flow_leaders.json",
        SNAP_MS,
      );
      if (snap?.data?.leaders?.length) {
        apply(snap.data, false);
      }

      const live = await fetchJson<{
        data?: CapitalFlowLeadersData;
        loading?: boolean;
      }>("/api/market/capital-flow-leaders", API_MS);
      if (live?.data) {
        apply(live.data, !!live.loading);
      } else if (!snap?.data?.leaders?.length) {
        setLoading(true);
      }
    })();

    const id = window.setInterval(() => {
      void (async () => {
        const live = await fetchJson<{
          data?: CapitalFlowLeadersData;
          loading?: boolean;
        }>(`/api/market/capital-flow-leaders?_=${Date.now()}`, API_MS, true);
        if (live?.data?.leaders?.length) {
          apply(live.data, !!live.loading);
        } else if (live?.data) {
          setLoading(!!live.loading);
        }
      })();
    }, POLL_MS);

    return () => clearInterval(id);
  }, []);

  return { data, loading };
}
