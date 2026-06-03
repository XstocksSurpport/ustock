#!/usr/bin/env python3
"""
实时美股行情 API — 数据来自 Yahoo Finance（spark）与可选 FMP/Finnhub。

启动:
  python live_market_server.py

环境变量（可选，用于市值 / 行业）:
  FMP_API_KEY   — https://financialmodelingprep.com
  FINNHUB_API_KEY — https://finnhub.io
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
TICKERS_FILE = ROOT / "bh_us_stocks_tickers.txt"
FULL_TICKERS_FILE = ROOT / "us_full_tickers.txt"
NAMES_FILE = ROOT / "bh_us_stocks.json"
CACHE_FILE = ROOT / "cache" / "live_market.json"
PUBLIC_SNAPSHOT = ROOT / "us-narrative-market" / "public" / "stocks.json"
FMP_CACHE_FILE = ROOT / "cache" / "fmp_profiles.json"
SA_CACHE_FILE = ROOT / "cache" / "stockanalysis_enrich.json"
MCAP_SUPPLEMENT_FILE = ROOT / "cache" / "mcap_supplement.json"
HISTORY_FILE = ROOT / "cache" / "market_history.json"
ZH_NAMES_FILE = ROOT / "cache" / "stock_names_zh.json"
STOCK_QUOTES_FILE = ROOT / "cache" / "stock_quotes.json"
STOCK_WEBSITES_FILE = ROOT / "cache" / "stock_websites.json"

YAHOO_SPARK = "https://query2.finance.yahoo.com/v8/finance/spark"
YAHOO_CHART = "https://query2.finance.yahoo.com/v8/finance/chart"
YAHOO_NEWS = "https://feeds.finance.yahoo.com/rss/2.0/headline"
TV_SCANNER = "https://scanner.tradingview.com/america/scan"
FMP_PROFILE = "https://financialmodelingprep.com/stable/profile"
NASDAQ_CSV_URL = (
    "https://raw.githubusercontent.com/Ate329/top-us-stock-tickers/main/tickers/all.csv"
)
NASDAQ_SCREENER = "https://api.nasdaq.com/api/screener/stocks"
NASDAQ_CACHE = ROOT / "cache" / "nasdaq_reference.json"
NASDAQ_CACHE_TTL = int(os.environ.get("NASDAQ_CACHE_TTL", str(24 * 3600)))
NASDAQ_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
EXCHANGE_DIR_CACHE = ROOT / "cache" / "exchange_directory.json"
EXCHANGE_DIR_TTL = int(os.environ.get("EXCHANGE_DIR_TTL", str(7 * 24 * 3600)))
# NASDAQ Trader otherlisted Exchange 列 → TradingView
TV_EXCHANGE_BY_LISTING_CODE: dict[str, str] = {
    "N": "NYSE",
    "A": "AMEX",
    "P": "AMEX",
    "Z": "BATS",
    "V": "OTC",
    "Q": "NASDAQ",
}
NASDAQ_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/market-activity/stocks/screener",
}


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"'))


load_dotenv()

from google_auth import setup_google_auth  # noqa: E402
from market_fusion import (  # noqa: E402
    FusionContext,
    apply_wilshire_total_mcap,
    compute_market_totals,
    ensure_wilshire_in_payload,
    fuse_stock_quote,
)
from stock_fundamentals import (  # noqa: E402
    apply_quotes_to_stock,
    apply_quotes_to_stocks,
    enrich_quotes_batch,
    load_stock_quotes as load_fundamentals_quotes,
    save_stock_quotes,
)

REFRESH_SEC = int(os.environ.get("REFRESH_SEC", "20"))
FAST_REFRESH_SEC = int(os.environ.get("FAST_REFRESH_SEC", str(REFRESH_SEC)))
FULL_REFRESH_SEC = int(os.environ.get("FULL_REFRESH_SEC", str(3600)))
MARKET_STALE_SEC = int(os.environ.get("MARKET_STALE_SEC", str(max(15, FAST_REFRESH_SEC - 2))))
TV_FUSION_TOP = int(os.environ.get("TV_FUSION_TOP", "80"))
TV_SCREENER_PAGE = int(os.environ.get("TV_SCREENER_PAGE", "12000"))
TV_SCREENER_CACHE_SEC = int(os.environ.get("TV_SCREENER_CACHE_SEC", str(max(12, FAST_REFRESH_SEC))))
_tv_screener_cache: tuple[float, dict[str, dict[str, Any]]] | None = None
TV_SCAN_COLUMNS = [
    "name",
    "close",
    "change",
    "market_cap_basic",
    "price_earnings_ttm",
    "volume",
    "Value.Traded",
    "earnings_per_share_basic_ttm",
    "beta_1_year",
]
TV_SCAN_FILTER = [
    {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX", "BATS", "OTC"]},
]
EPS_ENRICH_BATCH = int(os.environ.get("EPS_ENRICH_BATCH", "35"))
HOLDERS_ENRICH_BATCH = int(os.environ.get("HOLDERS_ENRICH_BATCH", "60"))
HOLDERS_ENRICH_WORKERS = int(os.environ.get("HOLDERS_ENRICH_WORKERS", "6"))
STARTUP_DELAY_SEC = int(os.environ.get("STARTUP_DELAY_SEC", "2"))
SPARK_BATCH = 20
SPARK_DELAY = 0.55
VOLUME_CHART_DELAY = 0.12

# 主题映射：GICS sector 默认 + industry 细化（去重，避免双 AI）
SECTOR_TO_THEME: dict[str, str] = {
    "Technology": "enterprise",
    "Communication Services": "enterprise",
    "Utilities": "power",
    "Energy": "power",
    "Industrials": "robotics",
    "Financial Services": "enterprise",
    "Healthcare": "enterprise",
    "Consumer Cyclical": "enterprise",
    "Consumer Defensive": "enterprise",
    "Real Estate": "rwa",
    "Basic Materials": "power",
}

# NASDAQ Stock Screener 行业（每日更新 CSV，真实市值）
NASDAQ_INDUSTRY_TO_THEME: dict[str, list[str]] = {
    "Technology": ["enterprise"],
    "Finance": ["enterprise"],
    "Health Care": ["enterprise"],
    "Consumer Discretionary": ["enterprise"],
    "Consumer Staples": ["enterprise"],
    "Industrials": ["robotics"],
    "Real Estate": ["rwa"],
    "Utilities": ["power"],
    "Energy": ["power"],
    "Telecommunications": ["enterprise"],
    "Basic Materials": ["power"],
    "Materials": ["power"],
    "Miscellaneous": ["enterprise"],
}

THEME_META: dict[str, dict[str, str]] = {
    "ai": {"label": "AI", "color": "#3861fb"},
    "optical": {"label": "光通信", "color": "#16c784"},
    "power": {"label": "电力", "color": "#f59e0b"},
    "nuclear": {"label": "核电", "color": "#8b5cf6"},
    "rwa": {"label": "RWA", "color": "#ec4899"},
    "robotics": {"label": "机器人", "color": "#06b6d4"},
    "datacenter": {"label": "数据中心", "color": "#64748b"},
    "enterprise": {"label": "企业软件", "color": "#0ea5e9"},
}

NARRATIVES: list[dict[str, Any]] = [
    {"id": "ai-agent", "label": "AI 智能体", "tickers": ["NOW", "PATH", "CRM", "MSFT", "PLTR", "AI", "UPST"]},
    {"id": "ai-infra", "label": "AI 基础设施", "tickers": ["NVDA", "AMD", "AVGO", "ANET", "SMCI", "DELL"]},
    {"id": "optical-net", "label": "光通信", "tickers": ["AAOI", "LITE", "COHR", "NOK", "CIEN"]},
    {
        "id": "nuclear-theme",
        "label": "核电",
        "tickers": [
            "CCJ", "CEG", "VST", "OKLO", "UEC", "LEU", "SMR", "NNE", "NUCL",
            "DNN", "UUUU", "URG", "LTBR", "BWXT", "FNUC", "GEV", "ETR",
        ],
    },
    {"id": "power-grid", "label": "电力电网", "tickers": ["NEE", "VST", "CEG", "DUK", "SO"]},
]

_lock = threading.Lock()
_refresh_lock = threading.Lock()
_state: dict[str, Any] = {
    "loading": False,
    "rebuilding": False,
    "error": None,
    "payload": None,
}


def save_cache(payload: dict[str, Any]) -> None:
    ensure_wilshire_in_payload(payload)
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False)
    CACHE_FILE.write_text(raw, encoding="utf-8")
    PUBLIC_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_SNAPSHOT.write_text(raw, encoding="utf-8")
    rebuild_stock_index(payload)


def yahoo_symbol(ticker: str) -> str:
    return ticker.upper().strip().replace(".", "-")


def parse_nasdaq_num(raw: Any) -> float:
    if raw is None:
        return 0.0
    s = str(raw).strip()
    if not s:
        return 0.0
    cleaned = re.sub(r"[^\d.\-]", "", s.replace(",", ""))
    if not cleaned or cleaned in (".", "-", "-."):
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def nasdaq_row_entry(
    sym: str,
    *,
    mcap: float = 0.0,
    volume: float = 0.0,
    price: float = 0.0,
    change24h: float | None = None,
    name: str = "",
    industry: str = "",
) -> dict[str, Any]:
    theme_key = (industry or "").strip()
    turnover = price * volume if price > 0 and volume > 0 else 0.0
    entry: dict[str, Any] = {
        "marketCap": mcap,
        "volume": volume,
        "price": price,
        "turnover": turnover,
        "sectors": themes_from_nasdaq_industry(theme_key),
        "name": (name or sym).strip(),
        "industry": theme_key,
    }
    if change24h is not None:
        entry["change24h"] = change24h
    return entry


def load_universe() -> tuple[list[str], dict[str, str]]:
    """NASDAQ 全市场 + Binance TradFi 并集（覆盖 AAPL/NVDA/MSFT 等全部美股）。"""
    tickers_set: set[str] = set()
    names: dict[str, str] = {}

    try:
        nasdaq = load_nasdaq_reference()
        for sym, row in nasdaq.items():
            tickers_set.add(sym)
            if row.get("name"):
                names[sym] = row["name"]
    except Exception as e:
        print(f"NASDAQ 股票池加载失败: {e}", flush=True)

    if TICKERS_FILE.exists():
        for line in TICKERS_FILE.read_text(encoding="utf-8").splitlines():
            t = line.strip().upper()
            if t:
                tickers_set.add(t)

    if NAMES_FILE.exists():
        for row in json.loads(NAMES_FILE.read_text(encoding="utf-8")):
            tk = (row.get("ticker") or "").upper()
            if tk:
                names.setdefault(tk, (row.get("name") or tk).strip())

    tickers = sorted(tickers_set)
    limit = int(os.environ.get("TEST_LIMIT", "0"))
    if limit > 0:
        tickers = tickers[:limit]

    if not int(os.environ.get("TEST_LIMIT", "0")):
        FULL_TICKERS_FILE.write_text("\n".join(tickers) + "\n", encoding="utf-8")

    return tickers, names


def fetch_yahoo_spark(client: httpx.Client, batch: list[str]) -> dict[str, dict[str, float]]:
    symbols = ",".join(yahoo_symbol(t) for t in batch)
    r = client.get(
        YAHOO_SPARK,
        params={"symbols": symbols, "range": "5d", "interval": "1d"},
        timeout=30.0,
    )
    r.raise_for_status()
    data = r.json()
    out: dict[str, dict[str, float]] = {}
    if "spark" in data and data["spark"].get("error"):
        return out
    for ysym, block in data.items():
        if ysym == "spark" or not isinstance(block, dict):
            continue
        closes = [c for c in (block.get("close") or []) if c is not None]
        timestamps = block.get("timestamp") or []
        spark_pts: list[dict[str, float]] = []
        for i, c in enumerate(block.get("close") or []):
            if c is None:
                continue
            ts = int(timestamps[i]) if i < len(timestamps) else 0
            cf = float(c)
            spark_pts.append({"t": ts, "c": cf, "o": cf, "h": cf, "l": cf, "v": 0.0})
        if len(closes) < 2:
            if len(closes) == 1:
                price = float(closes[0])
                prev = float(block.get("chartPreviousClose") or price)
                chg = ((price - prev) / prev * 100) if prev else 0.0
            else:
                continue
        else:
            price = float(closes[-1])
            prev = float(closes[-2])
            chg = ((price - prev) / prev * 100) if prev else 0.0
        # map back to original ticker from batch
        for t in batch:
            if yahoo_symbol(t) == ysym:
                out[t] = {
                    "price": price,
                    "change24h": round(chg, 2),
                    "spark": spark_pts,
                }
                break
    return out


def fetch_yahoo_volume(client: httpx.Client, ticker: str) -> tuple[float, float]:
    """Yahoo chart 最近交易日成交量与成交额（美元）。"""
    sym = yahoo_symbol(ticker)
    try:
        r = client.get(
            f"{YAHOO_CHART}/{sym}",
            params={"range": "5d", "interval": "1d"},
            timeout=18.0,
        )
        if r.status_code != 200:
            return 0.0, 0.0
        result = (r.json().get("chart") or {}).get("result")
        if not result:
            return 0.0, 0.0
        block = result[0]
        meta = block.get("meta") or {}
        q = (block.get("indicators") or {}).get("quote", [{}])[0]
        vols = [float(v) for v in (q.get("volume") or []) if v is not None]
        if not vols:
            return 0.0, 0.0
        vol = vols[-1]
        price = float(meta.get("regularMarketPrice") or 0)
        if not price:
            closes = [float(c) for c in (q.get("close") or []) if c is not None]
            price = closes[-1] if closes else 0.0
        turnover = vol * price if price and vol else 0.0
        return vol, turnover
    except Exception:
        return 0.0, 0.0


def enrich_spark_batch_volume(
    client: httpx.Client, batch: list[str], quotes: dict[str, dict[str, Any]]
) -> None:
    for t in batch:
        q = quotes.get(t)
        if not q or not q.get("price"):
            continue
        if float(q.get("volume") or 0) > 0:
            continue
        vol, turnover = fetch_yahoo_volume(client, t)
        if vol > 0:
            q["volume"] = vol
            q["turnover"] = turnover or vol * float(q["price"])
        time.sleep(VOLUME_CHART_DELAY)


def dedupe_themes(themes: list[str], limit: int = 3) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for t in themes:
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t)
        if len(out) >= limit:
            break
    return out


def themes_from_nasdaq_industry(industry: str) -> list[str]:
    return dedupe_themes(list(NASDAQ_INDUSTRY_TO_THEME.get((industry or "").strip(), [])))


def normalize_tv_exchange(raw: str) -> str:
    """Yahoo / 文本交易所名 → TradingView 前缀。"""
    u = (raw or "").upper().strip()
    if not u:
        return ""
    if "NYSE" in u or u in ("NYQ", "NY", "N"):
        return "NYSE"
    if "NASDAQ" in u or u in ("NMS", "NGM", "NCM", "NAS", "Q", "G", "S"):
        return "NASDAQ"
    if "AMEX" in u or "ARCA" in u or u in ("ASE", "PCX", "P", "A"):
        return "AMEX"
    if "BATS" in u or u == "Z":
        return "BATS"
    if "OTC" in u or "PINK" in u or u in ("PNK", "V", "BTS"):
        return "OTC"
    return ""


def load_exchange_directory() -> dict[str, str]:
    """NASDAQ Trader 官方名录：ticker → NYSE/NASDAQ/AMEX/…（周缓存）。"""
    if EXCHANGE_DIR_CACHE.exists():
        age = time.time() - EXCHANGE_DIR_CACHE.stat().st_mtime
        if age < EXCHANGE_DIR_TTL:
            return json.loads(EXCHANGE_DIR_CACHE.read_text(encoding="utf-8"))

    out: dict[str, str] = {}
    headers = {"User-Agent": "Mozilla/5.0"}
    r1 = httpx.get(NASDAQ_LISTED_URL, headers=headers, timeout=60.0)
    r1.raise_for_status()
    for line in r1.text.splitlines():
        if not line or line.startswith("Symbol|") or line.startswith("File"):
            continue
        sym = line.split("|", 1)[0].strip().upper()
        if sym and sym != "Symbol":
            out[sym] = "NASDAQ"

    r2 = httpx.get(OTHER_LISTED_URL, headers=headers, timeout=60.0)
    r2.raise_for_status()
    for line in r2.text.splitlines():
        if not line or line.startswith("ACT Symbol|") or line.startswith("File"):
            continue
        parts = line.split("|")
        if len(parts) < 3:
            continue
        sym = parts[0].strip().upper()
        code = parts[2].strip().upper()
        if sym:
            out[sym] = TV_EXCHANGE_BY_LISTING_CODE.get(code, "NYSE")

    EXCHANGE_DIR_CACHE.parent.mkdir(parents=True, exist_ok=True)
    EXCHANGE_DIR_CACHE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"交易所名录已更新: {len(out)} 只", flush=True)
    return out


def exchange_for_ticker(
    ticker: str, ex_dir: dict[str, str] | None = None, hint: str = ""
) -> str:
    ex_dir = ex_dir if ex_dir is not None else load_exchange_directory()
    t = ticker.upper().strip()
    for key in (t, t.replace(".", "-"), t.replace("-", "."), t.replace("/", ".")):
        if key in ex_dir:
            return ex_dir[key]
    from_hint = normalize_tv_exchange(hint)
    if from_hint:
        return from_hint
    return "NASDAQ"


def tradingview_symbol(ticker: str, exchange_hint: str = "") -> str:
    ex = exchange_for_ticker(ticker, hint=exchange_hint)
    return f"{ex}:{ticker.upper().strip()}"


def themes_from_fmp(sector: str, industry: str) -> list[str]:
    themes: list[str] = []
    if sector in SECTOR_TO_THEME:
        themes.append(SECTOR_TO_THEME[sector])
    ind_l = (industry or "").lower()
    if "nuclear" in ind_l or "uranium" in ind_l:
        themes.append("nuclear")
    if "optical" in ind_l or "fiber" in ind_l or "photonic" in ind_l or "communication equipment" in ind_l:
        themes.append("optical")
    if "software" in ind_l or "saas" in ind_l or "internet content" in ind_l or "search" in ind_l:
        themes.append("enterprise")
    if (
        "semiconductor" in ind_l
        or "chip" in ind_l
        or "gpu" in ind_l
        or "electronic components" in ind_l
    ):
        themes.append("ai")
    if "electric" in ind_l or "utility" in ind_l or "power" in ind_l:
        themes.append("power")
    if "robot" in ind_l or "automation" in ind_l:
        themes.append("robotics")
    if "data center" in ind_l or "cloud" in ind_l:
        themes.append("datacenter")
    # 互联网/平台巨头：AI + 企业软件
    if sector == "Communication Services" and any(
        k in ind_l for k in ("interactive media", "internet", "entertainment")
    ):
        themes.append("ai")
    return dedupe_themes(themes) or (["enterprise"] if sector else [])


def _merge_nasdaq_entry(
    out: dict[str, dict[str, Any]], sym: str, entry: dict[str, Any]
) -> None:
    prev = out.get(sym) or {}
    merged = {**prev, **entry}
    for key in ("marketCap", "volume", "price", "turnover"):
        cur = float(merged.get(key) or 0)
        old = float(prev.get(key) or 0)
        if cur <= 0 and old > 0:
            merged[key] = old
    if prev.get("sectors") and not entry.get("sectors"):
        merged["sectors"] = prev["sectors"]
    if prev.get("name") and (not entry.get("name") or entry.get("name") == sym):
        merged["name"] = prev["name"]
    out[sym] = merged


def _load_nasdaq_github_csv() -> dict[str, dict[str, Any]]:
    import csv
    import io

    r = httpx.get(NASDAQ_CSV_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=120.0)
    r.raise_for_status()
    out: dict[str, dict[str, Any]] = {}
    for row in csv.DictReader(io.StringIO(r.text)):
        sym = (row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        mcap = parse_nasdaq_num(row.get("marketCap"))
        volume = parse_nasdaq_num(row.get("volume"))
        price = parse_nasdaq_num(row.get("price"))
        ind = (row.get("industry") or "").strip()
        _merge_nasdaq_entry(
            out,
            sym,
            nasdaq_row_entry(
                sym,
                mcap=mcap,
                volume=volume,
                price=price,
                name=(row.get("name") or sym).strip(),
                industry=ind,
            ),
        )
    return out


def _parse_tv_scan_item(item: dict[str, Any]) -> dict[str, Any]:
    row = item.get("d") or []
    if len(row) < 2:
        return {}
    sym_full = str(item.get("s") or "")
    ticker = str(row[0] or "").upper().strip()
    if not ticker and ":" in sym_full:
        ticker = sym_full.split(":", 1)[1].upper().strip()
    price = float(row[1] or 0)
    if not ticker or price <= 0:
        return {}
    chg = float(row[2] or 0) if len(row) > 2 and row[2] is not None else 0.0
    entry: dict[str, Any] = {
        "price": price,
        "change24h": round(chg, 2),
        "marketCap": float(row[3] or 0) if len(row) > 3 else 0,
        "pe": float(row[4]) if len(row) > 4 and row[4] else None,
        "volume": float(row[5] or 0) if len(row) > 5 else 0,
        "turnover": float(row[6] or 0) if len(row) > 6 and row[6] else 0,
        "eps": float(row[7]) if len(row) > 7 and row[7] else None,
        "beta": float(row[8]) if len(row) > 8 and row[8] else None,
    }
    if ":" in sym_full:
        entry["exchange"] = sym_full.split(":", 1)[0]
    if not entry.get("turnover") and entry["price"] > 0 and entry["volume"] > 0:
        entry["turnover"] = entry["price"] * entry["volume"]
    return entry


def _fetch_tradingview_scan_page(
    client: httpx.Client,
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    r = client.post(
        TV_SCANNER,
        json={
            "filter": TV_SCAN_FILTER,
            "options": {"lang": "en"},
            "symbols": {"query": {"types": []}, "tickers": []},
            "columns": TV_SCAN_COLUMNS,
            "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
            "range": [offset, offset + limit],
        },
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=90.0,
    )
    if r.status_code != 200:
        return []
    return r.json().get("data") or []


def load_tradingview_screener(*, force: bool = False) -> dict[str, dict[str, Any]]:
    """TradingView America 全市场扫描（与官网图表同源 close）。"""
    global _tv_screener_cache
    now = time.time()
    if (
        not force
        and _tv_screener_cache
        and now - _tv_screener_cache[0] < TV_SCREENER_CACHE_SEC
    ):
        return _tv_screener_cache[1]

    out: dict[str, dict[str, Any]] = {}
    page = max(500, TV_SCREENER_PAGE)
    offset = 0
    total_rows = 0
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
        while offset < 25000:
            rows = _fetch_tradingview_scan_page(client, offset, page)
            if not rows:
                break
            for item in rows:
                entry = _parse_tv_scan_item(item)
                if not entry:
                    continue
                row = item.get("d") or []
                sym = str(row[0] or "").upper().strip()
                if not sym and item.get("s"):
                    sym = str(item["s"]).split(":", 1)[-1].upper().strip()
                if sym:
                    _merge_nasdaq_entry(out, sym, entry)
            total_rows += len(rows)
            if len(rows) < page:
                break
            offset += page

    _tv_screener_cache = (now, out)
    print(f"TradingView 行情扫描: {len(out)} 只（{total_rows} 行）", flush=True)
    return out


def _load_nasdaq_screener_api() -> dict[str, dict[str, Any]]:
    """NASDAQ 官方 Screener：一次 ~7000 只，含 volume（约 2s，无需 API Key）。"""
    r = httpx.get(
        NASDAQ_SCREENER,
        params={"tableonly": "true", "limit": "10000", "offset": "0", "download": "true"},
        headers=NASDAQ_HEADERS,
        timeout=60.0,
    )
    r.raise_for_status()
    rows = (r.json().get("data") or {}).get("rows") or []
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        sym = (row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        sector = (row.get("sector") or "").strip()
        industry = (row.get("industry") or "").strip()
        theme_key = sector or industry.split(":")[0].strip() if industry else ""
        _merge_nasdaq_entry(
            out,
            sym,
            nasdaq_row_entry(
                sym,
                mcap=parse_nasdaq_num(row.get("marketCap")),
                volume=parse_nasdaq_num(row.get("volume")),
                price=parse_nasdaq_num(row.get("lastsale")),
                change24h=parse_nasdaq_num(row.get("pctchange")),
                name=(row.get("name") or sym).strip(),
                industry=theme_key,
            ),
        )
    return out


def load_nasdaq_reference() -> dict[str, dict[str, Any]]:
    """NASDAQ 参考：GitHub CSV + 官方 Screener（市值/成交量/赛道，缓存 24h）。"""
    if NASDAQ_CACHE.exists():
        age = time.time() - NASDAQ_CACHE.stat().st_mtime
        if age < NASDAQ_CACHE_TTL:
            return json.loads(NASDAQ_CACHE.read_text(encoding="utf-8"))

    out: dict[str, dict[str, Any]] = {}
    try:
        out.update(_load_nasdaq_github_csv())
    except Exception as e:
        print(f"NASDAQ GitHub CSV 失败: {e}", flush=True)
    try:
        screener = _load_nasdaq_screener_api()
        for sym, row in screener.items():
            _merge_nasdaq_entry(out, sym, row)
    except Exception as e:
        print(f"NASDAQ Screener API 失败: {e}", flush=True)

    NASDAQ_CACHE.parent.mkdir(parents=True, exist_ok=True)
    NASDAQ_CACHE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def parse_fmp_profile(row: dict[str, Any]) -> dict[str, Any]:
    from theme_tags import refine_stock_themes

    sym = (row.get("symbol") or "").upper()
    sector = row.get("sector") or ""
    industry = row.get("industry") or ""
    return {
        "price": float(row.get("price") or 0),
        "change24h": float(row.get("changePercentage") or 0),
        "marketCap": float(row.get("marketCap") or 0),
        "name": row.get("companyName") or sym,
        "volume": float(row.get("volume") or 0),
        "sectors": refine_stock_themes(
            sym,
            row.get("companyName") or sym,
            themes_from_fmp(sector, industry),
        ),
        "sector": sector,
        "industry": industry,
        "website": (row.get("website") or "").strip() or None,
    }


def load_fmp_cache() -> dict[str, dict[str, Any]]:
    if FMP_CACHE_FILE.exists():
        return json.loads(FMP_CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def load_sa_cache() -> dict[str, dict[str, Any]]:
    if SA_CACHE_FILE.exists():
        return json.loads(SA_CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def load_mcap_supplement() -> dict[str, dict[str, Any]]:
    if MCAP_SUPPLEMENT_FILE.exists():
        return json.loads(MCAP_SUPPLEMENT_FILE.read_text(encoding="utf-8"))
    return {}


def load_zh_names() -> dict[str, str]:
    if ZH_NAMES_FILE.exists():
        return json.loads(ZH_NAMES_FILE.read_text(encoding="utf-8"))
    return {}


def load_stock_quotes() -> dict[str, dict[str, Any]]:
    return load_fundamentals_quotes()


def load_stock_websites() -> dict[str, dict[str, Any]]:
    if STOCK_WEBSITES_FILE.exists():
        return json.loads(STOCK_WEBSITES_FILE.read_text(encoding="utf-8"))
    return {}


def build_fusion_context() -> FusionContext:
    nasdaq_ref: dict[str, dict[str, Any]] = {}
    try:
        nasdaq_ref = load_nasdaq_reference()
    except Exception:
        pass
    return FusionContext(
        nasdaq=nasdaq_ref,
        fmp=load_fmp_cache(),
        sa=load_sa_cache(),
        supplement=load_mcap_supplement(),
    )


def enrich_tv_batch(
    client: httpx.Client, tickers: list[str], limit: int
) -> dict[str, dict[str, Any]]:
    """头部标的用 TradingView 再核对一轮（限流）。"""
    out: dict[str, dict[str, Any]] = {}
    for t in tickers[:limit]:
        try:
            row = fetch_tradingview_quote(client, t)
            if row:
                out[t] = row
        except Exception:
            pass
        time.sleep(0.35)
    return out


def apply_static_enrichment(
    quotes: dict[str, dict[str, Any]], tickers: list[str]
) -> None:
    """NASDAQ / FMP / SA / 补全 多方交叉验证后写入 quotes。"""
    ctx = build_fusion_context()
    zh_names = load_zh_names()
    stock_quotes = load_stock_quotes()
    stock_websites = load_stock_websites()
    try:
        ex_dir = load_exchange_directory()
    except Exception as e:
        print(f"交易所名录加载失败: {e}", flush=True)
        ex_dir = {}

    tv_by_ticker: dict[str, dict[str, Any]] = {}
    try:
        tv_by_ticker = load_tradingview_screener(force=True)
    except Exception as e:
        print(f"TradingView 全市场扫描失败: {e}", flush=True)
        if TV_FUSION_TOP > 0:
            ranked = sorted(
                tickers,
                key=lambda t: float((ctx.lookup(ctx.nasdaq, t) or {}).get("marketCap") or 0),
                reverse=True,
            )
            try:
                with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
                    tv_by_ticker = enrich_tv_batch(client, ranked, TV_FUSION_TOP)
            except Exception as e2:
                print(f"TradingView 交叉验证批次失败: {e2}", flush=True)

    for t in tickers:
        q = quotes.setdefault(t, {})
        tv_row = screener_lookup(tv_by_ticker, t)
        fused = fuse_stock_quote(
            t,
            q,
            ctx,
            tv=tv_row,
        )
        from theme_tags import refine_stock_themes

        quotes[t] = fused
        fused["sectors"] = refine_stock_themes(
            t, fused.get("name") or "", fused.get("sectors") or []
        )
        if tv_row:
            for k in ("pe", "eps", "beta"):
                if tv_row.get(k) is not None:
                    q[k] = tv_row[k]

        if zh_names.get(t):
            q["nameZh"] = zh_names[t]

        sq = stock_quotes.get(t)
        if sq:
            if sq.get("pe") is not None:
                q["pe"] = sq["pe"]
            if sq.get("eps") is not None:
                q["eps"] = sq["eps"]
            if sq.get("beta") is not None:
                q["beta"] = sq["beta"]
            if sq.get("exchange"):
                q["exchange"] = sq["exchange"]
            if float(sq.get("high52") or 0) > 0:
                q["high52"] = sq["high52"]
            if float(sq.get("low52") or 0) > 0:
                q["low52"] = sq["low52"]

        sw = stock_websites.get(t)
        if sw and sw.get("website") and not q.get("website"):
            q["website"] = sw["website"]
            q["websiteLabel"] = sw.get("websiteLabel") or "官网"

        fc = ctx.lookup(ctx.fmp, t)
        if fc and fc.get("website") and not q.get("website"):
            q["website"] = fc["website"]
            try:
                host = urlparse(fc["website"]).netloc.replace("www.", "")
                if host:
                    q["websiteLabel"] = host
            except Exception:
                q["websiteLabel"] = "官网"

        if ex_dir and not normalize_tv_exchange(str(q.get("exchange") or "")):
            q["exchange"] = exchange_for_ticker(t, ex_dir, str(q.get("exchange") or ""))
        elif not q.get("exchange"):
            q["exchange"] = exchange_for_ticker(t, ex_dir, "")


def save_fmp_cache(cache: dict[str, dict[str, Any]]) -> None:
    FMP_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    FMP_CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def fetch_fmp_profile(client: httpx.Client, api_key: str, ticker: str) -> dict[str, Any] | None:
    r = client.get(
        FMP_PROFILE,
        params={"symbol": ticker, "apikey": api_key},
        timeout=25.0,
    )
    if r.status_code != 200:
        return None
    rows = r.json()
    if not isinstance(rows, list) or not rows:
        return None
    return parse_fmp_profile(rows[0])


def enrich_fmp_profiles(
    client: httpx.Client, api_key: str, tickers: list[str], limit: int
) -> dict[str, dict[str, Any]]:
    """增量拉取 FMP stable/profile（免费套餐按只计费，逐只缓存）。"""
    cache = load_fmp_cache()
    pending = [t for t in tickers if t not in cache][:limit]
    for t in pending:
        row = fetch_fmp_profile(client, api_key, t)
        if row:
            cache[t] = row
        time.sleep(0.45)
    save_fmp_cache(cache)
    return cache


def append_history(meta: dict[str, Any]) -> list[dict[str, float]]:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    hist: list[dict[str, float]] = []
    if HISTORY_FILE.exists():
        hist = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    hist.append({
        "t": time.time(),
        "avgChange": meta["avgChange24h"],
        "mcapT": meta["totalMarketCap"] / 1e12,
    })
    hist = hist[-48:]
    HISTORY_FILE.write_text(json.dumps(hist), encoding="utf-8")
    return hist


def nasdaq_lookup(nasdaq: dict[str, dict[str, Any]], ticker: str) -> dict[str, Any] | None:
    if ticker in nasdaq:
        return nasdaq[ticker]
    alt = ticker.replace(".", "-")
    if alt in nasdaq:
        return nasdaq[alt]
    return None


def company_key(name: str, ticker: str) -> str:
    """同一公司不同股票类别 / 优先股 → 合并为同一 key。"""
    n = (name or ticker).upper()
    for pat in (
        r"\s+DEPOSITARY.*",
        r"\s+PREFERRED.*",
        r"\s+PERPETUAL.*",
        r"\s+SERIES\s+.*",
        r"\s+(CLASS|CL)\s+[A-Z]\b.*",
        r"\s+(COMMON|CAPITAL)\s+STOCK.*",
        r"\s+ORDINARY\s+SHARES.*",
        r"\s+AMERICAN DEPOSITARY.*",
        r"\s+NEW YORK REGISTRY.*",
        r"\s+SUBORDINATE VOTING.*",
        r"\s+INCORPORATED",
        r"\s+CORPORATION",
        r"\s+CORP\b",
        r"\s+INC\b",
        r"\s+PLC\b",
        r"\s+LTD\b",
        r"\s+CO\b",
    ):
        n = re.sub(pat, "", n, flags=re.IGNORECASE)
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n[:48] or ticker.upper()


def recompute_payload_aggregates(payload: dict[str, Any]) -> None:
    """根据 stocks 重算 sector / narrative / meta 汇总。"""
    from theme_tags import refine_stock_themes

    stocks: list[dict[str, Any]] = payload["stocks"]
    for s in stocks:
        s["sectors"] = refine_stock_themes(
            s.get("ticker", ""),
            s.get("name") or "",
            s.get("sectors") or [],
        )
    stocks.sort(key=lambda x: (-float(x.get("marketCap") or 0), x["ticker"]))
    for i, s in enumerate(stocks, 1):
        s["rank"] = i

    total_mcap, avg_chg, mcap_diag = compute_market_totals(stocks)
    adv = sum(1 for s in stocks if float(s.get("change24h") or 0) > 0)
    dec = sum(1 for s in stocks if float(s.get("change24h") or 0) < 0)

    sector_stats: list[dict[str, Any]] = []
    for sid, meta in THEME_META.items():
        members = [s for s in stocks if sid in (s.get("sectors") or [])]
        if not members:
            continue
        tm = sum(float(s.get("marketCap") or 0) for s in members)
        if tm > 0:
            avg = (
                sum(float(s["change24h"]) * float(s.get("marketCap") or 0) for s in members)
                / tm
            )
            flow = sum(
                float(s.get("marketCap") or 0) * float(s["change24h"]) / 100 for s in members
            )
        else:
            avg = sum(float(s["change24h"]) for s in members) / len(members)
            flow = 0.0
        sector_stats.append({
            "id": sid,
            "label": meta["label"],
            "color": meta["color"],
            "count": len(members),
            "avgChange24h": round(avg, 2),
            "flow24h": flow,
            "topGainers": [
                {"ticker": t["ticker"], "change24h": t["change24h"]}
                for t in sorted(members, key=lambda x: -float(x["change24h"]))[:5]
            ],
        })
    sector_stats.sort(key=lambda x: -x["avgChange24h"])

    by_ticker = {s["ticker"]: s for s in stocks}
    narratives_out = []
    for nar in NARRATIVES:
        matched = [by_ticker[t] for t in nar["tickers"] if t in by_ticker]
        narratives_out.append({
            "id": nar["id"],
            "label": nar["label"],
            "count": len(matched),
            "stocks": matched,
        })

    meta = payload.setdefault("meta", {})
    meta["count"] = len(stocks)
    meta["avgChange24h"] = round(avg_chg, 2)
    meta["advancers"] = adv
    meta["decliners"] = dec
    meta["hasSectorData"] = sum(1 for s in stocks if s.get("sectors")) > 100
    meta["updated"] = datetime.now(timezone.utc).isoformat()
    meta["fusion"] = True
    apply_wilshire_total_mcap(meta, total_mcap, mcap_diag)
    apply_quotes_to_stocks(stocks, load_stock_quotes())

    payload["sectors"] = sector_stats
    payload["narratives"] = narratives_out
    payload["hot"] = sorted(stocks, key=lambda s: -abs(float(s["change24h"])))[:25]
    payload["gainers"] = sorted(stocks, key=lambda s: -float(s["change24h"]))[:25]
    payload["losers"] = sorted(stocks, key=lambda s: float(s["change24h"]))[:25]


def payload_age_sec(payload: dict[str, Any]) -> float | None:
    raw = (payload.get("meta") or {}).get("updated")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds()
    except Exception:
        return None


def payload_is_stale(payload: dict[str, Any], max_age: float | None = None) -> bool:
    if not payload.get("stocks"):
        return True
    limit = MARKET_STALE_SEC if max_age is None else max_age
    age = payload_age_sec(payload)
    return age is None or age > limit


def screener_lookup(screener: dict[str, dict[str, Any]], ticker: str) -> dict[str, Any] | None:
    t = ticker.upper().strip()
    if t in screener:
        return screener[t]
    for alt in (t.replace(".", "-"), t.replace("-", "."), t.replace(".", "/"), t.replace("/", ".")):
        if alt in screener:
            return screener[alt]
    return None


def apply_live_quote(stock: dict[str, Any], nd: dict[str, Any]) -> None:
    price = float(nd.get("price") or 0)
    if price > 0:
        stock["price"] = price
    if nd.get("change24h") is not None:
        stock["change24h"] = float(nd["change24h"])
    vol = float(nd.get("volume") or 0)
    if vol > 0:
        stock["volume"] = vol
    mcap = float(nd.get("marketCap") or 0)
    if mcap > 0:
        stock["marketCap"] = mcap
    turnover = float(nd.get("turnover") or 0)
    if turnover > 0:
        stock["turnover"] = turnover
    elif price > 0 and vol > 0:
        stock["turnover"] = price * vol
    spark = stock.get("spark") or []
    if price > 0 and spark:
        spark[-1]["c"] = price
        spark[-1]["h"] = max(float(spark[-1].get("h") or price), price)
        spark[-1]["l"] = min(float(spark[-1].get("l") or price), price)


def refresh_market_fast() -> dict[str, Any]:
    """NASDAQ Screener 批量刷新价格/涨跌幅/成交量（约 2–5 秒）。"""
    with _lock:
        payload = _state.get("payload")
    if not payload or not payload.get("stocks"):
        if CACHE_FILE.exists():
            payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        else:
            return build_payload()

    payload = json.loads(json.dumps(payload))
    try:
        from wilshire5000 import load_wilshire5000_cached

        load_wilshire5000_cached()
    except Exception as e:
        print(f"Wilshire5000 缓存刷新跳过: {e}", flush=True)

    tv_screener = load_tradingview_screener()
    nasdaq_screener: dict[str, dict[str, Any]] = {}
    try:
        nasdaq_screener = _load_nasdaq_screener_api()
    except Exception as e:
        print(f"NASDAQ 快速刷新备用失败: {e}", flush=True)
    ctx = build_fusion_context()
    hit = 0
    for s in payload.get("stocks", []):
        tk = s.get("ticker", "")
        tv = screener_lookup(tv_screener, tk)
        nd = screener_lookup(nasdaq_screener, tk) if not tv else None
        quote = tv or nd
        if not quote:
            continue
        fused = fuse_stock_quote(tk, s, ctx, tv=tv, live=nd)
        for key in ("price", "change24h", "marketCap", "volume", "turnover", "pe", "eps", "beta"):
            if fused.get(key) is not None:
                s[key] = fused[key]
        apply_live_quote(s, quote)
        hit += 1

    apply_quotes_to_stocks(payload.get("stocks", []), load_stock_quotes())
    _trigger_eps_enrich(payload)
    _trigger_holders_enrich(payload)

    meta = payload.setdefault("meta", {})
    parts = [
        p
        for p in str(meta.get("source") or "").split(" + ")
        if p
        and p not in ("NASDAQ Live", "TradingView Live", "Multi-source fusion")
    ]
    parts.extend(["TradingView Live", "Multi-source fusion"])
    meta["source"] = " + ".join(dict.fromkeys(parts))
    recompute_payload_aggregates(payload)
    rebuild_stock_index(payload)
    print(f"快速刷新: {hit}/{len(payload.get('stocks', []))} 只 @ {meta.get('updated')}", flush=True)
    return payload


def commit_payload(payload: dict[str, Any]) -> None:
    save_cache(payload)
    with _lock:
        _state["payload"] = payload
        _state["loading"] = False
        _state["error"] = None


def ensure_fresh_payload(force: bool = False) -> dict[str, Any]:
    """仅在无缓存数据时同步刷新；有数据时 force 只触发后台刷新。"""
    payload = get_payload()
    if payload.get("stocks") and force:
        _trigger_background_refresh()
        return payload
    if not force and not payload_is_stale(payload):
        return payload
    with _refresh_lock:
        payload = get_payload()
        if payload.get("stocks") and force:
            return payload
        if not force and not payload_is_stale(payload):
            return payload
        try:
            fresh = refresh_market_fast()
            commit_payload(fresh)
            return fresh
        except Exception as e:
            print(f"快速刷新失败: {e}", flush=True)
            with _lock:
                _state["error"] = str(e)
            return payload


def build_payload() -> dict[str, Any]:
    from theme_tags import refine_stock_themes

    tickers, names = load_universe()
    fmp_key = os.environ.get("FMP_API_KEY", "").strip()
    quotes: dict[str, dict[str, Any]] = {}
    source_parts = ["Yahoo Finance"]

    fmp_cache = load_fmp_cache() if fmp_key else {}
    fmp_batch = int(os.environ.get("FMP_BATCH_PER_REFRESH", "50"))

    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
        missing = [t for t in tickers]
        for i in range(0, len(missing), SPARK_BATCH):
            batch = missing[i : i + SPARK_BATCH]
            for attempt in range(3):
                try:
                    spark = fetch_yahoo_spark(client, batch)
                    for t, v in spark.items():
                        quotes.setdefault(t, {}).update(v)
                    if os.environ.get("YAHOO_VOLUME_ENRICH", "").strip() == "1":
                        enrich_spark_batch_volume(client, batch, quotes)
                    break
                except Exception:
                    time.sleep(2 * (attempt + 1))
            time.sleep(SPARK_DELAY)

        if fmp_key:
            source_parts.append("Financial Modeling Prep")
            fmp_cache = enrich_fmp_profiles(client, fmp_key, tickers, fmp_batch)
            for t in tickers:
                fc = fmp_cache.get(t)
                if not fc:
                    continue
                q = quotes.setdefault(t, {})
                if fc.get("marketCap"):
                    q["marketCap"] = fc["marketCap"]
                if fc.get("sectors"):
                    q["sectors"] = fc["sectors"]
                if fc.get("name"):
                    q["name"] = fc["name"]
                if fc.get("volume"):
                    q["volume"] = fc["volume"]
                if not q.get("price") and fc.get("price"):
                    q["price"] = fc["price"]
                if q.get("change24h") is None and fc.get("change24h") is not None:
                    q["change24h"] = fc["change24h"]
                if fc.get("website") and not q.get("website"):
                    q["website"] = fc["website"]

        try:
            nasdaq_ref = load_nasdaq_reference()
            source_parts.append("NASDAQ")
        except Exception as e:
            print(f"NASDAQ 参考数据加载失败: {e}", flush=True)

    apply_static_enrichment(quotes, tickers)
    if load_sa_cache():
        source_parts.append("StockAnalysis")
    if load_mcap_supplement():
        source_parts.append("MCap supplement")
    source_parts.append("Multi-source fusion")

    stocks: list[dict[str, Any]] = []
    for t in tickers:
        q = quotes.get(t)
        if not q or not q.get("price"):
            continue
        price = float(q["price"])
        chg = float(q.get("change24h") or 0)
        mcap = float(q.get("marketCap") or 0)
        stocks.append({
            "ticker": t,
            "name": q.get("name") or names.get(t, t),
            "nameZh": q.get("nameZh") or "",
            "price": price,
            "change24h": chg,
            "marketCap": mcap,
            "marketCapLabel": "",
            "volume": float(q.get("volume") or 0),
            "turnover": float(q.get("turnover") or 0) or (price * float(q.get("volume") or 0)),
            "pe": q.get("pe"),
            "eps": q.get("eps"),
            "beta": q.get("beta"),
            "exchange": q.get("exchange") or "",
            "high52": float(q.get("high52") or 0),
            "low52": float(q.get("low52") or 0),
            "sectors": refine_stock_themes(
                t, q.get("name") or names.get(t, t), q.get("sectors") or []
            ),
            "spark": q.get("spark") or [],
            "website": q.get("website") or "",
            "websiteLabel": q.get("websiteLabel") or "",
            "dataSources": (q.get("_fusion") or {}).get("marketCap", {}).get("used"),
        })

    stocks.sort(key=lambda x: (-x["marketCap"], x["ticker"]))
    for i, s in enumerate(stocks, 1):
        s["rank"] = i

    total_mcap, avg_chg, mcap_diag = compute_market_totals(stocks)
    adv = sum(1 for s in stocks if s["change24h"] > 0)
    dec = sum(1 for s in stocks if s["change24h"] < 0)

    sector_stats: list[dict[str, Any]] = []
    for sid, meta in THEME_META.items():
        members = [s for s in stocks if sid in s["sectors"]]
        if not members:
            continue
        tm = sum(s["marketCap"] for s in members)
        if tm > 0:
            avg = sum(s["change24h"] * s["marketCap"] for s in members) / tm
            flow = sum(s["marketCap"] * s["change24h"] / 100 for s in members)
        else:
            avg = sum(s["change24h"] for s in members) / len(members)
            flow = 0.0
        sector_stats.append({
            "id": sid,
            "label": meta["label"],
            "color": meta["color"],
            "count": len(members),
            "avgChange24h": round(avg, 2),
            "flow24h": flow,
            "topGainers": [
                {"ticker": t["ticker"], "change24h": t["change24h"]}
                for t in sorted(members, key=lambda x: -x["change24h"])[:5]
            ],
        })
    sector_stats.sort(key=lambda x: -x["avgChange24h"])

    by_ticker = {s["ticker"]: s for s in stocks}
    narratives_out = []
    for nar in NARRATIVES:
        matched = [by_ticker[t] for t in nar["tickers"] if t in by_ticker]
        narratives_out.append({
            "id": nar["id"],
            "label": nar["label"],
            "count": len(matched),
            "stocks": matched,
        })

    meta = {
        "source": " + ".join(source_parts),
        "count": len(stocks),
        "universe": len(tickers),
        "updated": datetime.now(timezone.utc).isoformat(),
        "avgChange24h": round(avg_chg, 2),
        "advancers": adv,
        "decliners": dec,
        "refreshSec": FAST_REFRESH_SEC,
        "hasSectorData": bool(fmp_key) and any(s["sectors"] for s in stocks),
        "fmpConfigured": bool(fmp_key),
        "fmpCached": len(fmp_cache),
        "fusion": True,
    }
    apply_wilshire_total_mcap(meta, total_mcap, mcap_diag)
    history = append_history(meta)

    return {
        "meta": meta,
        "history": history,
        "sectors": sector_stats,
        "narratives": narratives_out,
        "hot": sorted(stocks, key=lambda s: -abs(s["change24h"]))[:25],
        "gainers": sorted(stocks, key=lambda s: -s["change24h"])[:25],
        "losers": sorted(stocks, key=lambda s: s["change24h"])[:25],
        "stocks": stocks,
    }


def refresh_loop() -> None:
    time.sleep(STARTUP_DELAY_SEC)
    last_full = 0.0
    while True:
        try:
            fresh = refresh_market_fast()
            commit_payload(fresh)
        except Exception as e:
            print(f"定时快速刷新失败: {e}", flush=True)
            with _lock:
                _state["error"] = str(e)

        now = time.time()
        if now - last_full >= FULL_REFRESH_SEC:
            try:
                with _lock:
                    _state["rebuilding"] = True
                print("开始全量刷新（Yahoo spark）…", flush=True)
                payload = build_payload()
                commit_payload(payload)
                last_full = now
                print("全量刷新完成", flush=True)
            except Exception as e:
                print(f"全量刷新失败: {e}", flush=True)
                with _lock:
                    _state["error"] = str(e)
            finally:
                with _lock:
                    _state["rebuilding"] = False

        time.sleep(FAST_REFRESH_SEC)


_stock_index: dict[str, dict[str, Any]] = {}


def rebuild_stock_index(payload: dict[str, Any]) -> None:
    global _stock_index
    _stock_index = {s["ticker"]: s for s in payload.get("stocks", []) if s.get("ticker")}


def get_stock_row(ticker: str) -> dict[str, Any] | None:
    tk = ticker.upper().strip()
    row = _stock_index.get(tk)
    if row:
        return row
    with _lock:
        payload = _state.get("payload")
    if payload:
        return next((s for s in payload.get("stocks", []) if s["ticker"] == tk), None)
    return None


def get_payload() -> dict[str, Any]:
    data: dict[str, Any] | None = None
    with _lock:
        if _state["payload"]:
            data = _state["payload"]
    if data is not None:
        ensure_wilshire_in_payload(data)
        return data
    if CACHE_FILE.exists():
        try:
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            ensure_wilshire_in_payload(data)
            rebuild_stock_index(data)
            with _lock:
                if not _state["payload"]:
                    _state["payload"] = data
                    _state["loading"] = False
            return data
        except Exception:
            pass
    return {
        "meta": {"source": "loading", "count": 0, "updated": None},
        "stocks": [],
        "sectors": [],
        "narratives": [],
        "hot": [],
        "gainers": [],
        "losers": [],
        "history": [],
    }


_detail_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_chart_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_quote_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_links_cache: dict[str, tuple[float, dict[str, str]]] = {}
CHART_DISK_DIR = ROOT / "cache" / "charts"
CHART_DISK_TTL = int(os.environ.get("CHART_DISK_TTL", "3600"))
DETAIL_CACHE_TTL = 300
CHART_CACHE_TTL = int(os.environ.get("CHART_CACHE_TTL", "3600"))
QUOTE_CACHE_TTL = 300
LINKS_CACHE_TTL = 86400
_chart_fetch_locks: dict[str, threading.Lock] = {}
_chart_lock_guard = threading.Lock()
_chart_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="chart-bg")
_chart_refresh_pending: set[str] = set()
_chart_refresh_guard = threading.Lock()

CHART_RANGES: dict[str, tuple[str, str]] = {
    "1h": ("7d", "1h"),
    "4h": ("60d", "1h"),
    "1D": ("2y", "1d"),
    "1w": ("10y", "1wk"),
    "1M": ("max", "1mo"),
    "1y": ("max", "1mo"),
}


def resample_candles_grouped(
    candles: list[dict[str, Any]], group: int
) -> list[dict[str, Any]]:
    if group <= 1 or not candles:
        return candles
    out: list[dict[str, Any]] = []
    for i in range(0, len(candles), group):
        chunk = candles[i : i + group]
        if not chunk:
            continue
        out.append(
            {
                "t": chunk[0]["t"],
                "o": chunk[0]["o"],
                "h": max(float(c["h"]) for c in chunk),
                "l": min(float(c["l"]) for c in chunk),
                "c": chunk[-1]["c"],
                "v": sum(float(c.get("v") or 0) for c in chunk),
            }
        )
    return out


def resample_candles_yearly(candles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not candles:
        return candles
    buckets: dict[int, list[dict[str, Any]]] = {}
    for c in candles:
        year = time.gmtime(int(c["t"])).tm_year
        buckets.setdefault(year, []).append(c)
    out: list[dict[str, Any]] = []
    for year in sorted(buckets):
        chunk = buckets[year]
        out.append(
            {
                "t": chunk[0]["t"],
                "o": chunk[0]["o"],
                "h": max(float(x["h"]) for x in chunk),
                "l": min(float(x["l"]) for x in chunk),
                "c": chunk[-1]["c"],
                "v": sum(float(x.get("v") or 0) for x in chunk),
            }
        )
    return out


def normalize_chart_range_key(raw: str) -> str:
    s = (raw or "1D").strip()
    if s in CHART_RANGES:
        return s
    aliases = {
        "1H": "1h",
        "4H": "4h",
        "1d": "1D",
        "1W": "1w",
        "1w": "1w",
        "1m": "1M",
        "1Y": "1y",
        "6M": "1D",
        "5Y": "1y",
        "1W": "1w",
        "1M": "1M",
    }
    return aliases.get(s, aliases.get(s.upper(), "1D"))


def postprocess_chart_candles(
    range_key: str, candles: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if range_key == "4h":
        return resample_candles_grouped(candles, 4)
    if range_key == "1y":
        return resample_candles_yearly(candles)
    return candles

WEBSITE_RE = re.compile(
    r'Website</span>[\s\S]{0,250}?href="(https?://[^"]+)"',
    re.IGNORECASE,
)


def fetch_yahoo_chart(
    client: httpx.Client | None,
    ticker: str,
    range_param: str = "6mo",
    interval: str = "1d",
) -> dict[str, Any]:
    sym = yahoo_symbol(ticker)
    url = f"{YAHOO_CHART}/{sym}"
    params = {"range": range_param, "interval": interval}
    payload: dict[str, Any] | None = None
    try:
        from curl_cffi import requests as cr

        r = cr.get(
            url,
            params=params,
            impersonate="chrome120",
            timeout=12,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.status_code == 200:
            payload = r.json()
    except Exception:
        payload = None
    if payload is None:
        if client is not None:
            r = client.get(
                url,
                params=params,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=12.0,
            )
            r.raise_for_status()
            payload = r.json()
        else:
            with httpx.Client() as tmp:
                r = tmp.get(
                    url,
                    params=params,
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=12.0,
                )
                r.raise_for_status()
                payload = r.json()
    result_list = (payload.get("chart") or {}).get("result") or []
    if not result_list:
        raise RuntimeError("yahoo chart empty")
    result = result_list[0]
    meta = result.get("meta") or {}
    quote = (result.get("indicators") or {}).get("quote", [{}])[0]
    ts = result.get("timestamp") or []
    candles: list[dict[str, float]] = []
    for i, t in enumerate(ts):
        o, h, l, c = (
            quote.get("open", [None])[i],
            quote.get("high", [None])[i],
            quote.get("low", [None])[i],
            quote.get("close", [None])[i],
        )
        if c is None:
            continue
        candles.append({
            "t": int(t),
            "o": float(o if o is not None else c),
            "h": float(h if h is not None else c),
            "l": float(l if l is not None else c),
            "c": float(c),
            "v": float((quote.get("volume") or [0])[i] or 0),
        })
    price = float(meta.get("regularMarketPrice") or (candles[-1]["c"] if candles else 0))
    prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
    chg = ((price - prev) / prev * 100) if prev else 0.0
    vol = float(meta.get("regularMarketVolume") or 0)
    return {
        "price": price,
        "change24h": round(chg, 2),
        "volume": vol,
        "turnover": price * vol,
        "high52": float(meta.get("fiftyTwoWeekHigh") or 0),
        "low52": float(meta.get("fiftyTwoWeekLow") or 0),
        "exchange": meta.get("exchangeName") or "",
        "currency": meta.get("currency") or "USD",
        "candles": candles,
    }


def fetch_tradingview_quote(client: httpx.Client, ticker: str) -> dict[str, Any]:
    """与 TradingView Screener 同源字段核对。"""
    r = client.post(
        TV_SCANNER,
        json={
            "filter": [{"left": "name", "operation": "equal", "right": ticker.upper()}],
            "options": {"lang": "en"},
            "symbols": {"query": {"types": []}, "tickers": []},
            "columns": [
                "name",
                "close",
                "change",
                "market_cap_basic",
                "price_earnings_ttm",
                "volume",
                "Value.Traded",
                "earnings_per_share_basic_ttm",
                "beta_1_year",
                "dividends_yield_current",
            ],
            "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
            "range": [0, 1],
        },
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20.0,
    )
    if r.status_code != 200:
        return {}
    data = r.json().get("data") or []
    if not data:
        return {}
    row = data[0]["d"]
    sym = data[0].get("s") or ""
    exchange = sym.split(":")[0] if ":" in sym else ""
    return {
        "price": float(row[1] or 0),
        "change24h": round(float(row[2] or 0), 2),
        "marketCap": float(row[3] or 0),
        "pe": float(row[4] or 0) if row[4] else None,
        "volume": float(row[5] or 0),
        "turnover": float(row[6] or 0) if len(row) > 6 and row[6] else 0,
        "eps": float(row[7] or 0) if len(row) > 7 and row[7] else None,
        "beta": float(row[8] or 0) if len(row) > 8 and row[8] else None,
        "divYield": float(row[9] or 0) if len(row) > 9 and row[9] else None,
        "exchange": exchange,
    }


def fetch_company_links(ticker: str, exchange: str = "") -> dict[str, str]:
    """公司官网（FMP / 离线 stock_websites 缓存）。"""
    tk = ticker.upper().strip()
    now = time.time()
    cached = _links_cache.get(tk)
    if cached and cached[0] > now:
        return cached[1]

    links: dict[str, str] = {}
    fmp = load_fmp_cache().get(tk)
    if fmp and fmp.get("website"):
        links["website"] = fmp["website"]
        try:
            host = urlparse(links["website"]).netloc.replace("www.", "")
            if host:
                links["websiteLabel"] = host
        except Exception:
            links["websiteLabel"] = "官网"

    if not links.get("website"):
        sites = load_stock_websites()
        row = sites.get(tk)
        if row and row.get("website"):
            links["website"] = row["website"]
            links["websiteLabel"] = row.get("websiteLabel") or "官网"

    _links_cache[tk] = (now + LINKS_CACHE_TTL, links)
    return links


def _chart_lock_key(ticker: str, range_key: str) -> str:
    return f"{ticker.upper()}:{range_key}"


def _get_chart_fetch_lock(key: str) -> threading.Lock:
    with _chart_lock_guard:
        if key not in _chart_fetch_locks:
            _chart_fetch_locks[key] = threading.Lock()
        return _chart_fetch_locks[key]


def _chart_disk_path(ticker: str, range_key: str) -> Path:
    safe = re.sub(r"[^\w.-]", "_", ticker.upper())
    return CHART_DISK_DIR / f"{safe}_{range_key}.json"


def load_chart_disk(
    ticker: str, range_key: str, *, allow_stale: bool = False
) -> dict[str, Any] | None:
    path = _chart_disk_path(ticker, range_key)
    if not path.exists():
        return None
    if not allow_stale and time.time() - path.stat().st_mtime > CHART_DISK_TTL:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _spark_to_chart_candles(spark: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in spark:
        c = float(p.get("c") or 0)
        if c <= 0:
            continue
        o = float(p.get("o") or c)
        h = float(p.get("h") or c)
        l = float(p.get("l") or c)
        out.append({
            "t": int(p.get("t") or 0),
            "o": o,
            "h": h,
            "l": l,
            "c": c,
            "v": float(p.get("v") or 0),
        })
    return out


def _schedule_chart_refresh(ticker: str, range_key: str) -> None:
    key = _chart_lock_key(ticker, range_key)
    with _chart_refresh_guard:
        if key in _chart_refresh_pending:
            return
        _chart_refresh_pending.add(key)

    def _run() -> None:
        try:
            fetch_chart_cached(ticker, range_key)
        except Exception:
            pass
        finally:
            with _chart_refresh_guard:
                _chart_refresh_pending.discard(key)

    _chart_pool.submit(_run)


def _chart_api_payload(ticker: str, range_key: str, chart: dict[str, Any]) -> dict[str, Any]:
    tk = ticker.upper().strip()
    return {
        "data": {
            "ticker": tk,
            "range": range_key,
            "candles": chart.get("candles") or [],
            "high52": chart.get("high52") or 0,
            "low52": chart.get("low52") or 0,
            "currency": chart.get("currency") or "USD",
        }
    }


def save_chart_disk(ticker: str, range_key: str, data: dict[str, Any]) -> None:
    CHART_DISK_DIR.mkdir(parents=True, exist_ok=True)
    _chart_disk_path(ticker, range_key).write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )


def _fetch_chart_task(ticker: str, range_param: str, interval: str) -> dict[str, Any]:
    return fetch_yahoo_chart(None, ticker, range_param, interval)


def _fetch_tv_task(ticker: str) -> dict[str, Any]:
    with httpx.Client() as client:
        return fetch_tradingview_quote(client, ticker)


def get_cached_chart(ticker: str, range_key: str) -> dict[str, Any] | None:
    key = f"{ticker.upper()}:{range_key}"
    cached = _chart_cache.get(key)
    if cached and cached[0] > time.time():
        return cached[1]
    return None


def get_cached_quote(ticker: str) -> dict[str, Any] | None:
    key = ticker.upper()
    cached = _quote_cache.get(key)
    if cached and cached[0] > time.time():
        return cached[1]
    return None


def fetch_chart_cached(ticker: str, range_key: str) -> dict[str, Any]:
    tk = ticker.upper().strip()
    key = _chart_lock_key(tk, range_key)
    now = time.time()
    cached = _chart_cache.get(key)
    if cached and cached[0] > now:
        return cached[1]
    disk = load_chart_disk(tk, range_key)
    if disk:
        _chart_cache[key] = (now + CHART_CACHE_TTL, disk)
        return disk

    lock = _get_chart_fetch_lock(key)
    with lock:
        now = time.time()
        cached = _chart_cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
        disk = load_chart_disk(tk, range_key)
        if disk:
            _chart_cache[key] = (now + CHART_CACHE_TTL, disk)
            return disk
        range_param, interval = CHART_RANGES.get(range_key, CHART_RANGES["1D"])
        chart = _fetch_chart_task(tk, range_param, interval)
        candles = postprocess_chart_candles(range_key, chart.get("candles") or [])
        if candles:
            chart = {**chart, "candles": candles}
        _chart_cache[key] = (now + CHART_CACHE_TTL, chart)
        save_chart_disk(tk, range_key, chart)
        return chart


def fetch_quote_cached(ticker: str) -> dict[str, Any]:
    tk = ticker.upper().strip()
    now = time.time()
    cached = _quote_cache.get(tk)
    if cached and cached[0] > now:
        return cached[1]
    try:
        tv = screener_lookup(load_tradingview_screener(), tk)
        if tv:
            _quote_cache[tk] = (now + QUOTE_CACHE_TTL, tv)
            return tv
    except Exception:
        pass
    tv = _fetch_tv_task(tk)
    if tv:
        _quote_cache[tk] = (now + QUOTE_CACHE_TTL, tv)
    return tv or {}


def build_stock_detail(ticker: str, range_key: str = "1D") -> dict[str, Any] | None:
    tk = ticker.upper().strip()
    cache_key = f"{tk}:{range_key}"
    now = time.time()
    cached = _detail_cache.get(cache_key)
    if cached and cached[0] > now:
        return cached[1]

    row = get_stock_row(tk)

    chart_cached = get_cached_chart(tk, range_key)
    tv_cached = get_cached_quote(tk)
    chart: dict[str, Any] = chart_cached or {}
    tv: dict[str, Any] = tv_cached or {}

    if not chart_cached or not tv_cached:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = []
            if not chart_cached:
                range_param, interval = CHART_RANGES.get(range_key, CHART_RANGES["1D"])
                futures.append(("chart", pool.submit(_fetch_chart_task, tk, range_param, interval)))
            if not tv_cached:
                futures.append(("tv", pool.submit(_fetch_tv_task, tk)))
            for kind, fut in futures:
                try:
                    result = fut.result(timeout=30)
                    if kind == "chart":
                        chart = result
                        candles = postprocess_chart_candles(
                            range_key, chart.get("candles") or []
                        )
                        if candles:
                            chart = {**chart, "candles": candles}
                        _chart_cache[cache_key] = (now + CHART_CACHE_TTL, chart)
                    else:
                        tv = result or {}
                        if tv:
                            _quote_cache[tk] = (now + QUOTE_CACHE_TTL, tv)
                except Exception:
                    pass

    if not chart and not tv and not row:
        return None

    exchange = (tv.get("exchange") if tv else "") or chart.get("exchange") or ""
    links = fetch_company_links(tk, exchange)

    price = chart.get("price") or (tv.get("price") if tv else 0) or (row["price"] if row else 0)
    change = chart.get("change24h") if chart.get("price") else (tv.get("change24h") if tv else 0)
    if row and not chart.get("price"):
        change = row.get("change24h", change)

    mcap = float((tv.get("marketCap") if tv else 0) or (row.get("marketCap") if row else 0) or 0)
    pe = tv.get("pe") if tv else None
    eps = tv.get("eps") if tv else None
    beta = tv.get("beta") if tv else None
    if row:
        pe = pe if pe is not None else row.get("pe")
        eps = eps if eps is not None else row.get("eps")
        beta = beta if beta is not None else row.get("beta")
    sq = load_stock_quotes().get(tk, {})
    if sq:
        pe = pe if pe is not None else sq.get("pe")
        eps = eps if eps is not None else sq.get("eps")
        beta = beta if beta is not None else sq.get("beta")
    if eps is None and price > 0 and pe and float(pe) > 0:
        eps = round(price / float(pe), 4)
    volume = float((tv.get("volume") if tv else 0) or chart.get("volume") or 0)
    turnover = float((tv.get("turnover") if tv else 0) or chart.get("turnover") or price * volume)
    exchange = exchange or chart.get("exchange") or ""

    detail: dict[str, Any] = {
        "ticker": tk,
        "name": (row.get("name") if row else tk),
        "price": price,
        "change24h": change,
        "marketCap": mcap,
        "pe": pe,
        "eps": eps,
        "beta": beta,
        "divYield": tv.get("divYield") if tv else None,
        "volume": volume,
        "turnover": turnover,
        "high52": chart.get("high52") or 0,
        "low52": chart.get("low52") or 0,
        "exchange": exchange,
        "currency": chart.get("currency") or "USD",
        "sectors": row.get("sectors", []) if row else [],
        "candles": chart.get("candles") or [],
        "links": links,
        "range": range_key,
    }
    _detail_cache[cache_key] = (now + DETAIL_CACHE_TTL, detail)
    return detail


def build_stock_quote(ticker: str) -> dict[str, Any] | None:
    """仅行情指标（无 K 线），命中缓存时毫秒级。"""
    tk = ticker.upper().strip()
    row = get_stock_row(tk)
    tv = fetch_quote_cached(tk)
    if not tv and not row:
        return None

    price = float((tv.get("price") if tv else 0) or (row["price"] if row else 0) or 0)
    change = float((tv.get("change24h") if tv else 0) or (row.get("change24h") if row else 0) or 0)
    volume = float((tv.get("volume") if tv else 0) or (row.get("volume") if row else 0) or 0)
    mcap = float((tv.get("marketCap") if tv else 0) or (row.get("marketCap") if row else 0) or 0)
    turnover = float((tv.get("turnover") if tv else 0) or (price * volume if price and volume else 0))

    exchange = (tv.get("exchange") if tv else "") or ""
    links = fetch_company_links(tk, exchange)

    pe = tv.get("pe") if tv else None
    eps = tv.get("eps") if tv else None
    beta = tv.get("beta") if tv else None
    if row:
        pe = pe if pe is not None else row.get("pe")
        eps = eps if eps is not None else row.get("eps")
        beta = beta if beta is not None else row.get("beta")
    sq = load_stock_quotes().get(tk, {})
    if sq:
        pe = pe if pe is not None else sq.get("pe")
        eps = eps if eps is not None else sq.get("eps")
        beta = beta if beta is not None else sq.get("beta")
    if eps is None and price > 0 and pe and float(pe) > 0:
        eps = round(price / float(pe), 4)

    return {
        "ticker": tk,
        "name": (row.get("name") if row else tk),
        "nameZh": (row.get("nameZh") if row else "") or "",
        "price": price,
        "change24h": change,
        "marketCap": mcap,
        "pe": pe,
        "eps": eps,
        "beta": beta,
        "divYield": tv.get("divYield") if tv else None,
        "volume": volume,
        "turnover": turnover,
        "exchange": exchange,
        "currency": "USD",
        "sectors": row.get("sectors", []) if row else [],
        "links": links,
    }


app = FastAPI(title="US Narrative Live Market API")

FRONTEND_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "FRONTEND_URL",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS + ["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

CHART_DISK_DIR.mkdir(parents=True, exist_ok=True)
app.mount(
    "/chart-cache",
    StaticFiles(directory=str(CHART_DISK_DIR)),
    name="chart-cache",
)

setup_google_auth(app)


_eps_enrich_lock = threading.Lock()


def _trigger_eps_enrich(payload: dict[str, Any] | None = None) -> None:
    if EPS_ENRICH_BATCH <= 0:
        return
    if not _eps_enrich_lock.acquire(blocking=False):
        return

    def _run() -> None:
        try:
            with _lock:
                p = payload or _state.get("payload")
            if not p or not p.get("stocks"):
                return
            ranked = sorted(
                p["stocks"],
                key=lambda x: float(x.get("marketCap") or 0),
                reverse=True,
            )
            quotes = load_stock_quotes()
            stocks_by = {s["ticker"]: s for s in ranked}
            added = enrich_quotes_batch(
                [s["ticker"] for s in ranked],
                quotes,
                stocks_by,
                limit=EPS_ENRICH_BATCH,
                delay=0.32,
            )
            if not added:
                return
            save_stock_quotes(quotes)
            with _lock:
                cur = _state.get("payload")
                if cur and cur.get("stocks"):
                    apply_quotes_to_stocks(cur["stocks"], quotes)
                    commit_payload(cur)
            print(f"EPS 补全 +{added} 只（累计缓存 {sum(1 for v in quotes.values() if v.get('eps'))}）", flush=True)
        except Exception as e:
            print(f"EPS 补全失败: {e}", flush=True)
        finally:
            _eps_enrich_lock.release()

    threading.Thread(target=_run, daemon=True).start()


_holders_enrich_lock = threading.Lock()


def _trigger_holders_enrich(payload: dict[str, Any] | None = None) -> None:
    if HOLDERS_ENRICH_BATCH <= 0:
        return
    if not _holders_enrich_lock.acquire(blocking=False):
        return

    def _run() -> None:
        try:
            from stock_holders import enrich_shareholders_batch

            with _lock:
                p = payload or _state.get("payload")
            if not p or not p.get("stocks"):
                return
            ranked = sorted(
                p["stocks"],
                key=lambda x: float(x.get("marketCap") or 0),
                reverse=True,
            )
            added = enrich_shareholders_batch(
                [s["ticker"] for s in ranked],
                limit=HOLDERS_ENRICH_BATCH,
                delay=0.2,
                workers=HOLDERS_ENRICH_WORKERS,
            )
            if added:
                print(f"股权结构缓存 +{added} 只", flush=True)
        except Exception as e:
            print(f"股权结构补全失败: {e}", flush=True)
        finally:
            _holders_enrich_lock.release()

    threading.Thread(target=_run, daemon=True).start()


def _trigger_background_refresh() -> None:
    if not _refresh_lock.acquire(blocking=False):
        return

    def _run() -> None:
        try:
            fresh = refresh_market_fast()
            commit_payload(fresh)
        except Exception as e:
            print(f"后台快速刷新失败: {e}", flush=True)
        finally:
            _refresh_lock.release()

    threading.Thread(target=_run, daemon=True).start()


@app.get("/api/macro/cpi-zone")
def api_macro_cpi_zone(refresh: bool = False) -> dict[str, Any]:
    from fred_macro import build_cpi_zone_payload, load_cpi_zone_cached
    from zone_snapshots import load_public_zone, sync_zone_snapshots

    if not refresh:
        pub = load_public_zone("cpi_zone.json")
        if pub and len(pub.get("items") or []) >= 4:
            return {"data": pub}
    data = build_cpi_zone_payload() if refresh else load_cpi_zone_cached()
    if data.get("error"):
        return {"error": data["error"], "data": data}
    sync_zone_snapshots()
    return {"data": data}


@app.get("/api/macro/flash-news/{news_id}")
def api_macro_flash_news_detail(news_id: str) -> dict[str, Any]:
    from home_zones import get_flash_news_detail

    return {"data": get_flash_news_detail(news_id)}


@app.get("/api/macro/policy-zone")
def api_macro_policy_zone(refresh: bool = False) -> dict[str, Any]:
    from home_zones import build_policy_zone_payload, load_policy_zone_cached
    from zone_snapshots import sync_zone_snapshots

    if refresh:
        data = build_policy_zone_payload()
        from home_zones import POLICY_CACHE
        import json

        POLICY_CACHE.parent.mkdir(parents=True, exist_ok=True)
        POLICY_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    else:
        data = load_policy_zone_cached()
    sync_zone_snapshots()
    return {"data": data}


@app.get("/api/market/earnings-zone")
def api_market_earnings_zone(refresh: bool = False) -> dict[str, Any]:
    from home_zones import build_earnings_zone_payload, load_earnings_zone_cached
    from zone_snapshots import sync_zone_snapshots

    if refresh:
        data = build_earnings_zone_payload()
        from home_zones import EARNINGS_CACHE
        import json

        EARNINGS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        EARNINGS_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    else:
        data = load_earnings_zone_cached()
    sync_zone_snapshots()
    return {"data": data}


@app.get("/api/market/capital-flow-leaders")
def api_capital_flow_leaders(refresh: bool = False) -> dict[str, Any]:
    from stock_money_flow import (
        build_capital_flow_leaders_fast,
        capital_flow_cache_stale,
        is_capital_flow_rebuilding,
        load_capital_flow_cached,
        schedule_capital_flow_rebuild,
    )
    from zone_snapshots import load_public_zone, sync_zone_snapshots

    with _lock:
        stocks = list((_state.get("payload") or {}).get("stocks") or [])
    if not stocks:
        data = get_payload()
        stocks = data.get("stocks") or []

    def _after_rebuild() -> None:
        try:
            sync_zone_snapshots()
        except Exception:
            pass

    data: dict[str, Any] | None = None
    if not refresh:
        pub = load_public_zone("capital_flow_leaders.json")
        if pub and pub.get("leaders"):
            data = pub
        if not data:
            data = load_capital_flow_cached()
    if not data and stocks:
        data = build_capital_flow_leaders_fast(stocks)

    stale = refresh or capital_flow_cache_stale()
    loading = is_capital_flow_rebuilding()
    if stocks and (stale or not (data and data.get("leaders"))):
        if schedule_capital_flow_rebuild(stocks, refresh=refresh, on_done=_after_rebuild):
            loading = True

    if not data:
        data = {
            "leaders": [],
            "source": "Yahoo Finance · Chaikin 资金流向",
        }

    return {"data": data, "loading": loading}


@app.get("/api/market/fear-greed")
def api_market_fear_greed(refresh: bool = False) -> dict[str, Any]:
    from fear_greed import build_fear_greed_payload, load_fear_greed_cached
    from zone_snapshots import load_public_zone, sync_zone_snapshots

    if not refresh:
        pub = load_public_zone("fear_greed.json")
        if pub and pub.get("score") is not None:
            return {"data": pub}
    data = build_fear_greed_payload() if refresh else load_fear_greed_cached()
    sync_zone_snapshots()
    return {"data": data}


@app.get("/api/market")
def api_market(fresh: bool = False) -> dict[str, Any]:
    data = get_payload()
    if not data.get("stocks"):
        data = ensure_fresh_payload(force=False)
    elif fresh or payload_is_stale(data):
        _trigger_background_refresh()
    has_data = bool(data.get("stocks"))
    with _lock:
        rebuilding = _state["rebuilding"]
        err = _state["error"]
    return {
        "data": data,
        "loading": False if has_data else _state.get("loading", False),
        "rebuilding": rebuilding,
        "error": err,
    }


@app.get("/api/stock/{ticker}")
def api_stock_detail(ticker: str, range: str = "1D") -> dict[str, Any]:
    detail = build_stock_detail(ticker, normalize_chart_range_key(range))
    if not detail:
        return {"error": "not_found"}
    return {"data": detail}


@app.get("/api/stock/{ticker}/quote")
def api_stock_quote(ticker: str) -> dict[str, Any]:
    quote = build_stock_quote(ticker)
    if not quote:
        return {"error": "not_found"}
    return {"data": quote}


@app.get("/api/stock/{ticker}/shareholders")
def api_stock_shareholders(ticker: str, refresh: bool = False) -> dict[str, Any]:
    from stock_holders import get_shareholders

    tk = ticker.upper().strip()
    if not tk:
        return {"error": "invalid_ticker"}
    data = get_shareholders(tk, refresh=refresh)
    if not data.get("holders"):
        _trigger_holders_enrich()
        return {"data": data, "loading": True}
    return {"data": data}


@app.get("/api/stock/{ticker}/filings")
def api_stock_filings(ticker: str, refresh: bool = False) -> dict[str, Any]:
    from stock_filings import get_filings

    tk = ticker.upper().strip()
    if not tk:
        return {"error": "invalid_ticker"}
    data = get_filings(tk, refresh=refresh)
    return {"data": data}


@app.get("/api/exchange-directory")
def api_exchange_directory() -> dict[str, str]:
    try:
        return load_exchange_directory()
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/stock/{ticker}/tv-symbol")
def api_tv_symbol(ticker: str) -> dict[str, str]:
    tk = ticker.upper().strip()
    ex_dir = load_exchange_directory()
    ex = exchange_for_ticker(tk, ex_dir)
    return {"ticker": tk, "exchange": ex, "symbol": tradingview_symbol(tk, ex)}


@app.get("/api/stock/{ticker}/chart")
def api_stock_chart(ticker: str, range: str = "1D") -> dict[str, Any]:
    """K 线：内存/磁盘立即返回，过期磁盘作兜底并后台刷新，避免阻塞事件循环。"""
    range_key = normalize_chart_range_key(range)
    tk = ticker.upper().strip()
    empty = {
        "ticker": tk,
        "range": range_key,
        "candles": [],
        "high52": 0,
        "low52": 0,
        "currency": "USD",
    }

    mem = get_cached_chart(tk, range_key)
    if mem and mem.get("candles"):
        return _chart_api_payload(tk, range_key, mem)

    disk = load_chart_disk(tk, range_key)
    if disk and disk.get("candles"):
        return _chart_api_payload(tk, range_key, disk)

    stale = load_chart_disk(tk, range_key, allow_stale=True)
    if stale and stale.get("candles"):
        _schedule_chart_refresh(tk, range_key)
        return _chart_api_payload(tk, range_key, stale)

    row = get_stock_row(tk)
    if row and row.get("spark"):
        spark_candles = _spark_to_chart_candles(row["spark"])
        if len(spark_candles) >= 2:
            _schedule_chart_refresh(tk, range_key)
            return _chart_api_payload(
                tk,
                range_key,
                {
                    "candles": spark_candles,
                    "high52": row.get("high52") or 0,
                    "low52": row.get("low52") or 0,
                    "currency": "USD",
                },
            )

    _schedule_chart_refresh(tk, range_key)
    return {"data": empty}


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    with _lock:
        loading = _state["loading"]
        err = _state["error"]
        meta = (_state.get("payload") or {}).get("meta") or {}
    return {
        "ok": True,
        "loading": loading,
        "error": err,
        "updated": meta.get("updated"),
        "count": meta.get("count"),
    }


if __name__ == "__main__":
    import uvicorn

    load_dotenv()

    if CACHE_FILE.exists():
        with _lock:
            boot = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            ensure_wilshire_in_payload(boot)
            _state["payload"] = boot
            _state["loading"] = False
        rebuild_stock_index(_state["payload"])
        save_cache(_state["payload"])

    def _boot_refresh() -> None:
        try:
            p = get_payload()
            if p.get("stocks"):
                _trigger_background_refresh()
            else:
                commit_payload(ensure_fresh_payload(force=False))
        except Exception as e:
            print(f"启动刷新失败: {e}", flush=True)

    def _boot_zones() -> None:
        try:
            from zone_snapshots import sync_zone_snapshots

            n = sync_zone_snapshots()
            if n:
                print(f"专区快照已同步: {', '.join(n)}", flush=True)
            missing = []
            if not (ROOT / "cache" / "policy_zone.json").exists():
                missing.append("policy")
            if not (ROOT / "cache" / "earnings_zone.json").exists():
                missing.append("earnings")
            if not (ROOT / "cache" / "fear_greed.json").exists():
                missing.append("fear_greed")
            if missing:

                def _build() -> None:
                    try:
                        if "policy" in missing:
                            from home_zones import build_policy_zone_payload

                            build_policy_zone_payload()
                        if "earnings" in missing:
                            from home_zones import build_earnings_zone_payload

                            build_earnings_zone_payload()
                        if "fear_greed" in missing:
                            from fear_greed import build_fear_greed_payload

                            build_fear_greed_payload()
                        sync_zone_snapshots()
                    except Exception as e:
                        print(f"专区后台构建失败: {e}", flush=True)

                threading.Thread(target=_build, daemon=True).start()
        except Exception as e:
            print(f"专区快照同步失败: {e}", flush=True)

    def _policy_zone_loop() -> None:
        import time as _time

        while True:
            _time.sleep(int(os.environ.get("POLICY_ZONE_REFRESH_AFTER", str(3 * 60))))
            try:
                from home_zones import build_policy_zone_payload, POLICY_CACHE
                from zone_snapshots import sync_zone_snapshots
                import json

                data = build_policy_zone_payload()
                POLICY_CACHE.parent.mkdir(parents=True, exist_ok=True)
                POLICY_CACHE.write_text(
                    json.dumps(data, ensure_ascii=False), encoding="utf-8"
                )
                sync_zone_snapshots()
            except Exception as e:
                print(f"政策专区刷新失败: {e}", flush=True)

    def _boot_capital_flow() -> None:
        import time as _time

        for _ in range(24):
            with _lock:
                stocks = list((_state.get("payload") or {}).get("stocks") or [])
            if stocks:
                break
            _time.sleep(5)
        if not stocks:
            return
        try:
            from stock_money_flow import schedule_capital_flow_rebuild
            from zone_snapshots import sync_zone_snapshots

            schedule_capital_flow_rebuild(
                stocks,
                refresh=False,
                on_done=sync_zone_snapshots,
            )
            print("资金流向后台构建已启动", flush=True)
        except Exception as e:
            print(f"资金流向构建失败: {e}", flush=True)

    def _capital_flow_loop() -> None:
        import time as _time

        while True:
            _time.sleep(int(os.environ.get("CAPITAL_FLOW_REFRESH_SEC", str(45 * 60))))
            try:
                with _lock:
                    stocks = list((_state.get("payload") or {}).get("stocks") or [])
                if not stocks:
                    continue
                from stock_money_flow import schedule_capital_flow_rebuild
                from zone_snapshots import sync_zone_snapshots

                schedule_capital_flow_rebuild(
                    stocks,
                    refresh=True,
                    on_done=sync_zone_snapshots,
                )
            except Exception as e:
                print(f"资金流向定时刷新失败: {e}", flush=True)

    threading.Thread(target=_boot_refresh, daemon=True).start()
    threading.Thread(target=_boot_zones, daemon=True).start()
    threading.Thread(target=_boot_capital_flow, daemon=True).start()
    threading.Thread(target=_capital_flow_loop, daemon=True).start()
    threading.Thread(target=_policy_zone_loop, daemon=True).start()
    threading.Thread(target=refresh_loop, daemon=True).start()
    print(
        f"Live market API http://127.0.0.1:8000  "
        f"fast={FAST_REFRESH_SEC}s full={FULL_REFRESH_SEC}s stale={MARKET_STALE_SEC}s"
    )
    print(
        "Data: multi-source fusion (NASDAQ+FMP+SA+TV+Yahoo) | "
        f"active refresh every {FAST_REFRESH_SEC}s"
    )
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
