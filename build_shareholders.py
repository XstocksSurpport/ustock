#!/usr/bin/env python3
"""批量拉取全市场机构持股（Nasdaq 13F）并同步到前端 public/shareholders/。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import CACHE_FILE, load_dotenv  # noqa: E402
from stock_holders import (  # noqa: E402
    enrich_shareholders_batch,
    has_shareholder_data,
    sync_all_shareholders_to_public,
    write_shareholders_index,
)


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="最多处理多少只（0=全部缺失）")
    ap.add_argument("--workers", type=int, default=8, help="并行线程数")
    ap.add_argument("--delay", type=float, default=0.12, help="每只股票请求后间隔（秒）")
    args = ap.parse_args()

    tickers: list[str] = []
    if CACHE_FILE.exists():
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        stocks = sorted(
            data.get("stocks", []),
            key=lambda s: float(s.get("marketCap") or 0),
            reverse=True,
        )
        tickers = [s["ticker"] for s in stocks if s.get("ticker")]

    if args.limit:
        tickers = tickers[: args.limit]

    pending = [t for t in tickers if not has_shareholder_data(t)]
    have = len(tickers) - len(pending)
    print(f"已缓存 {have} / {len(tickers)}，待拉取 {len(pending)} 只（workers={args.workers}）", flush=True)

    def progress(done: int, total: int, ok: int) -> None:
        print(f"  进度 {done}/{total}，本次成功 {ok}", flush=True)

    batch_limit = len(pending) if not args.limit else min(args.limit, len(pending))
    ok = enrich_shareholders_batch(
        tickers,
        limit=batch_limit or 999_999,
        delay=args.delay,
        workers=args.workers,
        on_progress=progress,
    )
    synced = sync_all_shareholders_to_public()
    write_shareholders_index()
    have_after = sum(1 for t in tickers if has_shareholder_data(t))
    print(
        f"完成: 本次新增 {ok}，已同步静态 {synced} 只，"
        f"覆盖率 {have_after}/{len(tickers)} ({have_after * 100 // max(len(tickers), 1)}%)",
        flush=True,
    )


if __name__ == "__main__":
    main()
