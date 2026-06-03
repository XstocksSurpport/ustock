import json
import urllib.error
import urllib.request

BASE = "https://www.binance.com/bapi/stock/v1"

PATHS = [
    "/public/market/us-stock/symbol/page/list",
    "/public/market/us-stock/symbol/list",
    "/public/market/us-stock/list",
    "/public/market/us-stock/page/list",
    "/public/market/us-stock/symbol/page",
    "/public/market/us-stock/symbol/page/query",
    "/public/market/us-stock/symbol/page/query/list",
    "/public/market/us-stock/symbol/all",
    "/public/market/us-stock/symbol/all/list",
    "/public/market/stock/symbol/page/list",
    "/public/market/stock/symbol/list",
    "/friendly/market/us-stock/symbol/page/list",
    "/public/market/us-stock/quote/page/list",
    "/public/market/us-stock/ticker/page/list",
    "/public/market/us-stock/rank/list",
]

BODIES = [
    {},
    {"page": 1, "pageSize": 100},
    {"pageNo": 1, "pageSize": 100},
    {"pageIndex": 1, "rows": 100},
    {"market": "US", "page": 1, "pageSize": 100},
    {"marketType": "US_STOCK", "pageNo": 1, "pageSize": 100},
    {"productType": "STOCK", "page": 1, "rows": 100},
    {"sort": "symbol", "order": "asc", "page": 1, "pageSize": 100},
    {"firstLetter": "A", "pageSize": 100},
]

HEADER_SETS = [
    {
        "clienttype": "ios",
        "lang": "zh-TW",
        "language": "zh-TW",
        "accept-language": "zh-TW,zh-Hant;q=0.9",
        "bnc-location": "TW",
        "Content-Type": "application/json",
        "User-Agent": "Binance/2.89.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) zh-Hant-TW",
        "Referer": "https://www.binance.com/zh-TC/markets/tradfi",
        "Origin": "https://www.binance.com",
    },
    {
        "clienttype": "web",
        "lang": "zh-TW",
        "language": "zh-TW",
        "accept-language": "zh-TW",
        "bnc-location": "TW",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.binance.com/zh-TC/markets/tradfi",
        "Origin": "https://www.binance.com",
    },
    {
        "clienttype": "android",
        "lang": "zh-TW",
        "language": "zh-TW",
        "bnc-location": "TW",
        "Content-Type": "application/json",
        "User-Agent": "Binance/2.89.0 (Android 14; zh-Hant-TW)",
    },
]


def try_call(path, body, headers, method):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None and method == "POST" else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


for path in PATHS:
    for hi, h in enumerate(HEADER_SETS):
        for method in ("GET", "POST"):
            for body in ([None] if method == "GET" else BODIES[:4]):
                code, raw = try_call(path, body, h, method)
                if code == 200 and raw:
                    txt = raw.decode("utf-8", "ignore")
                    print(f"200 {method} {path} h={hi} body={body} len={len(txt)}")
                    print(txt[:300])
                elif code not in (404, 405):
                    print(f"{code} {method} {path} h={hi}")
