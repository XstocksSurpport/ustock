import { useEffect, useState } from "react";
import { tickerJsonFilename } from "../tickerStaticPath";

export interface ShareholderRow {
  rank: number;
  name: string;
  nameEn?: string;
  holderType: string;
  stakePct: string;
  shares?: number;
  asOf?: string;
  marketValue?: string;
}

export interface ShareholderData {
  ticker: string;
  source?: string;
  asOf?: string;
  institutionalOwnershipPct?: string;
  holders: ShareholderRow[];
}

interface ShareholderSheetProps {
  ticker: string;
  onClose: () => void;
}

function hasHolders(data: ShareholderData | null | undefined): boolean {
  return Boolean(data?.holders?.length);
}

async function fetchJson<T>(url: string): Promise<T | null> {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

async function loadShareholderData(
  ticker: string,
  refresh: boolean,
): Promise<{ data: ShareholderData | null; loading?: boolean }> {
  const tk = ticker.toUpperCase().trim();

  if (!refresh) {
    const staticData = await fetchJson<ShareholderData>(
      `/shareholders/${tickerJsonFilename(tk)}`,
    );
    if (hasHolders(staticData)) {
      return { data: staticData };
    }
  }

  const apiBody = await fetchJson<{ data?: ShareholderData; loading?: boolean }>(
    `/api/stock/${encodeURIComponent(tk)}/shareholders?refresh=${refresh ? 1 : 0}`,
  );
  if (hasHolders(apiBody?.data)) {
    return { data: apiBody!.data! };
  }
  return { data: apiBody?.data ?? null, loading: apiBody?.loading };
}

export function ShareholderSheet({ ticker, onClose }: ShareholderSheetProps) {
  const [data, setData] = useState<ShareholderData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;

    setLoading(true);
    setError(false);
    setData(null);

    const finish = (payload: ShareholderData | null, opts?: { loading?: boolean; failed?: boolean }) => {
      if (cancelled) return;
      if (hasHolders(payload)) {
        setData(payload);
        setError(false);
        setLoading(false);
        return;
      }
      if (opts?.loading) {
        setLoading(true);
        setError(false);
        return;
      }
      setLoading(false);
      setError(Boolean(opts?.failed));
    };

    const run = async (refresh: boolean, attempt = 0) => {
      const result = await loadShareholderData(ticker, refresh);
      if (cancelled) return;

      if (hasHolders(result.data)) {
        finish(result.data);
        return;
      }

      if (result.loading && attempt < 8) {
        finish(null, { loading: true });
        retryTimer = setTimeout(() => run(true, attempt + 1), 2000);
        return;
      }

      if (!refresh) {
        await run(true, 0);
        return;
      }

      finish(null, { failed: true });
    };

    void run(false);

    return () => {
      cancelled = true;
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [ticker]);

  const rows = data?.holders ?? [];

  return (
    <div
      className="modal-shareholder-sheet"
      role="dialog"
      aria-label={`${ticker} 股权结构`}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="modal-shareholder-head">
        <div className="modal-shareholder-head-text">
          <span className="modal-shareholder-title">股权结构</span>
          {data?.institutionalOwnershipPct ? (
            <span className="modal-shareholder-sub">机构持股约 {data.institutionalOwnershipPct}</span>
          ) : null}
        </div>
        <button type="button" className="modal-shareholder-close" onClick={onClose} aria-label="关闭">
          ×
        </button>
      </div>
      {loading ? (
        <p className="modal-shareholder-status">加载中…</p>
      ) : error || !rows.length ? (
        <p className="modal-shareholder-status">暂无机构持股数据</p>
      ) : (
        <ol className="modal-shareholder-list">
          {rows.map((row) => (
            <li key={row.rank} className="modal-shareholder-row">
              <span className="modal-shareholder-rank">{row.rank}</span>
              <span className="modal-shareholder-name" title={row.nameEn || row.name}>
                {row.name}
              </span>
              <span className="modal-shareholder-type">{row.holderType}</span>
              <span className="modal-shareholder-pct">{row.stakePct}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
