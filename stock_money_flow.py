"""
个股资金流向 — 基于 Yahoo Finance 日 K 的 Chaikin Money Flow Volume（美元）。
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
CACHE_FILE = ROOT / "cache" / "capital_flow_leaders.json"
MF_DIR = ROOT / "cache" / "money_flow"
YAHOO_CHART = "https://query2.finance.yahoo.com/v8/finance/chart"

TTL = int(os.environ.get("CAPITAL_FLOW_TTL", str(45 * 60)))
POOL = int(os.environ.get("CAPITAL_FLOW_POOL", "28"))
EACH_SIDE = int(os.environ.get("CAPITAL_FLOW_TOP", "3"))
WORKERS = int(os.environ.get("CAPITAL_FLOW_WORKERS", "10"))
SOURCE_LABEL = "Yahoo Finance · Chaikin 资金流向"

_rebuild_lock = threading.Lock()
_rebuilding = False


def yahoo_symbol(ticker: str) -> str:
    return ticker.upper().strip().replace(".", "-")


def _mf_path(ticker: str) -> Path:
    safe = re.sub(r"[^\w.-]", "_", ticker.upper().strip())
    return MF_DIR / f"{safe}.json"


def chaikin_mfv_usd(high: float, low: float, close: float, volume: float) -> float:
    if volume <= 0 or close <= 0:
        return 0.0
    if high <= low:
        return 0.0
    mfm = ((close - low) - (high - close)) / (high - low)
    return mfm * volume * close


def _parse_yahoo_daily_bars(payload: dict[str, Any]) -> list[dict[str, Any]]:
    result_list = (payload.get("chart") or {}).get("result") or []
    if not result_list:
        return []
    block = result_list[0]
    quote = (block.get("indicators") or {}).get("quote", [{}])[0]
    ts = block.get("timestamp") or []
    bars: list[dict[str, Any]] = []
    for i, t in enumerate(ts):
        c = (quote.get("close") or [None])[i]
        if c is None:
            continue
        h = (quote.get("high") or [None])[i]
        l = (quote.get("low") or [None])[i]
        v = (quote.get("volume") or [None])[i]
        bars.append({
            "t": int(t),
            "h": float(h if h is not None else c),
            "l": float(l if l is not None else c),
            "c": float(c),
            "v": float(v or 0),
        })
    return bars


def fetch_yahoo_last_session_bar(ticker: str) -> dict[str, Any] | None:
    sym = yahoo_symbol(ticker)
    url = f"{YAHOO_CHART}/{sym}"
    params = {"range": "10d", "interval": "1d"}
    payload: dict[str, Any] | None = None
    try:
        from curl_cffi import requests as cr

        r = cr.get(
            url,
            params=params,
            impersonate="chrome120",
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.status_code == 200:
            payload = r.json()
    except Exception:
        payload = None
    if payload is None:
        try:
            with httpx.Client() as client:
                r = client.get(
                    url,
                    params=params,
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=10.0,
                )
                if r.status_code == 200:
                    payload = r.json()
        except Exception:
            return None
    if not payload:
        return None
    bars = _parse_yahoo_daily_bars(payload)
    if not bars:
        return None
    last = bars[-1]
    if last["v"] <= 0:
        for b in reversed(bars):
            if b["v"] > 0:
                last = b
                break
    flow = chaikin_mfv_usd(last["h"], last["l"], last["c"], last["v"])
    session = datetime.fromtimestamp(last["t"], tz=timezone.utc).strftime("%Y-%m-%d")
    return {
        "ticker": ticker.upper().strip(),
        "flowUsd": round(flow, 2),
        "sessionDate": session,
        "close": last["c"],
        "volume": last["v"],
        "source": SOURCE_LABEL,
        "method": "chaikin_mfv",
        "updated": datetime.now(timezone.utc).isoformat(),
    }


def load_ticker_flow_disk(ticker: str) -> dict[str, Any] | None:
    path = _mf_path(ticker)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data if data.get("flowUsd") is not None else None


def load_ticker_flow_cache(ticker: str) -> dict[str, Any] | None:
    data = load_ticker_flow_disk(ticker)
    if not data:
        return None
    path = _mf_path(ticker)
    if time.time() - path.stat().st_mtime > TTL:
        return None
    return data


def save_ticker_flow_cache(data: dict[str, Any]) -> None:
    MF_DIR.mkdir(parents=True, exist_ok=True)
    tk = str(data.get("ticker") or "").upper().strip()
    if not tk:
        return
    _mf_path(tk).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def get_ticker_money_flow(ticker: str, *, refresh: bool = False) -> dict[str, Any] | None:
    tk = ticker.upper().strip()
    if not refresh:
        cached = load_ticker_flow_cache(tk)
        if cached:
            return cached
    row = fetch_yahoo_last_session_bar(tk)
    if row:
        save_ticker_flow_cache(row)
    return row


def _rank_candidates(stocks: list[dict[str, Any]], limit: int) -> list[str]:
    def score(s: dict[str, Any]) -> float:
        turnover = float(s.get("turnover") or 0)
        if turnover <= 0:
            p = float(s.get("price") or 0)
            v = float(s.get("volume") or 0)
            turnover = p * v
        mcap = float(s.get("marketCap") or 0)
        return max(turnover, mcap * 0.001)

    ranked = sorted(stocks, key=score, reverse=True)
    out: list[str] = []
    for s in ranked[:limit]:
        tk = str(s.get("ticker") or "").upper().strip()
        if tk:
            out.append(tk)
    return out


def _pick_leaders(rows: list[dict[str, Any]], each_side: int = EACH_SIDE) -> list[dict[str, Any]]:
    inflows = sorted(
        [r for r in rows if r["flowUsd"] > 0],
        key=lambda x: -x["flowUsd"],
    )[:each_side]
    outflows = sorted(
        [r for r in rows if r["flowUsd"] < 0],
        key=lambda x: x["flowUsd"],
    )[:each_side]
    return inflows + outflows


def _wrap_payload(
    leaders: list[dict[str, Any]],
    *,
    pool: int,
    sampled: int,
) -> dict[str, Any]:
    return {
        "leaders": leaders,
        "asOf": datetime.now(timezone.utc).isoformat(),
        "updated": datetime.now(timezone.utc).isoformat(),
        "source": SOURCE_LABEL,
        "method": "chaikin_mfv",
        "pool": pool,
        "sampled": sampled,
        "note": "最近交易日 OHLCV 计算的 Chaikin 资金流量（美元），正值为净流入压力，负值为净流出压力。",
    }


def build_capital_flow_leaders_fast(
    stocks: list[dict[str, Any]],
    *,
    pool: int = POOL,
    each_side: int = EACH_SIDE,
) -> dict[str, Any] | None:
    """仅从磁盘缓存聚合，毫秒级，供 API 立即返回。"""
    tickers = _rank_candidates(stocks, pool)
    rows: list[dict[str, Any]] = []
    for tk in tickers:
        mf = load_ticker_flow_disk(tk)
        if not mf or mf.get("flowUsd") == 0:
            continue
        rows.append({
            "ticker": tk,
            "flowUsd": float(mf["flowUsd"]),
            "sessionDate": mf.get("sessionDate"),
        })
    leaders = _pick_leaders(rows, each_side)
    if not leaders:
        return None
    payload = _wrap_payload(leaders, pool=len(tickers), sampled=len(rows))
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def build_capital_flow_leaders(
    stocks: list[dict[str, Any]],
    *,
    refresh: bool = False,
    pool: int = POOL,
    each_side: int = EACH_SIDE,
) -> dict[str, Any]:
    tickers = _rank_candidates(stocks, pool)
    rows: list[dict[str, Any]] = []

    def _one(tk: str) -> dict[str, Any] | None:
        return get_ticker_money_flow(tk, refresh=refresh)

    with ThreadPoolExecutor(max_workers=max(1, WORKERS)) as pool_ex:
        futures = {pool_ex.submit(_one, tk): tk for tk in tickers}
        for fut in as_completed(futures):
            tk = futures[fut]
            try:
                mf = fut.result()
            except Exception:
                mf = None
            if not mf or mf.get("flowUsd") == 0:
                continue
            rows.append({
                "ticker": tk,
                "flowUsd": float(mf["flowUsd"]),
                "sessionDate": mf.get("sessionDate"),
            })

    leaders = _pick_leaders(rows, each_side)
    payload = _wrap_payload(leaders, pool=len(tickers), sampled=len(rows))
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def load_capital_flow_cached() -> dict[str, Any] | None:
    if not CACHE_FILE.exists():
        return None
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not data.get("leaders"):
        return None
    return data


def capital_flow_cache_stale() -> bool:
    if not CACHE_FILE.exists():
        return True
    return time.time() - CACHE_FILE.stat().st_mtime > TTL


def is_capital_flow_rebuilding() -> bool:
    return _rebuilding


def schedule_capital_flow_rebuild(
    stocks: list[dict[str, Any]],
    *,
    refresh: bool = False,
    on_done: Any = None,
) -> bool:
    """后台并行拉取 Yahoo；若已在构建则跳过。"""
    global _rebuilding
    if not stocks:
        return False
    if not _rebuild_lock.acquire(blocking=False):
        return False

    def _run() -> None:
        global _rebuilding
        _rebuilding = True
        try:
            build_capital_flow_leaders(stocks, refresh=refresh)
            if on_done:
                on_done()
        except Exception as e:
            print(f"资金流向后台构建失败: {e}", flush=True)
        finally:
            _rebuilding = False
            _rebuild_lock.release()

    threading.Thread(target=_run, daemon=True, name="capital-flow-rebuild").start()
    return True
