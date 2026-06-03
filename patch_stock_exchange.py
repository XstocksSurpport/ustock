#!/usr/bin/env python3
"""为 stocks 快照补全 exchange 字段（无需完整行情刷新）。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    PUBLIC_SNAPSHOT,
    exchange_for_ticker,
    load_exchange_directory,
    save_cache,
)


def main() -> None:
    ex_dir = load_exchange_directory()
    path = CACHE_FILE if CACHE_FILE.exists() else PUBLIC_SNAPSHOT
    payload = json.loads(path.read_text(encoding="utf-8"))
    stocks = payload.get("stocks", [])
    done = 0
    for s in stocks:
        tk = s.get("ticker", "")
        if not tk:
            continue
        ex = exchange_for_ticker(tk, ex_dir, s.get("exchange") or "")
        if s.get("exchange") != ex:
            s["exchange"] = ex
            done += 1
    save_cache(payload)
    print(f"exchange patched: {done}/{len(stocks)} updated, dir size {len(ex_dir)}", flush=True)


if __name__ == "__main__":
    main()
