import { useEffect, useState } from "react";

export interface FilingRow {
  form: string;
  label: string;
  filingDate: string;
  reportDate: string;
  items?: string;
  url: string;
  viewerUrl?: string;
}

export interface FilingsData {
  ticker: string;
  companyName?: string;
  source?: string;
  asOf?: string;
  filings: FilingRow[];
}

interface FilingsSheetProps {
  ticker: string;
  onClose: () => void;
}

function hasFilings(data: FilingsData | null | undefined): boolean {
  return Boolean(data?.filings?.length);
}

import { tickerJsonFilename } from "../tickerStaticPath";

function filingsStaticPath(ticker: string): string {
  return `/filings/${tickerJsonFilename(ticker)}`;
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

async function loadFilingsData(
  ticker: string,
  refresh: boolean,
): Promise<{ data: FilingsData | null; loading?: boolean }> {
  const tk = ticker.toUpperCase().trim();

  if (!refresh) {
    const staticData = await fetchJson<FilingsData>(filingsStaticPath(tk));
    if (hasFilings(staticData)) {
      return { data: staticData };
    }
  }

  const apiBody = await fetchJson<{ data?: FilingsData; loading?: boolean }>(
    `/api/stock/${encodeURIComponent(tk)}/filings?refresh=${refresh ? 1 : 0}`,
  );
  if (hasFilings(apiBody?.data)) {
    return { data: apiBody!.data! };
  }
  return { data: apiBody?.data ?? null, loading: apiBody?.loading };
}

export function FilingsSheet({ ticker, onClose }: FilingsSheetProps) {
  const [data, setData] = useState<FilingsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;

    setLoading(true);
    setError(false);
    setData(null);

    const finish = (payload: FilingsData | null, opts?: { loading?: boolean; failed?: boolean }) => {
      if (cancelled) return;
      if (hasFilings(payload)) {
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
      const result = await loadFilingsData(ticker, refresh);
      if (cancelled) return;

      if (hasFilings(result.data)) {
        finish(result.data);
        return;
      }

      if (result.loading && attempt < 6) {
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

  const rows = data?.filings ?? [];

  return (
    <div
      className="modal-shareholder-sheet modal-filings-sheet"
      role="dialog"
      aria-label={`${ticker} 财报披露`}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="modal-shareholder-head">
        <div className="modal-shareholder-head-text">
          <span className="modal-shareholder-title">财报披露</span>
          <span className="modal-shareholder-sub">
            {data?.companyName ? `${data.companyName} · ` : ""}
            SEC EDGAR 真实申报
          </span>
        </div>
        <button type="button" className="modal-shareholder-close" onClick={onClose} aria-label="关闭">
          ×
        </button>
      </div>
      {loading ? (
        <p className="modal-shareholder-status">加载中…</p>
      ) : error || !rows.length ? (
        <p className="modal-shareholder-status">暂无 SEC 财报披露记录</p>
      ) : (
        <ol className="modal-shareholder-list modal-filings-list">
          {rows.map((row, i) => (
            <li key={`${row.form}-${row.filingDate}-${i}`} className="modal-filings-row">
              <span className="modal-filings-form">{row.label}</span>
              <span className="modal-filings-dates">
                申报 {row.filingDate}
                {row.reportDate && row.reportDate !== row.filingDate
                  ? ` · 报告期 ${row.reportDate}`
                  : ""}
              </span>
              <a
                className="modal-filings-link"
                href={row.viewerUrl || row.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                SEC
              </a>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
