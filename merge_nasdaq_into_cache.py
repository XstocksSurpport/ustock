#!/usr/bin/env python3
"""将 NASDAQ 参考 CSV 的市值/行业合并进现有 cache（秒级，无需重拉 Yahoo）。"""
from __future__ import annotations

import json
import sys

from live_market_server import (
    CACHE_FILE,
    load_nasdaq_reference,
    nasdaq_lookup,
    recompute_payload_aggregates,
    save_cache,
)

def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    nasdaq = load_nasdaq_reference()
    filled_mcap = filled_sec = 0
    for s in payload["stocks"]:
        t = s["ticker"]
        nd = nasdaq_lookup(nasdaq, t)
        if not nd:
            continue
        if not s.get("marketCap") and nd.get("marketCap"):
            s["marketCap"] = nd["marketCap"]
            filled_mcap += 1
        if not s.get("sectors") and nd.get("sectors"):
            s["sectors"] = nd["sectors"]
            filled_sec += 1
    meta = payload["meta"]
    if "NASDAQ" not in meta.get("source", ""):
        meta["source"] = (meta.get("source") or "").strip() + " + NASDAQ"
    recompute_payload_aggregates(payload)
    save_cache(payload)
    print(
        f"合并完成：补市值 {filled_mcap}，补赛道 {filled_sec}；"
        f"仍有缺失 市值={sum(1 for s in payload['stocks'] if not s.get('marketCap'))} "
        f"赛道={sum(1 for s in payload['stocks'] if not s.get('sectors'))}"
    )


if __name__ == "__main__":
    main()
