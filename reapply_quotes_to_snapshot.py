#!/usr/bin/env python3
"""把 stock_quotes.json 合并进 live_market.json 与 public/stocks.json"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUOTES = ROOT / "cache" / "stock_quotes.json"
CACHE = ROOT / "cache" / "live_market.json"
PUBLIC = ROOT / "us-narrative-market" / "public" / "stocks.json"


def merge(payload: dict, quotes: dict) -> None:
    for s in payload.get("stocks", []):
        t = s.get("ticker")
        q = quotes.get(t)
        if not q:
            continue
        for k in ("pe", "eps", "beta", "exchange", "volume", "turnover", "high52", "low52"):
            if q.get(k) is not None and q.get(k) != 0:
                s[k] = q[k]
        if not s.get("turnover") and s.get("price") and s.get("volume"):
            s["turnover"] = s["price"] * s["volume"]


def main() -> None:
    if not QUOTES.exists():
        print("missing", QUOTES)
        return
    quotes = json.loads(QUOTES.read_text(encoding="utf-8"))
    payload = json.loads(CACHE.read_text(encoding="utf-8"))
    merge(payload, quotes)
    raw = json.dumps(payload, ensure_ascii=False)
    CACHE.write_text(raw, encoding="utf-8")
    PUBLIC.write_text(raw, encoding="utf-8")
    hit = sum(1 for s in payload["stocks"] if s.get("pe") is not None)
    print(f"merged {len(quotes)} quotes, {hit} stocks with PE")


if __name__ == "__main__":
    main()
