#!/usr/bin/env python3
"""封闭基金/特殊标的：CEFConnect 流通股 × 现价 = 市值（真实数据）。"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from live_market_server import (  # noqa: E402
    CACHE_FILE,
    MCAP_SUPPLEMENT_FILE,
    apply_static_enrichment,
    recompute_payload_aggregates,
    save_cache,
)

SHARES_RE = re.compile(
    r"Shares Outstanding:</td><td[^>]*>([\d,]+)</td>",
    re.I,
)
NET_ASSETS_RE = re.compile(
    r"Total Net Assets:</td><td[^>]*>\$?([\d,]+(?:\.\d+)?)\s*([BM])?</td>",
    re.I,
)


def parse_num(raw: str) -> float:
    return float(raw.replace(",", ""))


def fetch_cefconnect(client: httpx.Client, ticker: str) -> dict | None:
    r = client.get(
        f"https://www.cefconnect.com/fund/{ticker}",
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=25.0,
    )
    if r.status_code != 200:
        return None
    row: dict = {}
    sm = SHARES_RE.search(r.text)
    if sm:
        row["sharesOutstanding"] = parse_num(sm.group(1))
    na = NET_ASSETS_RE.search(r.text)
    if na:
        val = parse_num(na.group(1))
        suf = (na.group(2) or "").upper()
        mult = {"B": 1e9, "M": 1e6}.get(suf, 1.0)
        row["netAssets"] = val * mult
    return row or None


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    by = {s["ticker"]: s for s in payload["stocks"]}
    missing = [t for t, s in by.items() if not float(s.get("marketCap") or 0)]
    if not missing:
        print("无缺失市值标的")
        return

    supplement: dict[str, dict] = {}
    if MCAP_SUPPLEMENT_FILE.exists():
        supplement = json.loads(MCAP_SUPPLEMENT_FILE.read_text(encoding="utf-8"))

    print(f"CEFConnect 补市值 {len(missing)} 只…")
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True) as client:
        for t in missing:
            cef = fetch_cefconnect(client, t)
            if not cef:
                print(f"  {t} 无数据")
                time.sleep(0.6)
                continue
            price = float(by[t].get("price") or 0)
            mcap = 0.0
            if cef.get("sharesOutstanding") and price > 0:
                mcap = cef["sharesOutstanding"] * price
            elif cef.get("netAssets"):
                mcap = cef["netAssets"]
            if mcap > 0:
                supplement[t] = {
                    **supplement.get(t, {}),
                    "marketCap": mcap,
                    "source": "CEFConnect",
                }
                print(f"  {t} mcap={mcap:,.0f} (price={price}, shares={cef.get('sharesOutstanding')})")
            time.sleep(0.6)

    MCAP_SUPPLEMENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    MCAP_SUPPLEMENT_FILE.write_text(
        json.dumps(supplement, ensure_ascii=False), encoding="utf-8"
    )

    quotes = {
        s["ticker"]: {
            "price": s["price"],
            "change24h": s["change24h"],
            "marketCap": s.get("marketCap") or 0,
            "sectors": s.get("sectors") or [],
            "name": s.get("name"),
        }
        for s in payload["stocks"]
    }
    apply_static_enrichment(quotes, list(quotes.keys()))
    for s in payload["stocks"]:
        q = quotes[s["ticker"]]
        s["marketCap"] = float(q.get("marketCap") or 0)
        s["sectors"] = q.get("sectors") or []

    recompute_payload_aggregates(payload)
    save_cache(payload)
    left = sum(1 for s in payload["stocks"] if not float(s.get("marketCap") or 0))
    print(f"仍缺市值 {left}")


if __name__ == "__main__":
    main()
