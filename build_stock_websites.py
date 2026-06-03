#!/usr/bin/env python3
"""从 StockAnalysis 抓取公司官网，写入 cache/public/stock_websites.json。"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

ROOT = Path(__file__).resolve().parent
CACHE_FILE = ROOT / "cache" / "live_market.json"
TICKERS_FILE = ROOT / "us_full_tickers.txt"
OUT = ROOT / "cache" / "stock_websites.json"
PUBLIC_OUT = ROOT / "us-narrative-market" / "public" / "stock_websites.json"

WEBSITE_RE = re.compile(
    r'Website</span>[\s\S]{0,400}?href="([^"]+)"',
    re.IGNORECASE,
)


def label_from_url(url: str) -> str:
    try:
        host = urlparse(url).netloc.replace("www.", "")
        return host or "官网"
    except Exception:
        return "官网"


def parse_website(html: str) -> str | None:
    m = WEBSITE_RE.search(html)
    if not m:
        return None
    url = m.group(1).strip()
    if not url.startswith("http"):
        return None
    return url


async def fetch_one(client: httpx.AsyncClient, ticker: str) -> dict | None:
    url = f"https://stockanalysis.com/stocks/{ticker.lower()}/"
    try:
        r = await client.get(url, timeout=20.0)
        if r.status_code != 200:
            return None
        site = parse_website(r.text)
        if not site:
            return None
        return {"website": site, "websiteLabel": label_from_url(site)}
    except Exception:
        return None


async def run_batch(tickers: list[str], workers: int = 10) -> dict[str, dict]:
    out: dict[str, dict] = {}
    sem = asyncio.Semaphore(workers)

    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
    ) as client:

        async def one(t: str) -> None:
            async with sem:
                row = await fetch_one(client, t)
                if row:
                    out[t] = row
                await asyncio.sleep(0.3)

        await asyncio.gather(*[one(t) for t in tickers])

    return out


def load_tickers_by_mcap(limit: int) -> list[str]:
    if CACHE_FILE.exists():
        stocks = json.loads(CACHE_FILE.read_text(encoding="utf-8")).get("stocks", [])
        ranked = sorted(
            stocks,
            key=lambda s: float(s.get("marketCap") or 0),
            reverse=True,
        )
        return [s["ticker"] for s in ranked[:limit] if s.get("ticker")]
    if TICKERS_FILE.exists():
        lines = [t.strip().upper() for t in TICKERS_FILE.read_text().splitlines() if t.strip()]
        return lines[:limit]
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=600, help="按市值优先抓取数量")
    ap.add_argument("--only-missing", action="store_true", help="仅补全尚无官网的标的")
    args = ap.parse_args()

    tickers = load_tickers_by_mcap(args.limit)
    existing: dict[str, dict] = {}
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))

    if args.only_missing:
        tickers = [t for t in tickers if t not in existing]

    print(f"fetch websites: {len(tickers)} tickers")
    if not tickers:
        return

    batch = asyncio.run(run_batch(tickers))
    existing.update(batch)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(existing, ensure_ascii=False, indent=0), encoding="utf-8")
    PUBLIC_OUT.write_text(json.dumps(existing, ensure_ascii=False), encoding="utf-8")
    print(f"saved {len(existing)} websites -> {OUT}")


if __name__ == "__main__":
    main()
