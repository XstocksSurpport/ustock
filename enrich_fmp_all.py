#!/usr/bin/env python3
"""
用 FMP stable/profile 补全全部股票的市值与真实行业赛道（逐只拉取，写入缓存）。
可断点续跑。完成后自动合并到 live_market.json 与 public/stocks.json。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    FMP_CACHE_FILE,
    FMP_PROFILE,
    PUBLIC_SNAPSHOT,
    build_payload,
    load_dotenv,
    load_fmp_cache,
    parse_fmp_profile,
    save_cache,
    save_fmp_cache,
)

DELAY = float(__import__("os").environ.get("FMP_FETCH_DELAY", "0.55"))
BATCH_SAVE = 25


def load_tickers() -> list[str]:
    data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    return [s["ticker"] for s in data.get("stocks", [])]


def main() -> None:
    load_dotenv()
    import os

    key = os.environ.get("FMP_API_KEY", "").strip()
    if not key:
        print("缺少 FMP_API_KEY（.env）")
        sys.exit(1)

    tickers = load_tickers()
    cache = load_fmp_cache()
    pending = [t for t in tickers if t not in cache or not cache[t].get("marketCap")]
    print(f"待补全 {len(pending)} / {len(tickers)}（已缓存 {len(cache)}）")

    client = httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=25.0)
    done = 0
    for i, t in enumerate(pending):
        for attempt in range(4):
            try:
                r = client.get(
                    FMP_PROFILE,
                    params={"symbol": t, "apikey": key},
                )
                if r.status_code == 429:
                    wait = 30 * (attempt + 1)
                    print(f"限速，等待 {wait}s …")
                    time.sleep(wait)
                    continue
                if r.status_code != 200:
                    break
                rows = r.json()
                if rows:
                    cache[t] = parse_fmp_profile(rows[0])
                    done += 1
                break
            except Exception as e:
                print(f"错误 {t}: {e}")
                time.sleep(2)
        if (i + 1) % BATCH_SAVE == 0:
            save_fmp_cache(cache)
            print(f"  已保存进度 {i+1}/{len(pending)}，成功 {done}")
        time.sleep(DELAY)

    save_fmp_cache(cache)
    print(f"FMP 缓存共 {len(cache)} 只，本轮新增 {done}")

    print("正在合并行情并写入快照…")
    payload = build_payload()
    save_cache(payload)
    print(f"完成：{payload['meta']['count']} 只，有市值 {sum(1 for s in payload['stocks'] if s['marketCap'])}，有赛道 {sum(1 for s in payload['stocks'] if s['sectors'])}")


if __name__ == "__main__":
    main()
