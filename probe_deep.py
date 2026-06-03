import json
import urllib.error
import urllib.request

PATHS = [
    "/composite/v1/public/market/stock-trading/symbols",
    "/composite/v1/public/market/stockTrading/symbols",
    "/composite/v1/public/market/stock-trading/product/list",
    "/composite/v1/public/market/stockTrading/product/list",
    "/composite/v1/public/market/tradfi/stock-trading/list",
    "/composite/v1/public/market/tradfi/stockTrading/symbol/list",
    "/stock/v1/public/market/us-stock/symbol/page/list",
    "/stock/v1/public/market/us-stock/symbol/page/query",
    "/stock/v1/public/market/us-stock/symbol/page/query/list",
    "/stock/v1/public/market/us-stock/symbol/list",
    "/stock/v1/public/market/us-stock/list",
    "/stock/v1/public/market/us-stock/page",
    "/stock/v1/public/market/tradfi/symbol/list",
    "/stock/v1/public/market/tradfi/stock/list",
    "/tradfi/v1/public/market/us-stock/symbol/list",
    "/tradfi/v1/public/market/stock/symbol/list",
    "/composite/v1/public/market/tradfi/stock/symbol/page/list",
    "/composite/v1/public/market/tradfi/stock/symbol/page/query",
    "/composite/v1/public/market/tradfi/stock/symbol/page/query/list",
    "/composite/v1/public/market/tradfi/stock/symbol/page",
    "/composite/v1/public/market/tradfi/stock/page",
    "/composite/v1/public/market/tradfi/stock/page/list",
    "/composite/v1/public/market/tradfi/stock/page/query",
    "/composite/v1/public/market/tradfi/stock/quote/page",
    "/composite/v1/public/market/tradfi/stock/quote/page/list",
    "/composite/v1/public/market/tradfi/stock/market/list",
    "/composite/v1/public/market/tradfi/stock/market/page",
    "/composite/v1/public/market/tradfi/stock/market/symbol/list",
    "/composite/v1/public/market/tradfi/stock/market/symbol/page",
    "/composite/v1/public/market/product/get-multi-sort-list",
    "/composite/v1/public/market/product/get-rank-list",
    "/composite/v1/public/market/product/rank/list",
    "/composite/v1/friendly/market/product/list",
    "/composite/v1/friendly/market/tradfi/stock/list",
    "/composite/v1/friendly/market/tradfi/stock/symbol/list",
    "/composite/v1/public/common/config/get",
    "/composite/v1/public/common/config/app/dynamic-config",
    "/composite/v1/public/cms/article/list/query",
]

BODIES = [
    {},
    {"market": "US", "productType": "STOCK"},
    {"marketType": "US_STOCK", "page": 1, "pageSize": 500},
    {"bizLine": "tradfi", "subBiz": "stock", "market": "US"},
    {"tab": "tradfi", "subTab": "stock", "region": "US"},
    {"assetType": "STOCK", "market": "US", "pageNo": 1, "pageSize": 500},
    {"sortType": "name", "order": "asc", "page": 1, "rows": 500},
    {"rankType": "STOCK_US", "page": 1, "size": 500},
    {"productLine": "STOCK_TRADING", "region": "US"},
    {"type": "US_STOCK"},
]

BASE = "https://www.binance.com/bapi"


def call(method, path, body=None, lang="zh-TW"):
    headers = {
        "clienttype": "ios",
        "lang": lang,
        "language": lang,
        "accept-language": "zh-TW,zh-Hant;q=0.9",
        "bnc-location": "TW",
        "Content-Type": "application/json",
        "User-Agent": "Binance/2.89.0 (iPhone; zh-Hant-TW)",
    }
    url = BASE + path
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return 200, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def analyze(raw):
    if not raw or len(raw) < 50:
        return None
    txt = raw.decode("utf-8", "ignore")
    if "AACB" in txt or '"ticker":"A"' in txt or '"symbol":"A"' in txt:
        return f"MATCH len={len(txt)}"
    try:
        d = json.loads(txt)
    except json.JSONDecodeError:
        return None
    if d.get("code") not in ("000000", 0, None) and d.get("success") is not True:
        return None
    data = d.get("data")
    if isinstance(data, list) and len(data) > 500:
        return f"list={len(data)}"
    if isinstance(data, dict):
        for k in ("total", "totalCount", "count"):
            if k in data and int(data[k] or 0) > 500:
                return f"{k}={data[k]}"
        for k in ("list", "rows", "symbols", "items", "records"):
            if k in data and isinstance(data[k], list) and len(data[k]) > 500:
                return f"{k}={len(data[k])}"
    if len(txt) > 50000:
        return f"big={len(txt)}"
    return None


print("=== GET zh-TW ===")
for path in PATHS:
    code, raw = call("GET", path)
    if code == 200:
        hit = analyze(raw)
        if hit:
            print(path, hit)

print("=== POST zh-TW ===")
for path in PATHS:
    for body in BODIES:
        code, raw = call("POST", path, body)
        if code == 200:
            hit = analyze(raw)
            if hit:
                print(path, body, hit)
                break
