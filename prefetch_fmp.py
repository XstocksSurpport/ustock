#!/usr/bin/env python3
"""优先拉取 FMP profile 写入缓存（加速首屏）。"""
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
from live_market_server import FMP_CACHE_FILE, enrich_fmp_profiles, load_dotenv, load_universe

PRIORITY = [
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AMD", "AVGO",
    "AAOI", "NOK", "NOW", "CRM", "PATH", "PLTR", "ANET", "SMCI", "CEG", "VST",
    "NEE", "CCJ", "LITE", "COHR", "INTC", "ORCL", "ADBE", "SNOW", "DDOG",
]

def main() -> None:
    load_dotenv()
    key = os.environ.get("FMP_API_KEY", "").strip()
    if not key:
        print("No FMP_API_KEY")
        return
    tickers, _ = load_universe()
    order = PRIORITY + [t for t in tickers if t not in PRIORITY]
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
        enrich_fmp_profiles(client, key, order, limit=80)
    cache = FMP_CACHE_FILE.read_text(encoding="utf-8")
    print("FMP cache size", cache.count('"price"'))


if __name__ == "__main__":
    main()
