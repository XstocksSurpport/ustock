#!/usr/bin/env python3
"""补全指定标的市值（StockAnalysis / CEFConnect / 流通股×现价 / 研究数据）。"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from enrich_cef_mcap import fetch_cefconnect  # noqa: E402
from live_market_server import (  # noqa: E402
    CACHE_FILE,
    MCAP_SUPPLEMENT_FILE,
    apply_static_enrichment,
    recompute_payload_aggregates,
    save_cache,
)

TICKERS = [
    "AEAQ", "AEAQW", "AEFC", "AGD", "AIIA", "AIIR", "ALDF", "ALDFU", "ALDFW",
    "ALFUU", "ALIS", "ALISR", "ALOV", "ALOVU", "ALOVW", "ALUB", "AMAN",
    "ANSC", "ANSCU", "ANSCW", "AOD", "AOMD", "AOMN",
]

RESEARCH_FILE = ROOT / "cache" / "mcap_research_tickers.json"

LABEL_RE = re.compile(
    r">([A-Za-z0-9./ %\-]+)</td><td[^>]*>([^<]+)</td>",
    re.IGNORECASE,
)
MD_ROW_RE = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|",
    re.MULTILINE,
)

MCAP_LABELS = {"market cap", "market capitalization"}
SHARES_LABELS = {
    "outstanding shares",
    "shares outstanding",
    "shares out",
    "float",
}


def parse_money(raw: str) -> float:
    s = (raw or "").strip().replace(",", "").replace("$", "")
    if not s or s in ("—", "-", "N/A", "n/a"):
        return 0.0
    s = re.sub(r"\s*[+\-]?\d+\.?\d*%.*$", "", s).strip()
    mult = 1.0
    if s.endswith("T"):
        mult = 1e12
        s = s[:-1].strip()
    elif s.endswith("B"):
        mult = 1e9
        s = s[:-1].strip()
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1].strip()
    elif s.endswith("K"):
        mult = 1e3
        s = s[:-1].strip()
    try:
        return float(s) * mult
    except ValueError:
        return 0.0


def parse_sa_page(html: str) -> dict:
    fields: dict[str, str] = {}
    for label, val in LABEL_RE.findall(html):
        fields[label.strip().lower()] = val.strip()
    for m in MD_ROW_RE.finditer(html):
        key = m.group(1).strip().lower()
        val = m.group(2).strip()
        if key and val and key not in fields:
            fields[key] = val
    out: dict = {}
    for key in MCAP_LABELS:
        if key in fields:
            out["marketCap"] = parse_money(fields[key])
            break
    for key in SHARES_LABELS:
        if key in fields:
            out["shares"] = parse_money(fields[key])
            break
    return out


def fetch_stockanalysis(client: httpx.Client, ticker: str) -> dict | None:
    sym = ticker.lower().replace(".", "-")
    paths = [
        f"https://stockanalysis.com/stocks/{sym}/",
        f"https://stockanalysis.com/stocks/{sym}/statistics/",
        f"https://stockanalysis.com/quote/otc/{sym}/",
    ]
    merged: dict = {}
    for url in paths:
        try:
            r = client.get(url, timeout=22.0)
            if r.status_code != 200:
                continue
            row = parse_sa_page(r.text)
            if not row:
                continue
            if float(row.get("marketCap") or 0) > 0:
                merged["marketCap"] = row["marketCap"]
            if float(row.get("shares") or 0) > 0:
                merged["shares"] = row["shares"]
            if merged.get("marketCap") and merged.get("shares"):
                break
        except Exception:
            continue
    return merged or None


def load_research() -> dict[str, dict]:
    if not RESEARCH_FILE.exists():
        return {}
    return json.loads(RESEARCH_FILE.read_text(encoding="utf-8"))


def mcap_from_research(ticker: str, price: float, row: dict) -> float:
    if float(row.get("marketCap") or 0) > 0:
        return float(row["marketCap"])
    principal = float(row.get("bondPrincipal") or 0)
    par = float(row.get("bondPar") or 25)
    if principal > 0 and price > 0 and par > 0:
        return principal * (price / par)
    shares = float(row.get("shares") or 0)
    if shares > 0 and price > 0:
        return shares * price
    return 0.0


def resolve_mcap(
    ticker: str,
    price: float,
    sa: dict | None,
    cef: dict | None,
    research: dict | None,
) -> tuple[float, str]:
    if sa and float(sa.get("marketCap") or 0) > 0:
        return float(sa["marketCap"]), "StockAnalysis"
    if cef:
        if cef.get("netAssets") and float(cef["netAssets"]) > 0:
            return float(cef["netAssets"]), "CEFConnect"
        sh = float(cef.get("sharesOutstanding") or 0)
        if sh > 0 and price > 0:
            return sh * price, "CEFConnect"
    if sa and float(sa.get("shares") or 0) > 0 and price > 0:
        return float(sa["shares"]) * price, "StockAnalysis x price"
    if research:
        m = mcap_from_research(ticker, price, research)
        if m > 0:
            src = str(research.get("source") or "research")
            return m, src
    return 0.0, ""


def main() -> None:
    payload = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    by = {s["ticker"]: s for s in payload["stocks"]}
    research_all = load_research()

    supplement: dict[str, dict] = {}
    if MCAP_SUPPLEMENT_FILE.exists():
        supplement = json.loads(MCAP_SUPPLEMENT_FILE.read_text(encoding="utf-8"))

    client = httpx.Client(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=True,
        trust_env=False,
    )
    done = 0
    try:
        for t in TICKERS:
            price = float(by.get(t, {}).get("price") or 0)
            sa = fetch_stockanalysis(client, t)
            time.sleep(0.3)
            cef = fetch_cefconnect(client, t)
            time.sleep(0.25)
            research = research_all.get(t)
            if isinstance(research, dict) and research.get("_comment"):
                research = None
            mcap, source = resolve_mcap(t, price, sa, cef, research)
            if mcap <= 0:
                print(f"  {t}: 未获取到市值 (price={price})", flush=True)
                continue
            entry: dict = {
                **supplement.get(t, {}),
                "marketCap": mcap,
                "source": source,
            }
            if research and research.get("shares"):
                entry["sharesOutstanding"] = research["shares"]
            if research and research.get("bondPrincipal"):
                entry["bondPrincipal"] = research["bondPrincipal"]
                entry["bondPar"] = research.get("bondPar", 25)
            supplement[t] = entry
            done += 1
            src_safe = source.encode("ascii", "replace").decode("ascii")
            print(f"  {t}: ${mcap:,.0f} ({src_safe})", flush=True)
    finally:
        client.close()

    MCAP_SUPPLEMENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    MCAP_SUPPLEMENT_FILE.write_text(
        json.dumps(supplement, ensure_ascii=False, indent=2),
        encoding="utf-8",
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

    recompute_payload_aggregates(payload)
    save_cache(payload)
    print(f"done: patched {done}/{len(TICKERS)}, supplement total {len(supplement)}", flush=True)


if __name__ == "__main__":
    main()
