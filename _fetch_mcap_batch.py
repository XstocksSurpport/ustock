import httpx
import re
import json
from live_market_server import yahoo_symbol

TICKERS = [
    "AEAQ", "AEAQW", "AEFC", "AGD", "AIIA", "AIIR", "ALDF", "ALDFU", "ALDFW",
    "ALFUU", "ALIS", "ALISR", "ALOV", "ALOVU", "ALOVW", "ALUB", "AMAN",
    "ANSC", "ANSCU", "ANSCW", "AOD", "AOMD", "AOMN",
]

def yahoo_mcap(t):
    sym = yahoo_symbol(t)
    r = httpx.get(
        f"https://query2.finance.yahoo.com/v8/finance/chart/{sym}",
        params={"range": "1d", "interval": "1d"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15,
    )
    if r.status_code != 200:
        return None
    meta = r.json()["chart"]["result"][0]["meta"]
    return {
        "mcap": meta.get("marketCap"),
        "price": meta.get("regularMarketPrice"),
        "name": meta.get("longName") or meta.get("shortName"),
    }

def sa_mcap(t):
    r = httpx.get(
        f"https://stockanalysis.com/stocks/{t.lower().replace('.', '-')}/",
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    if r.status_code != 200:
        return None
    m = re.search(r"Market Cap</td><td[^>]*>([^<]+)</td>", r.text)
    if not m:
        return None
    raw = m.group(1).strip().replace(",", "")
    mult = 1.0
    if raw.endswith("T"):
        mult = 1e12
        raw = raw[:-1]
    elif raw.endswith("B"):
        mult = 1e9
        raw = raw[:-1]
    elif raw.endswith("M"):
        mult = 1e6
        raw = raw[:-1]
    try:
        return float(raw) * mult
    except ValueError:
        return None

for t in TICKERS:
    y = yahoo_mcap(t)
    s = sa_mcap(t)
    print(t, "yahoo", y, "sa", s)
