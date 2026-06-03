import json
import urllib.error
import urllib.request

HEADERS_ZH_TW = {
    "clienttype": "ios",
    "lang": "zh-TW",
    "language": "zh-TW",
    "accept-language": "zh-TW,zh-Hant;q=0.9,en;q=0.8",
    "bnc-location": "TW",
    "Content-Type": "application/json",
    "User-Agent": "Binance/2.89.0 CFNetwork (iPhone; iOS 17.0; zh-Hant-TW)",
    "Accept": "application/json",
}


def call(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers=HEADERS_ZH_TW, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def count_items(txt):
    try:
        d = json.loads(txt)
    except json.JSONDecodeError:
        return 0, "not_json"
    data = d.get("data")
    if isinstance(data, list):
        return len(data), "list"
    if isinstance(data, dict):
        for k in ("total", "totalCount", "count", "records"):
            if k in data:
                return data[k], f"dict.{k}"
        for k in ("list", "rows", "symbols", "items", "records"):
            if k in data and isinstance(data[k], list):
                return len(data[k]), f"dict.{k}"
    return 0, "unknown"


base = "https://www.binance.com/bapi"
posts = [
    ("/stock/v1/public/market/symbol/list", {}),
    ("/stock/v1/public/market/stock/list", {"market": "US"}),
    ("/stock/v1/public/market/stock/symbol/list", {"marketType": "US"}),
    ("/stock/v1/public/market/product/list", {"productType": "STOCK", "market": "US"}),
    ("/stock/v1/public/market/us-stock/list", {}),
    ("/stock/v1/public/market/us-stock/symbol/list", {"page": 1, "pageSize": 100}),
    ("/stock/v1/public/market/us-stock/symbol/page", {"page": 1, "rows": 500}),
    ("/tradfi/v1/public/market/stock/list", {}),
    ("/tradfi/v1/public/market/us-stock/list", {}),
    ("/tradfi/v1/public/market/stock/symbol/list", {"market": "US"}),
    ("/tradfi/v1/public/market/stock/symbol/page", {"pageNo": 1, "pageSize": 200}),
    ("/composite/v1/public/market/tradfi/stock/list", {}),
    ("/composite/v1/public/market/tradfi/stock/symbol/list", {}),
    ("/composite/v1/public/market/tradfi/stock/product/list", {"market": "US"}),
    ("/composite/v1/public/market/tradfi/stock/symbol/page", {"page": 1, "size": 200}),
    ("/composite/v1/public/market/tradfi/stock/quote/list", {"market": "US", "page": 1, "rows": 200}),
    ("/composite/v1/public/market/tradfi/stock/rank/list", {"sortType": "name"}),
    ("/composite/v2/public/market/tradfi/stock/symbol/list", {}),
    ("/composite/v1/public/market/stock-trading/symbol/list", {}),
    ("/composite/v1/public/market/stockTrading/symbol/list", {}),
    ("/nest/v1/public/market/stock/list", {}),
    ("/nest/v1/public/market/symbol/list", {}),
    ("/nest/v1/public/stock/symbol/list", {}),
    ("/broker/v1/public/stock/symbol/list", {}),
    ("/capital/v1/public/stock/market/symbols", {}),
    ("/mbx/v1/public/stock/symbols", {}),
    ("/finance/v1/public/stock/symbol/list", {}),
    ("/composite/v1/public/market/product/get-stock-list", {}),
    ("/composite/v1/public/market/product/stock/list", {"region": "US"}),
]

gets = [
    "/stock/v1/public/market/symbol/list",
    "/tradfi/v1/public/market/stock/symbol/list?market=US",
    "/composite/v1/public/market/tradfi/stock/symbol/list",
    "/composite/v1/public/market/tradfi/stock/symbol/list?market=US&page=1&size=100",
    "/defi/v1/public/wallet-direct/buw/wallet/market/token/rwa/stock/detail/list/ai",
]

print("=== GET ===")
for p in gets:
    url = base + p if p.startswith("/") else p
    st, raw = call("GET", url)
    if st == 200 and raw:
        cnt, kind = count_items(raw)
        preview = raw[:80].decode("utf-8", "replace")
        if cnt and (cnt > 300 or isinstance(cnt, int) and cnt > 300):
            print(f"HIT {p} cnt={cnt} {kind}")
        elif "AACB" in raw.decode("utf-8", "ignore") or "000000" in preview:
            print(f"OK {p} cnt={cnt} {preview}")

print("=== POST ===")
for path, body in posts:
    st, raw = call("POST", base + path, body)
    if st == 200 and raw:
        txt = raw.decode("utf-8", "ignore")
        cnt, kind = count_items(raw)
        if cnt and isinstance(cnt, int) and cnt > 300:
            print(f"HIT {path} cnt={cnt}")
        elif "AACB" in txt or (cnt and cnt != 0):
            print(f"ok {path} cnt={cnt} kind={kind} len={len(txt)}")
