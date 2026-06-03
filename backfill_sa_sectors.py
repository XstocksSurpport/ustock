#!/usr/bin/env python3
"""仅补赛道标签：StockAnalysis 页面解析 sector（不依赖市值）。"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from enrich_stockanalysis_missing import (  # noqa: E402
    SA_CACHE,
    SA_SECTOR_TO_THEME,
    parse_sector,
)
from live_market_server import (  # noqa: E402
    CACHE_FILE,
    recompute_payload_aggregates,
    save_cache,
    themes_from_nasdaq_industry,
)

SECTOR_RE = re.compile(
    r'Sector</span>[\s\S]{0,400}?class="dothref[^"]*">([^<]+)</a>',
    re.IGNORECASE,
)


async def fetch_sector(client: httpx.AsyncClient, ticker: str) -> list[str]:
    url = f"https://stockanalysis.com/stocks/{ticker.lower()}/"
    try:
        r = await client.get(url, timeout=20.0)
        if r.status_code != 200:
            return []
        return parse_sector(r.text)
    except Exception:
        return []


async def run_async(tickers: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    sem = asyncio.Semaphore(10)

    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
    ) as client:

        async def one(t: str) -> None:
            async with sem:
                sec = await fetch_sector(client, t)
                if sec:
                    out[t] = sec
                await asyncio.sleep(0.25)

        await asyncio.gather(*[one(t) for t in tickers])

    return out


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    cached = json.loads(SA_CACHE.read_text(encoding="utf-8")) if SA_CACHE.exists() else {}
    pending = sorted({s["ticker"] for s in payload["stocks"] if not s.get("sectors")})
    print(f"赛道待补 {len(pending)} 只…")
    if not pending:
        return

    new = asyncio.run(run_async(pending))
    for t, sec in new.items():
        row = cached.get(t) or {}
        row["sectors"] = sec
        cached[t] = row

    SA_CACHE.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")

    filled = 0
    for s in payload["stocks"]:
        row = cached.get(s["ticker"])
        if not s.get("sectors") and row and row.get("sectors"):
            s["sectors"] = row["sectors"]
            filled += 1

    recompute_payload_aggregates(payload)
    save_cache(payload)
    left = sum(1 for s in payload["stocks"] if not s.get("sectors"))
    print(f"赛道+{filled}，仍缺 {left}")


if __name__ == "__main__":
    main()
