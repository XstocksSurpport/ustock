import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

key = ""
for line in Path(".env").read_text(encoding="utf-8").splitlines():
    if line.startswith("FMP_API_KEY="):
        key = line.split("=", 1)[1].strip().strip('"')
        break

t = "AAPL"
r = httpx.get(
    "https://financialmodelingprep.com/stable/profile",
    params={"symbol": t, "apikey": key},
    timeout=15,
)
print("fmp", r.status_code)
if r.status_code == 200 and r.json():
    j = r.json()[0]
    print("  price", j.get("price"), "mcap", j.get("marketCap"), "pe", j.get("pe"))

c = httpx.get(
    f"https://query1.finance.yahoo.com/v8/finance/chart/{t}",
    params={"range": "6mo", "interval": "1d"},
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=15,
)
res = c.json()["chart"]["result"][0]
q = res["indicators"]["quote"][0]
print("chart bars", len(res["timestamp"]), "close", q["close"][-1])

n = httpx.get(
    "https://feeds.finance.yahoo.com/rss/2.0/headline",
    params={"s": t},
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=15,
)
print("news", n.status_code)
if n.status_code == 200:
    root = ET.fromstring(n.text)
    ns = {"media": "http://search.yahoo.com/mrss/"}
    for item in root.findall(".//item")[:3]:
        title = item.find("title").text
        link = item.find("link").text
        print(" ", title[:60], link[:50])

tv = httpx.post(
    "https://scanner.tradingview.com/america/scan",
    json={
        "filter": [{"left": "name", "operation": "equal", "right": t}],
        "options": {"lang": "en"},
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": [
            "name",
            "close",
            "change",
            "market_cap_basic",
            "price_earnings_ttm",
            "volume",
        ],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 1],
    },
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=20,
)
print("tv", tv.status_code)
if tv.status_code == 200:
    row = tv.json()["data"][0]["d"]
    print("  tv", row)
