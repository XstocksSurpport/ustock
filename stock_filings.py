"""
SEC EDGAR 财报披露 — 10-K / 10-Q / 业绩类 8-K 等，数据来自 data.sec.gov（真实申报）。
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from ticker_static_files import ticker_json_basename as filings_json_basename

ROOT = Path(__file__).resolve().parent
FILINGS_DIR = ROOT / "cache" / "filings"
PUBLIC_FILINGS_DIR = ROOT / "us-narrative-market" / "public" / "filings"
CACHE_TTL = int(os.environ.get("FILINGS_CACHE_TTL", str(3 * 24 * 3600)))
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_USER_AGENT = os.environ.get(
    "SEC_USER_AGENT",
    "UStock/1.0 (market-data; filings@ustock.local)",
)

# 财报相关表单
FILING_FORMS = frozenset(
    {
        "10-K",
        "10-Q",
        "10-K/A",
        "10-Q/A",
        "8-K",
        "6-K",
        "20-F",
        "40-F",
    }
)

FORM_LABEL_ZH: dict[str, str] = {
    "10-K": "年报 10-K",
    "10-Q": "季报 10-Q",
    "10-K/A": "年报修正",
    "10-Q/A": "季报修正",
    "8-K": "8-K 公告",
    "6-K": "境外披露 6-K",
    "20-F": "年报 20-F",
    "40-F": "年报 40-F",
}


def _headers() -> dict[str, str]:
    return {"User-Agent": SEC_USER_AGENT, "Accept": "application/json"}


def _cache_path(ticker: str) -> Path:
    return FILINGS_DIR / filings_json_basename(ticker)


def _sec_archives_url(cik: str, accession: str, primary_doc: str) -> str:
    cik_int = str(int(cik))
    acc_nodash = accession.replace("-", "")
    doc = (primary_doc or "").lstrip("/")
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}"


def _sec_viewer_url(cik: str, accession: str) -> str:
    cik_int = str(int(cik))
    return (
        "https://www.sec.gov/cgi-bin/viewer"
        f"?action=view&cik={cik_int}&accession_number={accession}&xbrl_type=v"
    )


def _form_label_zh(form: str, items: str) -> str:
    items = items or ""
    if form == "8-K" and "2.02" in items:
        return "业绩披露 8-K"
    if form == "8-K" and "2.05" in items:
        return "重组披露 8-K"
    return FORM_LABEL_ZH.get(form, form)


@lru_cache(maxsize=1)
def _load_ticker_cik_map() -> dict[str, str]:
    try:
        r = httpx.get(SEC_TICKERS_URL, headers=_headers(), timeout=45.0)
        if r.status_code != 200:
            return {}
        out: dict[str, str] = {}
        for row in r.json().values():
            tk = str(row.get("ticker") or "").upper().strip()
            cik = str(row.get("cik_str") or "").strip()
            if tk and cik:
                out[tk] = cik.zfill(10)
        return out
    except Exception:
        return {}


def resolve_cik(ticker: str) -> str:
    t = ticker.upper().strip()
    m = _load_ticker_cik_map()
    if t in m:
        return m[t]
    for variant in (t.replace(".", "-"), t.replace("-", "."), t.split("/")[0]):
        if variant in m:
            return m[variant]
    return ""


def fetch_sec_filings(ticker: str, *, limit: int = 12) -> dict[str, Any]:
    sym = ticker.upper().strip()
    cik = resolve_cik(sym)
    if not cik:
        return {"ticker": sym, "filings": [], "source": "SEC EDGAR", "error": "cik_not_found"}

    time.sleep(0.12)
    try:
        r = httpx.get(
            SEC_SUBMISSIONS.format(cik=cik),
            headers=_headers(),
            timeout=30.0,
        )
        if r.status_code != 200:
            return {"ticker": sym, "filings": [], "source": "SEC EDGAR", "error": f"sec_{r.status_code}"}
        body = r.json()
    except Exception as e:
        return {"ticker": sym, "filings": [], "source": "SEC EDGAR", "error": str(e)}

    recent = (body.get("filings") or {}).get("recent") or {}
    forms: list[str] = recent.get("form") or []
    n = len(forms)

    def col(name: str, i: int) -> str:
        arr = recent.get(name) or []
        if i < len(arr) and arr[i] is not None:
            return str(arr[i])
        return ""

    filings: list[dict[str, Any]] = []
    for i in range(n):
        form = col("form", i).strip()
        if form not in FILING_FORMS:
            continue
        accession = col("accessionNumber", i)
        primary = col("primaryDocument", i)
        if not accession:
            continue
        filing_date = col("filingDate", i)
        report_date = col("reportDate", i)
        items = col("items", i)
        label = _form_label_zh(form, items)
        filings.append(
            {
                "form": form,
                "label": label,
                "filingDate": filing_date,
                "reportDate": report_date or filing_date,
                "items": items,
                "url": _sec_archives_url(cik, accession, primary),
                "viewerUrl": _sec_viewer_url(cik, accession),
            }
        )
        if len(filings) >= limit:
            break

    return {
        "ticker": sym,
        "cik": cik,
        "companyName": str(body.get("name") or ""),
        "source": "SEC EDGAR",
        "asOf": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "updated": datetime.now(timezone.utc).isoformat(),
        "filings": filings,
    }


def load_filings_disk(ticker: str) -> dict[str, Any] | None:
    path = _cache_path(ticker)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_filings_cached(ticker: str) -> dict[str, Any] | None:
    path = _cache_path(ticker)
    if path.exists():
        age = time.time() - path.stat().st_mtime
        if age < CACHE_TTL:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("filings"):
                    return data
            except Exception:
                pass
    return None


def publish_filings_public(data: dict[str, Any]) -> None:
    tk = str(data.get("ticker") or "").upper().strip()
    if not tk or not data.get("filings"):
        return
    PUBLIC_FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    # 与 cache 一致：HEI/A → HEI_A.json，避免路径中的 /
    (PUBLIC_FILINGS_DIR / filings_json_basename(tk)).write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )


def save_filings_cache(data: dict[str, Any]) -> None:
    tk = str(data.get("ticker") or "").upper().strip()
    if not tk:
        return
    FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(tk).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    publish_filings_public(data)


def get_filings(ticker: str, *, refresh: bool = False) -> dict[str, Any]:
    sym = ticker.upper().strip()
    if not refresh:
        cached = load_filings_cached(sym)
        if cached and cached.get("filings"):
            return cached
        disk = load_filings_disk(sym)
        if disk and disk.get("filings"):
            return disk

    stale = load_filings_disk(sym)
    fresh = fetch_sec_filings(sym)
    if fresh.get("filings"):
        save_filings_cache(fresh)
        return fresh
    if stale and stale.get("filings"):
        return stale
    return fresh or {"ticker": sym, "filings": [], "source": "SEC EDGAR"}
