#!/usr/bin/env python3
"""一次性重建全量美股行情缓存（NASDAQ + Binance 并集）。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    build_payload,
    load_dotenv,
    load_universe,
    save_cache,
)


def main() -> None:
    load_dotenv()
    os.environ.pop("TEST_LIMIT", None)
    tickers, _ = load_universe()
    print(f"全量股票池 {len(tickers)} 只，开始拉取 Yahoo + 静态 enrich…", flush=True)
    payload = build_payload()
    save_cache(payload)
    meta = payload["meta"]
    stocks = payload["stocks"]
    have = {s["ticker"] for s in stocks}
    for t in ("AAPL", "NVDA", "MSFT", "GOOGL", "TSLA", "META"):
        ok = t in have
        row = next((s for s in stocks if s["ticker"] == t), None)
        print(
            f"  {t}: {'OK' if ok else 'MISSING'}",
            f"price={row['price'] if row else '-'}",
            f"mcap={row['marketCap'] if row else '-'}",
            flush=True,
        )
    print(
        f"完成: {meta['count']}/{meta['universe']} 有效, "
        f"总市值 {meta['totalMarketCap']/1e12:.2f}T, "
        f"更新 {meta['updated']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
