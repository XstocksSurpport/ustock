#!/usr/bin/env python3
"""批量下载真实公司 Logo → us-narrative-market/public/logos/（IEX 优先，FMP 备用）。"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
TICKERS_FILE = ROOT / "us_full_tickers.txt"
if not TICKERS_FILE.exists():
    TICKERS_FILE = ROOT / "bh_us_stocks_tickers.txt"
LOGO_DIR = ROOT / "us-narrative-market" / "public" / "logos"
MANIFEST = ROOT / "cache" / "logo_manifest.json"

MIN_BYTES = 400
CONCURRENCY = 16
DELAY = 0.08

# FMP 对无效 ticker 返回的占位图
PLACEHOLDER_MD5 = {
    "c2bf78147a7a5d85487168ad9a81415a",
}

SOURCES = (
    ("iex", "https://storage.googleapis.com/iex/api/logos/{sym}.png"),
    ("fmp", "https://financialmodelingprep.com/image-stock/{sym}.png"),
    ("parqet", "https://assets.parqet.com/logos/symbol/{sym}?format=png"),
)


def safe_name(ticker: str) -> str:
    return ticker.upper().replace(".", "-")


def is_valid_png(data: bytes) -> bool:
    if len(data) < MIN_BYTES:
        return False
    if data[:4] != b"\x89PNG":
        return False
    md5 = hashlib.md5(data).hexdigest()
    return md5 not in PLACEHOLDER_MD5


async def fetch_logo(
    client: httpx.AsyncClient, ticker: str
) -> tuple[str, bytes, str] | None:
    sym = ticker.upper()
    for source, tpl in SOURCES:
        url = tpl.format(sym=sym)
        try:
            r = await client.get(url, timeout=20.0)
        except Exception:
            continue
        if r.status_code != 200:
            continue
        if is_valid_png(r.content):
            return source, r.content, url
    return None


async def run_async(tickers: list[str]) -> None:
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    pending = [t for t in tickers if not (LOGO_DIR / f"{safe_name(t)}.png").exists()]
    print(f"Logo 待下载 {len(pending)} / {len(tickers)}（已有 {len(tickers) - len(pending)}）", flush=True)

    sem = asyncio.Semaphore(CONCURRENCY)
    ok = fail = 0
    done = 0

    async with httpx.AsyncClient(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
        timeout=httpx.Timeout(20.0, connect=10.0),
    ) as client:

        async def one(t: str) -> None:
            nonlocal ok, fail, done
            async with sem:
                try:
                    row = await asyncio.wait_for(fetch_logo(client, t), timeout=25.0)
                except Exception:
                    row = None
                await asyncio.sleep(DELAY)
            name = safe_name(t)
            if row:
                source, data, url = row
                (LOGO_DIR / f"{name}.png").write_bytes(data)
                manifest[t.upper()] = {
                    "file": f"/logos/{name}.png",
                    "source": source,
                    "url": url,
                    "bytes": len(data),
                }
                ok += 1
            else:
                fail += 1
            done += 1
            if done % 200 == 0:
                MANIFEST.write_text(
                    json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
                )
                print(f"  进度 {done}/{len(pending)} ok={ok} miss={fail}", flush=True)

        await asyncio.gather(*[one(t) for t in pending], return_exceptions=True)

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"完成：成功 {ok}，无 Logo {fail}，manifest {len(manifest)} 条")


def main() -> None:
    tickers = [
        t.strip().upper()
        for t in TICKERS_FILE.read_text(encoding="utf-8").splitlines()
        if t.strip()
    ]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if limit > 0:
        tickers = tickers[:limit]
    asyncio.run(run_async(tickers))


if __name__ == "__main__":
    main()
