"""
机构持股（前十大）— 数据来源 Nasdaq Institutional Holdings API（13F 披露机构）。
持股比例 = 持股数 / 流通股本（本地市值÷现价，或 yfinance sharesOutstanding）。
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from holder_names_zh import localize_shareholders_data, translate_holder_name
from ticker_static_files import ticker_json_basename

ROOT = Path(__file__).resolve().parent
SHAREHOLDERS_DIR = ROOT / "cache" / "shareholders"
PUBLIC_SHAREHOLDERS_DIR = ROOT / "us-narrative-market" / "public" / "shareholders"
CACHE_TTL = int(__import__("os").environ.get("SHAREHOLDERS_CACHE_TTL", str(7 * 24 * 3600)))
NASDAQ_HOLDINGS_URL = "https://api.nasdaq.com/api/company/{symbol}/institutional-holdings"
FMP_CACHE = ROOT / "cache" / "fmp_profiles.json"
NASDAQ_REF_CACHE = ROOT / "cache" / "nasdaq_reference.json"
MCAP_SUPPLEMENT = ROOT / "cache" / "mcap_supplement.json"
LIVE_MARKET_CACHE = ROOT / "cache" / "live_market.json"

_yf_outstanding: dict[str, float] = {}
SHAREHOLDERS_INDEX = PUBLIC_SHAREHOLDERS_DIR / "index.json"


def _symbol_variants(ticker: str) -> list[str]:
    """Nasdaq 查询用代码变体（含 A/B 类股回退母公司）。"""
    t = ticker.upper().strip()
    out: list[str] = []

    def add(x: str) -> None:
        x = (x or "").upper().strip()
        if x and x not in out:
            out.append(x)

    add(t)
    if "." in t:
        add(t.replace(".", "-"))
        add(t.split(".", 1)[0])
    if "-" in t:
        add(t.replace("-", "."))
        add(t.split("-", 1)[0])
    return out


def has_shareholder_data(ticker: str) -> bool:
    row = load_shareholders_disk(ticker)
    return bool(row and row.get("holders"))


def _parse_shares(raw: str) -> int:
    if not raw:
        return 0
    cleaned = re.sub(r"[^\d]", "", str(raw))
    try:
        return int(cleaned)
    except ValueError:
        return 0


def _parse_millions(raw: str) -> float:
    if not raw:
        return 0.0
    s = str(raw).strip().replace(",", "")
    s = re.sub(r"[^\d.]", "", s)
    try:
        return float(s)
    except ValueError:
        return 0.0


def classify_holder_type(name: str) -> str:
    """13F 机构持股接口：披露方均为机构。"""
    _ = name
    return "机构"


def _mcap_over_price(mcap: float, price: float) -> float:
    if mcap > 0 and price > 0:
        return mcap / price
    return 0.0


@lru_cache(maxsize=1)
def _load_json_file(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _shares_from_yfinance(ticker: str) -> float:
    sym = ticker.upper()
    if sym in _yf_outstanding:
        return _yf_outstanding[sym]
    try:
        import yfinance as yf

        info = yf.Ticker(sym).info or {}
        sh = float(info.get("sharesOutstanding") or info.get("impliedSharesOutstanding") or 0)
        if sh > 0:
            _yf_outstanding[sym] = sh
            return sh
    except Exception:
        pass
    _yf_outstanding[sym] = 0.0
    return 0.0


def get_shares_outstanding(ticker: str) -> float:
    """推算流通/在外股本，用于持股比例。"""
    sym = ticker.upper().strip()
    if not sym:
        return 0.0

    sup = _load_json_file(MCAP_SUPPLEMENT)
    if isinstance(sup, dict):
        row = sup.get(sym)
        if isinstance(row, dict):
            sh = float(row.get("sharesOutstanding") or 0)
            if sh > 0:
                return sh

    fmp = _load_json_file(FMP_CACHE)
    if isinstance(fmp, dict):
        row = fmp.get(sym)
        if isinstance(row, dict):
            sh = _mcap_over_price(float(row.get("marketCap") or 0), float(row.get("price") or 0))
            if sh > 0:
                return sh

    nd = _load_json_file(NASDAQ_REF_CACHE)
    if isinstance(nd, dict):
        row = nd.get(sym)
        if isinstance(row, dict):
            sh = _mcap_over_price(float(row.get("marketCap") or 0), float(row.get("price") or 0))
            if sh > 0:
                return sh

    if LIVE_MARKET_CACHE.exists():
        try:
            raw = LIVE_MARKET_CACHE.read_text(encoding="utf-8")
            needle = f'"ticker": "{sym}"'
            idx = raw.find(needle)
            if idx < 0:
                needle = f'"ticker":"{sym}"'
                idx = raw.find(needle)
            if idx >= 0:
                chunk = raw[max(0, idx - 80) : idx + 1200]
                m_m = re.search(r'"marketCap"\s*:\s*([\d.]+)', chunk)
                m_p = re.search(r'"price"\s*:\s*([\d.]+)', chunk)
                if m_m and m_p:
                    sh = _mcap_over_price(float(m_m.group(1)), float(m_p.group(1)))
                    if sh > 0:
                        return sh
        except Exception:
            pass

    return _shares_from_yfinance(sym)


def _format_stake_pct(shares: int, total: float) -> str:
    if total > 0 and shares > 0:
        return f"{shares / total * 100:.2f}%"
    return "—"


def apply_stake_percentages(data: dict[str, Any]) -> dict[str, Any]:
    """按在外股本重算持股比例（修复 Nasdaq 不再返回 ownershipSummary）。"""
    localize_shareholders_data(data)
    sym = str(data.get("ticker") or "").upper()
    total = get_shares_outstanding(sym)
    holders = data.get("holders") or []
    if not holders:
        return data
    for h in holders:
        shares = int(h.get("shares") or 0)
        h["stakePct"] = _format_stake_pct(shares, total)
        h["holderType"] = classify_holder_type(str(h.get("name") or ""))
    if total > 0:
        data["sharesOutstanding"] = int(total)
    if not data.get("institutionalOwnershipPct"):
        try:
            import yfinance as yf

            info = yf.Ticker(sym).info or {}
            pct = info.get("heldPercentInstitutions")
            if pct is not None and float(pct) > 0:
                data["institutionalOwnershipPct"] = f"{float(pct) * 100:.2f}%"
        except Exception:
            pass
    return data


def fetch_nasdaq_institutional_holders(
    ticker: str,
    *,
    limit: int = 10,
) -> dict[str, Any] | None:
    """拉取前 N 大机构股东（Nasdaq / 13F）。"""
    sym = ticker.upper().strip()
    if not sym:
        return None

    try:
        from curl_cffi import requests as cr

        url = NASDAQ_HOLDINGS_URL.format(symbol=sym)
        r = cr.get(
            url,
            params={"limit": limit, "offset": 0},
            impersonate="chrome120",
            timeout=30,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json",
            },
        )
        if r.status_code != 200:
            return None
        payload = r.json()
    except Exception:
        return None

    data = (payload or {}).get("data") or {}
    table = ((data.get("holdingsTransactions") or {}).get("table") or {})
    rows = table.get("rows") or []
    if not rows:
        return None

    summary = data.get("ownershipSummary") or {}
    out_m = summary.get("ShareoutstandingTotal") or {}
    total_shares = _parse_millions(out_m.get("value", "")) * 1_000_000
    if total_shares <= 0:
        total_shares = get_shares_outstanding(sym)

    holders: list[dict[str, Any]] = []
    for i, row in enumerate(rows[:limit], 1):
        name = str(row.get("ownerName") or "").strip()
        if not name:
            continue
        shares = _parse_shares(row.get("sharesHeld", ""))
        holders.append(
            {
                "rank": i,
                "name": translate_holder_name(name),
                "nameEn": name,
                "holderType": classify_holder_type(name),
                "stakePct": _format_stake_pct(shares, total_shares),
                "shares": shares,
                "asOf": str(row.get("date") or "").strip(),
                "marketValue": str(row.get("marketValue") or "").strip(),
            }
        )

    if not holders:
        return None

    inst_pct = (summary.get("SharesOutstandingPCT") or {}).get("value", "")
    payload = {
        "ticker": sym,
        "source": "Nasdaq Institutional Holdings (13F)",
        "asOf": holders[0].get("asOf") or "",
        "institutionalOwnershipPct": inst_pct,
        "holders": holders,
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
    }
    if total_shares > 0:
        payload["sharesOutstanding"] = int(total_shares)
    return apply_stake_percentages(payload)


def fetch_institutional_holders(ticker: str, *, limit: int = 10) -> dict[str, Any] | None:
    """拉取机构持股；尝试多种代码格式（含 A/B 类股用母公司）。"""
    sym = ticker.upper().strip()
    if not sym:
        return None
    for variant in _symbol_variants(sym):
        row = fetch_nasdaq_institutional_holders(variant, limit=limit)
        if not row or not row.get("holders"):
            continue
        row["ticker"] = sym
        if variant != sym:
            row["source"] = f"Nasdaq Institutional Holdings (13F, via {variant})"
        total = get_shares_outstanding(sym)
        if total > 0:
            for h in row["holders"]:
                sh = int(h.get("shares") or 0)
                h["stakePct"] = _format_stake_pct(sh, total)
            row["sharesOutstanding"] = int(total)
        return apply_stake_percentages(row)
    return None


def _cache_path(ticker: str) -> Path:
    return SHAREHOLDERS_DIR / ticker_json_basename(ticker)


def load_shareholders_disk(ticker: str) -> dict[str, Any] | None:
    """读取磁盘缓存（忽略 TTL），供 API / 静态同步使用。"""
    path = _cache_path(ticker)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_shareholders_cached(ticker: str) -> dict[str, Any] | None:
    path = _cache_path(ticker)
    if not path.exists():
        return None
    if time.time() - path.stat().st_mtime > CACHE_TTL:
        return None
    return load_shareholders_disk(ticker)


def publish_shareholders_public(data: dict[str, Any]) -> None:
    """同步到前端 public，Vite 可直接 /shareholders/TICKER.json 读取。"""
    tk = str(data.get("ticker") or "").upper()
    holders = data.get("holders") or []
    if not tk or not holders:
        return
    PUBLIC_SHAREHOLDERS_DIR.mkdir(parents=True, exist_ok=True)
    out = PUBLIC_SHAREHOLDERS_DIR / ticker_json_basename(tk)
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def sync_all_shareholders_to_public() -> int:
    n = 0
    if not SHAREHOLDERS_DIR.exists():
        write_shareholders_index()
        return 0
    for path in SHAREHOLDERS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("holders"):
            publish_shareholders_public(data)
            n += 1
    write_shareholders_index()
    return n


def write_shareholders_index() -> None:
    tickers: list[str] = []
    if SHAREHOLDERS_DIR.exists():
        for path in sorted(SHAREHOLDERS_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("holders"):
                tickers.append(str(data.get("ticker") or path.stem).upper())
    PUBLIC_SHAREHOLDERS_DIR.mkdir(parents=True, exist_ok=True)
    SHAREHOLDERS_INDEX.write_text(
        json.dumps(
            {
                "tickers": tickers,
                "count": len(tickers),
                "updated": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def save_shareholders_cache(data: dict[str, Any]) -> None:
    SHAREHOLDERS_DIR.mkdir(parents=True, exist_ok=True)
    tk = str(data.get("ticker") or "").upper()
    if not tk:
        return
    localize_shareholders_data(data)
    _cache_path(tk).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    publish_shareholders_public(data)


def get_shareholders(ticker: str, *, refresh: bool = False) -> dict[str, Any]:
    """返回股权结构；优先缓存，否则拉 Nasdaq。"""
    sym = ticker.upper().strip()
    if not refresh:
        disk = load_shareholders_disk(sym)
        if disk and disk.get("holders"):
            if any(h.get("stakePct") == "—" for h in disk["holders"]):
                disk = apply_stake_percentages(disk)
                save_shareholders_cache(disk)
            return disk
        cached = load_shareholders_cached(sym)
        if cached and cached.get("holders"):
            return cached

    stale = load_shareholders_disk(sym)

    fresh = fetch_institutional_holders(sym)
    if fresh:
        save_shareholders_cache(fresh)
        return fresh
    if stale and stale.get("holders"):
        return apply_stake_percentages(stale)
    return stale or {"ticker": sym, "holders": [], "source": "", "asOf": ""}


def enrich_shareholders_batch(
    tickers: list[str],
    *,
    limit: int = 25,
    delay: float = 0.45,
    workers: int = 1,
    on_progress: Any = None,
) -> int:
    """批量补全缺失缓存；返回成功数。"""
    pending: list[str] = []
    for t in tickers:
        tk = (t or "").upper().strip()
        if not tk or has_shareholder_data(tk):
            continue
        pending.append(tk)
    if limit > 0:
        pending = pending[:limit]
    if not pending:
        return 0

    def _one(tk: str) -> bool:
        row = fetch_institutional_holders(tk)
        if delay > 0:
            time.sleep(delay)
        if row:
            save_shareholders_cache(row)
            return True
        return False

    if workers <= 1:
        ok = 0
        for i, tk in enumerate(pending, 1):
            if _one(tk):
                ok += 1
            if on_progress and i % 50 == 0:
                on_progress(i, len(pending), ok)
        return ok

    from concurrent.futures import ThreadPoolExecutor, as_completed
    import threading

    ok = 0
    lock = threading.Lock()
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_one, tk) for tk in pending]
        for fut in as_completed(futs):
            done += 1
            try:
                if fut.result():
                    with lock:
                        ok += 1
            except Exception:
                pass
            if on_progress and done % 50 == 0:
                with lock:
                    cur = ok
                on_progress(done, len(pending), cur)
    return ok
