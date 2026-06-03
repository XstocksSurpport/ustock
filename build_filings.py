#!/usr/bin/env python3
"""批量预拉 SEC 财报披露 → cache/filings + public/filings。"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache" / "live_market.json"
FILINGS_DIR = ROOT / "cache" / "filings"
PUBLIC_DIR = ROOT / "us-narrative-market" / "public" / "filings"
INDEX_FILE = PUBLIC_DIR / "index.json"


def sync_public_from_cache() -> int:
    from stock_filings import publish_filings_public

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    tickers: list[str] = []
    n = 0
    if not FILINGS_DIR.exists():
        return 0
    for path in FILINGS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not data.get("filings"):
            continue
        publish_filings_public(data)
        tk = str(data.get("ticker") or path.stem).upper()
        tickers.append(tk)
        n += 1
    INDEX_FILE.write_text(
        json.dumps(
            {
                "tickers": sorted(set(tickers)),
                "count": len(tickers),
                "updated": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return n


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=0, help="0=全部")
    p.add_argument("--delay", type=float, default=0.12)
    p.add_argument("--skip-cached", action="store_true", default=True)
    p.add_argument("--sync-only", action="store_true", help="仅同步 cache→public")
    args = p.parse_args()

    if args.sync_only:
        n = sync_public_from_cache()
        print(f"已同步 {n} 只股票到 public/filings/")
        return

    from stock_filings import fetch_sec_filings, load_filings_cached, save_filings_cache

    if not CACHE.exists():
        print("缺少 cache/live_market.json")
        return
    payload = json.loads(CACHE.read_text(encoding="utf-8"))
    tickers = [s["ticker"] for s in payload.get("stocks", []) if s.get("ticker")]
    if args.limit > 0:
        tickers = tickers[: args.limit]

    ok = skip = fail = 0
    for i, tk in enumerate(tickers):
        if args.skip_cached and load_filings_cached(tk):
            skip += 1
            continue
        data = fetch_sec_filings(tk)
        if data.get("filings"):
            save_filings_cache(data)
            ok += 1
        else:
            fail += 1
        if (i + 1) % 50 == 0:
            print(f"进度 {i + 1}/{len(tickers)} 新增 {ok} 跳过 {skip} 无数据 {fail}", flush=True)
        time.sleep(args.delay)

    synced = sync_public_from_cache()
    print(f"完成：新增 {ok}，跳过缓存 {skip}，无 SEC 记录 {fail}，public 共 {synced} 只")


if __name__ == "__main__":
    main()
