#!/usr/bin/env python3
"""将 NASDAQ / FMP / StockAnalysis 离线缓存重新合并进 live_market.json（无需联网）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    apply_static_enrichment,
    recompute_payload_aggregates,
    save_cache,
)


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    quotes: dict[str, dict] = {}
    for s in payload["stocks"]:
        quotes[s["ticker"]] = {
            "price": s["price"],
            "change24h": s["change24h"],
            "marketCap": s.get("marketCap") or 0,
            "sectors": s.get("sectors") or [],
            "name": s.get("name"),
            "volume": s.get("volume") or 0,
        }
    apply_static_enrichment(quotes, list(quotes.keys()))
    for s in payload["stocks"]:
        q = quotes[s["ticker"]]
        s["marketCap"] = float(q.get("marketCap") or 0)
        s["sectors"] = q.get("sectors") or []
        if q.get("name"):
            s["name"] = q["name"]
    recompute_payload_aggregates(payload)
    save_cache(payload)
    left_m = sum(1 for s in payload["stocks"] if not float(s.get("marketCap") or 0))
    left_s = sum(1 for s in payload["stocks"] if not s.get("sectors"))
    print(f"已合并离线缓存 → 仍缺市值 {left_m}，仍缺赛道 {left_s}")


if __name__ == "__main__":
    main()
