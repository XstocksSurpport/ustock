#!/usr/bin/env python3
"""将 bh_us_stocks.json  enrich 为叙事市场站点数据。"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "bh_us_stocks.json"
OUT = ROOT / "us-narrative-market" / "public" / "stocks.json"

SECTORS: list[dict] = [
    {
        "id": "ai",
        "label": "AI",
        "color": "#3861fb",
        "keywords": [
            "artificial intelligence", "machine learning", "neural", "gpu",
            "semiconductor", "nvidia", "inference", "llm", "generative",
            "c3.ai", "palantir", "snowflake", "datadog", "mongodb",
        ],
        "tickers": {
            "NVDA", "MSFT", "GOOGL", "GOOG", "META", "AMD", "AVGO", "TSM",
            "PLTR", "SNOW", "DDOG", "MDB", "AI", "SOUN", "BBAI", "PATH",
            "CRM", "NOW", "ORCL", "ADBE", "INTU", "SHOP", "ANET",
        },
    },
    {
        "id": "optical",
        "label": "光通信",
        "color": "#16c784",
        "keywords": [
            "optical", "photonic", "fiber", "lumentum", "coherent",
            "optoelectronic", "networking equipment", "telecom",
        ],
        "tickers": {"AAOI", "LITE", "COHR", "CIEN", "INFN", "NOK", "CSCO", "ANET"},
    },
    {
        "id": "power",
        "label": "电力",
        "color": "#f59e0b",
        "keywords": [
            "utility", "electric", "power", "grid", "renewable", "solar",
            "wind energy", "battery", "energy storage",
        ],
        "tickers": {"NEE", "DUK", "SO", "D", "AEP", "EXC", "VST", "CEG", "ABAT"},
    },
    {
        "id": "nuclear",
        "label": "核电",
        "color": "#8b5cf6",
        "keywords": ["nuclear", "uranium", "reactor", "smr"],
        "tickers": {
            "CCJ", "UEC", "LEU", "OKLO", "SMR", "CEG", "VST", "NNE", "NUCL",
            "DNN", "UUUU", "URG", "LTBR", "BWXT", "FNUC", "GEV", "ETR",
        },
    },
    {
        "id": "rwa",
        "label": "RWA",
        "color": "#ec4899",
        "keywords": ["tokenized", "real world asset", "blockchain", "digital asset"],
        "tickers": set(),
    },
    {
        "id": "robotics",
        "label": "机器人",
        "color": "#06b6d4",
        "keywords": ["robot", "automation", "industrial", "humanoid", "uav", "drone"],
        "tickers": {"ISRG", "TER", "ROK", "ABB", "SYM", "SERV"},
    },
    {
        "id": "datacenter",
        "label": "数据中心",
        "color": "#64748b",
        "keywords": ["data center", "colocation", "cloud", "server", "cooling"],
        "tickers": {"EQIX", "DLR", "ANET", "SMCI", "DELL", "HPE"},
    },
    {
        "id": "enterprise",
        "label": "企业软件",
        "color": "#0ea5e9",
        "keywords": [
            "software", "saas", "cloud platform", "enterprise", "workflow",
            "servicenow", "salesforce", "workday",
        ],
        "tickers": {"CRM", "NOW", "WDAY", "TEAM", "ZM", "DOCU", "HUBS"},
    },
]

NARRATIVES: list[dict] = [
    {
        "id": "ai-agent",
        "label": "AI 智能体",
        "query": ["agent", "automation", "workflow", "servicenow", "uipath"],
        "tickers": ["NOW", "PATH", "CRM", "MSFT", "PLTR", "AI", "UPST"],
    },
    {
        "id": "ai-infra",
        "label": "AI 基础设施",
        "query": ["gpu", "semiconductor", "data center", "networking"],
        "tickers": ["NVDA", "AMD", "AVGO", "ANET", "SMCI", "DELL"],
    },
    {
        "id": "optical-net",
        "label": "光通信",
        "query": ["optical", "photonic", "fiber", "telecom"],
        "tickers": ["AAOI", "LITE", "COHR", "NOK", "CIEN"],
    },
    {
        "id": "nuclear-theme",
        "label": "核电",
        "query": ["nuclear", "uranium", "utility"],
        "tickers": [
            "CCJ", "CEG", "VST", "OKLO", "UEC", "LEU", "SMR", "NNE", "NUCL",
            "DNN", "UUUU", "URG", "LTBR", "BWXT", "FNUC", "GEV", "ETR",
        ],
    },
    {
        "id": "power-grid",
        "label": "电力电网",
        "query": ["electric", "utility", "grid", "renewable"],
        "tickers": ["NEE", "VST", "CEG", "DUK", "SO"],
    },
]


def parse_mcap(s: str | None) -> float:
    if not s or not isinstance(s, str):
        return 0.0
    s = s.strip().replace(",", "")
    if not s.startswith("$"):
        return 0.0
    s = s[1:].upper()
    mult = 1.0
    if s.endswith("T"):
        mult = 1e12
        s = s[:-1]
    elif s.endswith("B"):
        mult = 1e9
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1]
    elif s.endswith("K"):
        mult = 1e3
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return 0.0


def parse_change(s: str | None) -> float:
    if not s:
        return 0.0
    m = re.search(r"([+-]?\d+\.?\d*)", str(s))
    return float(m.group(1)) if m else 0.0


def parse_price(s: str | None) -> float:
    if not s:
        return 0.0
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return 0.0


def assign_sectors(ticker: str, name: str) -> list[str]:
    text = f"{ticker} {name}".lower()
    found: list[str] = []
    for sec in SECTORS:
        if ticker.upper() in sec["tickers"]:
            found.append(sec["id"])
            continue
        if any(kw in text for kw in sec["keywords"]):
            found.append(sec["id"])
    return found[:4] if found else ["other"]


def main() -> None:
    raw = json.loads(SRC.read_text(encoding="utf-8"))
    stocks: list[dict] = []

    for i, row in enumerate(raw):
        ticker = (row.get("ticker") or "").strip().upper()
        name = (row.get("name") or ticker).strip()
        if not ticker:
            continue
        mcap = parse_mcap(row.get("market_cap"))
        change = parse_change(row.get("change_pct"))
        price = parse_price(row.get("price"))
        sectors = assign_sectors(ticker, name)
        stocks.append({
            "rank": 0,
            "ticker": ticker,
            "name": name,
            "price": price,
            "change24h": change,
            "marketCap": mcap,
            "marketCapLabel": row.get("market_cap") or "",
            "sectors": sectors,
        })

    stocks.sort(key=lambda x: (-x["marketCap"], x["ticker"]))
    for i, s in enumerate(stocks, 1):
        s["rank"] = i

    sector_stats: list[dict] = []
    for sec in SECTORS:
        sid = sec["id"]
        members = [s for s in stocks if sid in s["sectors"]]
        if not members:
            continue
        total_mcap = sum(s["marketCap"] for s in members)
        if total_mcap <= 0:
            avg_change = sum(s["change24h"] for s in members) / len(members)
        else:
            avg_change = sum(s["change24h"] * s["marketCap"] for s in members) / total_mcap
        flow = sum(s["marketCap"] * s["change24h"] / 100 for s in members)
        top = sorted(members, key=lambda x: -x["change24h"])[:5]
        sector_stats.append({
            "id": sid,
            "label": sec["label"],
            "color": sec["color"],
            "count": len(members),
            "avgChange24h": round(avg_change, 2),
            "flow24h": flow,
            "topGainers": [{"ticker": t["ticker"], "change24h": t["change24h"]} for t in top],
        })

    sector_stats.sort(key=lambda x: -x["avgChange24h"])

    total_mcap = sum(s["marketCap"] for s in stocks)
    advancers = sum(1 for s in stocks if s["change24h"] > 0)
    decliners = sum(1 for s in stocks if s["change24h"] < 0)
    avg_change = (
        sum(s["change24h"] * s["marketCap"] for s in stocks if s["marketCap"] > 0)
        / total_mcap
        if total_mcap > 0
        else sum(s["change24h"] for s in stocks) / max(len(stocks), 1)
    )

    narratives_out = []
    for nar in NARRATIVES:
        qset = set(nar["query"])
        tset = {t.upper() for t in nar["tickers"]}
        matched = []
        for s in stocks:
            if s["ticker"] in tset:
                matched.append(s)
                continue
            blob = f"{s['ticker']} {s['name']}".lower()
            if any(q in blob for q in qset):
                matched.append(s)
        matched.sort(key=lambda x: (-x["marketCap"], -x["change24h"]))
        narratives_out.append({
            "id": nar["id"],
            "label": nar["label"],
            "count": len(matched),
            "stocks": matched[:50],
        })

    hot = sorted(stocks, key=lambda x: -abs(x["change24h"]))[:20]
    gainers = sorted(stocks, key=lambda x: -x["change24h"])[:15]
    losers = sorted(stocks, key=lambda x: x["change24h"])[:15]

    payload = {
        "meta": {
            "source": "binance.bh tradfi-Stocks",
            "count": len(stocks),
            "updated": "2026-06-02",
            "totalMarketCap": total_mcap,
            "avgChange24h": round(avg_change, 2),
            "advancers": advancers,
            "decliners": decliners,
            "fearGreed": max(10, min(90, int(50 + avg_change * 5))),
        },
        "sectors": sector_stats,
        "narratives": narratives_out,
        "hot": hot,
        "gainers": gainers,
        "losers": losers,
        "stocks": stocks,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(stocks)} stocks, {len(sector_stats)} sectors -> {OUT}")


if __name__ == "__main__":
    main()
