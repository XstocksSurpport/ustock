#!/usr/bin/env python3
"""补全 stocks 快照中缺失的 24h 成交量/成交额（NASDAQ 批量，秒级）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    PUBLIC_SNAPSHOT,
    load_nasdaq_reference,
    nasdaq_lookup,
    save_cache,
)


def patch_from_nasdaq(stock: dict, nd: dict) -> bool:
    vol = float(nd.get("volume") or 0)
    if vol <= 0:
        return False
    price = float(stock.get("price") or nd.get("price") or 0)
    stock["volume"] = vol
    turnover = float(nd.get("turnover") or 0) or (price * vol if price else 0)
    stock["turnover"] = turnover
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="按市值优先补全数量，0=全部缺失")
    ap.add_argument("--refresh", action="store_true", help="强制刷新 NASDAQ 缓存")
    args = ap.parse_args()

    if args.refresh:
        cache = ROOT / "cache" / "nasdaq_reference.json"
        if cache.exists():
            cache.unlink()

    path = CACHE_FILE if CACHE_FILE.exists() else PUBLIC_SNAPSHOT
    payload = json.loads(path.read_text(encoding="utf-8"))
    stocks = payload.get("stocks", [])
    missing = [
        s for s in stocks
        if float(s.get("price") or 0) > 0 and not float(s.get("volume") or 0)
    ]
    missing.sort(key=lambda s: float(s.get("marketCap") or 0), reverse=True)
    if args.limit:
        missing = missing[: args.limit]

    print(f"backfill volume: {len(missing)} stocks (NASDAQ bulk)", flush=True)
    nasdaq = load_nasdaq_reference()
    print(f"NASDAQ reference: {len(nasdaq)} symbols", flush=True)

    done = 0
    for s in missing:
        nd = nasdaq_lookup(nasdaq, s["ticker"])
        if nd and patch_from_nasdaq(s, nd):
            done += 1

    save_cache(payload)
    hit = sum(1 for s in stocks if float(s.get("turnover") or 0) > 0)
    print(f"done: filled {done}/{len(missing)}, {hit}/{len(stocks)} with turnover", flush=True)


if __name__ == "__main__":
    main()
