#!/usr/bin/env python3
"""对 NASDAQ/FMP 仍缺市值的标的，从 StockAnalysis 页面解析真实市值（仅补缺失）。"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    recompute_payload_aggregates,
    save_cache,
    themes_from_nasdaq_industry,
)

SA_CACHE = ROOT / "cache" / "stockanalysis_enrich.json"
MCAP_RE = re.compile(
    r"Market Cap</a>[\s\S]{0,400}?>([\d.,]+)\s*([BMKT])?\s*<",
    re.IGNORECASE,
)
SECTOR_RE = re.compile(
    r'Sector</span>[\s\S]{0,400}?class="dothref[^"]*">([^<]+)</a>',
    re.IGNORECASE,
)

SA_SECTOR_TO_THEME: dict[str, list[str]] = {
    "Technology": ["ai"],
    "Healthcare": ["enterprise"],
    "Health Care": ["enterprise"],
    "Financial": ["enterprise"],
    "Financials": ["enterprise"],
    "Communication Services": ["optical"],
    "Consumer Cyclical": ["enterprise"],
    "Consumer Defensive": ["enterprise"],
    "Industrials": ["robotics"],
    "Real Estate": ["rwa"],
    "Utilities": ["power"],
    "Energy": ["power"],
    "Basic Materials": ["power"],
    "Materials": ["power"],
}


def parse_mcap(text: str) -> float:
    m = MCAP_RE.search(text)
    if not m:
        return 0.0
    num = float(m.group(1).replace(",", ""))
    suf = (m.group(2) or "").upper()
    mult = {"B": 1e9, "M": 1e6, "T": 1e12, "K": 1e3}.get(suf, 1.0)
    return num * mult


def parse_sector(text: str) -> list[str]:
    m = SECTOR_RE.search(text)
    if not m:
        return []
    label = m.group(1).strip()
    if label in SA_SECTOR_TO_THEME:
        return list(SA_SECTOR_TO_THEME[label])
    return themes_from_nasdaq_industry(label)


async def fetch_one(client: httpx.AsyncClient, ticker: str) -> dict | None:
    url = f"https://stockanalysis.com/stocks/{ticker.lower()}/"
    try:
        r = await client.get(url, timeout=20.0)
        if r.status_code != 200:
            return None
        mcap = parse_mcap(r.text)
        sectors = parse_sector(r.text)
        row: dict = {}
        if mcap > 0:
            row["marketCap"] = mcap
        if sectors:
            row["sectors"] = sectors
        return row or None
    except Exception:
        return None


async def run_async(tickers: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    sem = asyncio.Semaphore(8)

    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
    ) as client:

        async def one(t: str) -> None:
            async with sem:
                row = await fetch_one(client, t)
                if row:
                    out[t] = row
                await asyncio.sleep(0.35)

        await asyncio.gather(*[one(t) for t in tickers])

    return out


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    if SA_CACHE.exists():
        cached = json.loads(SA_CACHE.read_text(encoding="utf-8"))
    else:
        cached = {}
    need_sec = {s["ticker"] for s in payload["stocks"] if not s.get("sectors")}
    need_mcap = {
        s["ticker"] for s in payload["stocks"] if not float(s.get("marketCap") or 0)
    }
    pending = sorted(need_mcap | need_sec)
    print(f"StockAnalysis 待补 {len(pending)} 只…")
    if pending:
        new = asyncio.run(run_async(pending))
        for t, row in new.items():
            prev = cached.get(t) or {}
            if row.get("marketCap"):
                prev["marketCap"] = row["marketCap"]
            if row.get("sectors"):
                prev["sectors"] = row["sectors"]
            cached[t] = prev
        SA_CACHE.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")

    filled_mcap = filled_sec = 0
    for s in payload["stocks"]:
        row = cached.get(s["ticker"])
        if not row:
            continue
        if not float(s.get("marketCap") or 0) and float(row.get("marketCap") or 0):
            s["marketCap"] = row["marketCap"]
            filled_mcap += 1
        if not s.get("sectors") and row.get("sectors"):
            s["sectors"] = row["sectors"]
            filled_sec += 1
    recompute_payload_aggregates(payload)
    save_cache(payload)
    left_m = sum(1 for s in payload["stocks"] if not float(s.get("marketCap") or 0))
    left_s = sum(1 for s in payload["stocks"] if not s.get("sectors"))
    print(f"市值+{filled_mcap} 赛道+{filled_sec}，仍缺市值 {left_m} 仍缺赛道 {left_s}，SA缓存 {len(cached)}")


if __name__ == "__main__":
    main()
