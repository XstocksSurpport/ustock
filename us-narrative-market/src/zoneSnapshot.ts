/** 专区：先读静态 JSON / sessionStorage，后台再拉 API，不阻塞首屏 */

const SNAP_MS = 2500;
const API_MS = 8000;

export async function fetchJson<T>(
  url: string,
  ms: number,
  noCache = false
): Promise<T | null> {
  const ctrl = new AbortController();
  const t = window.setTimeout(() => ctrl.abort(), ms);
  try {
    const res = await fetch(url, {
      signal: ctrl.signal,
      cache: noCache ? "no-store" : "default",
    });
    clearTimeout(t);
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    clearTimeout(t);
    return null;
  }
}

export function readZoneSession<T>(key: string): T | null {
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { data?: T };
    return parsed?.data ?? (parsed as T);
  } catch {
    return null;
  }
}

export function writeZoneSession(key: string, data: unknown): void {
  try {
    sessionStorage.setItem(key, JSON.stringify({ data }));
  } catch {
    /* quota */
  }
}

export function hydrateZoneSnapshot<T extends object>(
  storageKey: string,
  snapshotUrl: string,
  apiUrl: string,
  onData: (data: T) => void
): void {
  const cached = readZoneSession<T>(storageKey);
  if (cached) onData(cached);

  void (async () => {
    const snap = await fetchJson<{ data?: T }>(snapshotUrl, SNAP_MS);
    if (snap?.data) {
      onData(snap.data);
      writeZoneSession(storageKey, snap.data);
    }
    const live = await fetchJson<{ data?: T }>(apiUrl, API_MS);
    if (live?.data) {
      onData(live.data);
      writeZoneSession(storageKey, live.data);
    }
  })();
}

/** 轮询专用：只拉 API，避免静态快照覆盖最新列表 */
export function refreshZoneLive<T extends object>(
  storageKey: string,
  apiUrl: string,
  onData: (data: T) => void
): void {
  const sep = apiUrl.includes("?") ? "&" : "?";
  const url = `${apiUrl}${sep}_=${Date.now()}`;
  void (async () => {
    const live = await fetchJson<{ data?: T }>(url, API_MS, true);
    if (live?.data) {
      onData(live.data);
      writeZoneSession(storageKey, live.data);
    }
  })();
}
