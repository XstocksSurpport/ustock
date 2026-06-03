#!/usr/bin/env python3
"""补最后一批无 GICS 赛道标的：CEFConnect 基金分类 + SEC SIC。"""
from __future__ import annotations

import json
import re
import sys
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

CEF_CATEGORY = re.compile(r"Category:</td>\s*<td[^>]*>([^<]+)</td>", re.I)

# CEFConnect / Morningstar 基金分类 → 叙事赛道
FUND_CATEGORY_TO_THEME: dict[str, list[str]] = {
    "equity-sector equity": ["ai"],
    "fixed income": ["enterprise"],
}

SIC_TO_THEME: dict[int, list[str]] = {
    4911: ["power"],  # Electric Services
    6770: ["enterprise"],  # Blank Checks
    6199: ["enterprise"],  # Finance Services
}


def themes_from_cef_category(raw: str) -> list[str]:
    key = raw.strip().lower()
    for prefix, themes in FUND_CATEGORY_TO_THEME.items():
        if prefix in key:
            return list(themes)
    return []


def fetch_cef_category(client: httpx.Client, ticker: str) -> list[str]:
    r = client.get(
        f"https://www.cefconnect.com/fund/{ticker}",
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=25.0,
    )
    if r.status_code != 200:
        return []
    m = CEF_CATEGORY.search(r.text)
    if not m:
        return []
    return themes_from_cef_category(m.group(1))


def fetch_sec_sic(client: httpx.Client, ticker: str) -> list[str]:
    r = client.get(
        "https://www.sec.gov/files/company_tickers.json",
        headers={"User-Agent": "US-Narrative-Market/1.0"},
        timeout=30.0,
    )
    r.raise_for_status()
    row = next(
        (v for v in r.json().values() if v.get("ticker") == ticker.upper()),
        None,
    )
    if not row:
        return []
    cik = str(row["cik_str"]).zfill(10)
    sub = client.get(
        f"https://data.sec.gov/submissions/CIK{cik}.json",
        headers={"User-Agent": "US-Narrative-Market/1.0"},
        timeout=30.0,
    )
    if sub.status_code != 200:
        return []
    sic = sub.json().get("sic")
    if sic is None:
        return []
    try:
        return list(SIC_TO_THEME.get(int(sic), []))
    except (TypeError, ValueError):
        return []


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    supplement: dict[str, dict] = {}
    if MCAP_SUPPLEMENT_FILE.exists():
        supplement = json.loads(MCAP_SUPPLEMENT_FILE.read_text(encoding="utf-8"))

    missing = [s["ticker"] for s in payload["stocks"] if not s.get("sectors")]
    if not missing:
        print("赛道已全覆盖")
        return

    print(f"特殊赛道补全 {len(missing)} 只: {missing}")
    with httpx.Client(follow_redirects=True) as client:
        for t in missing:
            themes = fetch_cef_category(client, t)
            source = "CEFConnect"
            if not themes:
                themes = fetch_sec_sic(client, t)
                source = "SEC SIC"
            if themes:
                supplement[t] = {**supplement.get(t, {}), "sectors": themes, "sectorSource": source}
                print(f"  {t} {themes} ({source})")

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
        s["sectors"] = q.get("sectors") or []
        s["marketCap"] = float(q.get("marketCap") or 0)

    recompute_payload_aggregates(payload)
    save_cache(payload)
    left_s = sum(1 for s in payload["stocks"] if not s.get("sectors"))
    left_m = sum(1 for s in payload["stocks"] if not float(s.get("marketCap") or 0))
    print(f"仍缺赛道 {left_s}，仍缺市值 {left_m}")


if __name__ == "__main__":
    main()
