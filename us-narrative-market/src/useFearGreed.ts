import { useEffect, useState } from "react";
import { fearGreedLabel } from "./utils";
import { hydrateZoneSnapshot, readZoneSession } from "./zoneSnapshot";

export interface FearGreedData {
  score: number | null;
  label?: string;
  rating?: string;
  source?: string;
  updated?: string;
}

const STORAGE_KEY = "zone-fear-greed";

export function useFearGreed(): FearGreedData {
  const [data, setData] = useState<FearGreedData | null>(() =>
    readZoneSession<FearGreedData>(STORAGE_KEY)
  );

  useEffect(() => {
    hydrateZoneSnapshot<FearGreedData>(
      STORAGE_KEY,
      "/fear_greed.json",
      "/api/market/fear-greed",
      setData
    );
  }, []);

  const score = data?.score ?? null;
  const label =
    data?.label ?? (score != null ? fearGreedLabel(score) : "—");

  return { score, label, rating: data?.rating, source: data?.source };
}
