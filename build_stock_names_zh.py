#!/usr/bin/env python3
"""从腾讯财经批量拉取美股中文简称，写入 cache/stock_names_zh.json"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
TICKERS_FILE = ROOT / "us_full_tickers.txt"
OUT = ROOT / "cache" / "stock_names_zh.json"
PUBLIC_OUT = ROOT / "us-narrative-market" / "public" / "stock_names_zh.json"
BATCH = 60


def tencent_symbol(ticker: str) -> str:
    return "us" + ticker.upper().replace(".", "-")


def parse_line(line: str) -> tuple[str, str] | None:
    m = re.match(r'v_(us[\w-]+)="(\d+)~([^~]+)~', line.strip())
    if not m:
        return None
    sym = m.group(1)[2:].upper().replace("-", ".")
    name = m.group(3).strip()
    if not name or name == sym:
        return None
    return sym, name


def fetch_batch(client: httpx.Client, tickers: list[str]) -> dict[str, str]:
    q = ",".join(tencent_symbol(t) for t in tickers)
    r = client.get(f"https://qt.gtimg.cn/q={q}")
    text = r.content.decode("gbk", errors="replace")
    out: dict[str, str] = {}
    for line in text.split(";"):
        parsed = parse_line(line)
        if parsed:
            out[parsed[0]] = parsed[1]
    return out


def main() -> None:
    tickers = [
        t.strip().upper()
        for t in TICKERS_FILE.read_text(encoding="utf-8").splitlines()
        if t.strip()
    ]
    names: dict[str, str] = {}
    with httpx.Client(trust_env=False, timeout=30.0) as client:
        for i in range(0, len(tickers), BATCH):
            batch = tickers[i : i + BATCH]
            try:
                names.update(fetch_batch(client, batch))
            except Exception as e:
                print(f"batch {i // BATCH + 1} failed: {e}", flush=True)
            time.sleep(0.15)
            if (i // BATCH + 1) % 20 == 0:
                print(f"{len(names)} names...", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(names, ensure_ascii=False, indent=0)
    OUT.write_text(raw, encoding="utf-8")
    PUBLIC_OUT.write_text(raw, encoding="utf-8")
    print(f"done: {len(names)} / {len(tickers)} -> {OUT}")


if __name__ == "__main__":
    main()
