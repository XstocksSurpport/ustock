#!/usr/bin/env python3
"""批量补全 stock_quotes.json（StockAnalysis + NASDAQ 名录 + Yahoo 52 周）。"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    YAHOO_CHART,
    exchange_for_ticker,
    load_exchange_directory,
    load_fmp_cache,
    load_nasdaq_reference,
    nasdaq_lookup,
    normalize_tv_exchange,
    yahoo_symbol,
)
from stock_fundamentals import (  # noqa: E402
    PUBLIC_QUOTES_FILE,
    STOCK_QUOTES_FILE,
    fetch_stockanalysis_fundamentals,
    merge_fundamental_row,
    parse_num,
    parse_stockanalysis_html,
    sa_symbol,
    save_stock_quotes,
)

OUT = STOCK_QUOTES_FILE
PUBLIC_OUT = PUBLIC_QUOTES_FILE
TICKERS_FILE = ROOT / "us_full_tickers.txt"

SA_URL = "https://stockanalysis.com/stocks/{sym}/"


def parse_stockanalysis(html: str) -> dict | None:
    return parse_stockanalysis_html(html)


def fetch_yahoo_52w(client: httpx.Client, ticker: str) -> dict:
    sym = yahoo_symbol(ticker)
    try:
        r = client.get(
            f"{YAHOO_CHART}/{sym}",
            params={"range": "1d", "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=18.0,
        )
        if r.status_code != 200:
            return {}
        result = (r.json().get("chart") or {}).get("result")
        if not result:
            return {}
        meta = result[0].get("meta") or {}
        out: dict = {}
        h = float(meta.get("fiftyTwoWeekHigh") or 0)
        l = float(meta.get("fiftyTwoWeekLow") or 0)
        if h > 0:
            out["high52"] = h
        if l > 0:
            out["low52"] = l
        vol = float(meta.get("regularMarketVolume") or 0)
        if vol > 0:
            out["volume"] = vol
        ex = normalize_tv_exchange(str(meta.get("exchangeName") or ""))
        if ex:
            out["exchange"] = ex
        return out
    except Exception:
        return {}


def merge_row(base: dict, extra: dict) -> dict:
    return merge_fundamental_row(base, extra)


def seed_from_local(
    tickers: list[str],
    stocks_by_ticker: dict[str, dict],
    nasdaq: dict,
    ex_dir: dict,
    fmp: dict,
) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for t in tickers:
        row: dict = {}
        s = stocks_by_ticker.get(t) or {}
        if s.get("price"):
            row["price"] = s["price"]
        nd = nasdaq_lookup(nasdaq, t) if nasdaq else None
        if nd:
            if float(nd.get("volume") or 0) > 0:
                row["volume"] = float(nd["volume"])
            if float(nd.get("price") or 0) > 0 and row.get("volume"):
                row["turnover"] = float(nd.get("turnover") or 0) or (
                    float(nd["price"]) * float(row["volume"])
                )
        fc = fmp.get(t)
        if fc and float(fc.get("volume") or 0) > 0:
            row["volume"] = float(fc["volume"])
        row["exchange"] = exchange_for_ticker(t, ex_dir, s.get("exchange") or "")
        for k in ("pe", "eps", "beta", "high52", "low52", "volume", "turnover"):
            if s.get(k) is not None and s.get(k) != 0:
                row[k] = s[k]
        out[t] = row
    return out


def needs_fetch(row: dict) -> bool:
    return not row.get("eps") or not row.get("pe") or not row.get("high52")


def load_tickers(limit: int | None) -> tuple[list[str], dict[str, dict]]:
    stocks_by: dict[str, dict] = {}
    if CACHE_FILE.exists():
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        stocks = sorted(
            data.get("stocks", []),
            key=lambda s: float(s.get("marketCap") or 0),
            reverse=True,
        )
        for s in stocks:
            t = (s.get("ticker") or "").upper()
            if t:
                stocks_by[t] = s
        tickers = list(stocks_by.keys())
        if limit:
            tickers = tickers[:limit]
        return tickers, stocks_by
    if TICKERS_FILE.exists():
        tickers = [t.strip().upper() for t in TICKERS_FILE.read_text().splitlines() if t.strip()]
        if limit:
            tickers = tickers[:limit]
        return tickers, stocks_by
    return [], stocks_by


def save_quotes(quotes: dict[str, dict]) -> None:
    save_stock_quotes(quotes)


async def fetch_sa_one(
    client: httpx.AsyncClient, ticker: str, sem: asyncio.Semaphore
) -> tuple[str, dict | None]:
    async with sem:
        url = SA_URL.format(sym=sa_symbol(ticker))
        try:
            r = await client.get(url, timeout=22.0)
            if r.status_code != 200:
                return ticker, None
            return ticker, parse_stockanalysis(r.text)
        except Exception:
            return ticker, None


async def run_sa_batch(
    pending: list[str],
    quotes: dict[str, dict],
    workers: int,
    yahoo_client: httpx.Client,
    yahoo_delay: float,
) -> int:
    sem = asyncio.Semaphore(workers)
    ok = 0
    done = 0
    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
        trust_env=False,
    ) as client:
        tasks = [fetch_sa_one(client, t, sem) for t in pending]
        for coro in asyncio.as_completed(tasks):
            t, row = await coro
            done += 1
            if row:
                quotes[t] = merge_row(quotes.get(t, {}), row)
                ok += 1
            q = quotes.get(t, {})
            if (not q.get("high52") or not q.get("volume")) and yahoo_delay >= 0:
                yrow = fetch_yahoo_52w(yahoo_client, t)
                if yrow:
                    quotes[t] = merge_row(q, yrow)
                if yahoo_delay > 0:
                    time.sleep(yahoo_delay)
            if done % 100 == 0:
                save_quotes(quotes)
                print(f"  {done}/{len(pending)} SA ok={ok}, total={len(quotes)}", flush=True)
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--yahoo-delay", type=float, default=0.08)
    ap.add_argument("--refresh", action="store_true", help="忽略已有缓存，全部重拉")
    args = ap.parse_args()

    tickers, stocks_by = load_tickers(args.limit or None)
    if not tickers:
        print("无股票列表", flush=True)
        sys.exit(1)

    print("加载 NASDAQ / 交易所名录…", flush=True)
    nasdaq = load_nasdaq_reference()
    ex_dir = load_exchange_directory()
    fmp = load_fmp_cache()

    existing: dict[str, dict] = {}
    if OUT.exists() and not args.refresh:
        existing = json.loads(OUT.read_text(encoding="utf-8"))

    quotes = seed_from_local(tickers, stocks_by, nasdaq, ex_dir, fmp)
    for t, row in existing.items():
        if t in quotes:
            quotes[t] = merge_row(quotes[t], row)

    pending = [t for t in tickers if needs_fetch(quotes.get(t, {}))]
    print(
        f"quotes: {len(tickers)} tickers, {len(pending)} need fetch "
        f"(workers={args.workers})",
        flush=True,
    )

    yahoo_client = httpx.Client(trust_env=False)
    try:
        ok = asyncio.run(
            run_sa_batch(pending, quotes, args.workers, yahoo_client, args.yahoo_delay)
        )
    finally:
        yahoo_client.close()

    save_quotes(quotes)
    with_eps = sum(1 for t in tickers if quotes.get(t, {}).get("eps"))
    with_pe = sum(1 for t in tickers if quotes.get(t, {}).get("pe"))
    with_52 = sum(1 for t in tickers if quotes.get(t, {}).get("high52"))
    print(
        f"done: {len(quotes)} quotes, SA batch ok={ok}, "
        f"EPS={with_eps}, PE={with_pe}, 52w={with_52}",
        flush=True,
    )


if __name__ == "__main__":
    main()
