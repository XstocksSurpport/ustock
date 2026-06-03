#!/usr/bin/env python3
"""
抓取币安 App「市场 → 传统金融 → 股票 → 美股」全量列表（约 7000+），按英文字母排序导出。

主接口（App 未正式发布，需繁体中文语言头，部分地区/网络可能还需登录 Cookie）：
  POST https://www.binance.com/bapi/stock/v1/public/market/us-stock/symbol/page/list

备用接口（代币化证券，约 270 只，无需 Cookie）：
  GET  https://www.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/rwa/stock/detail/list/ai
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any

US_STOCK_PAGE_LIST_URL = (
    "https://www.binance.com/bapi/stock/v1/public/market/us-stock/symbol/page/list"
)
RWA_STOCK_LIST_URL = (
    "https://www.binance.com/bapi/defi/v1/public/wallet-direct/"
    "buw/wallet/market/token/rwa/stock/detail/list/ai"
)
UNIFIED_RANK_URL = (
    "https://web3.binance.com/bapi/defi/v1/public/wallet-direct/"
    "buw/wallet/market/token/pulse/unified/rank/list/ai"
)
FAPI_EXCHANGE_INFO_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"

# 繁体中文（台湾）— 与 App「未正式发布」的美股行情列表一致
LANG_ZH_TW = "zh-TW"


@dataclass
class StockRecord:
    ticker: str
    symbol: str | None = None
    name: str | None = None
    price: str | None = None
    change_pct_24h: str | None = None
    volume_24h: str | None = None
    chain_id: str | None = None
    contract_address: str | None = None
    source: str = "us_stock_market"


def build_headers(lang: str, cookie: str | None = None) -> dict[str, str]:
    headers = {
        "clienttype": "ios",
        "lang": lang,
        "language": lang,
        "accept-language": f"{lang},zh-Hant;q=0.9,en;q=0.8" if lang == LANG_ZH_TW else lang,
        "bnc-location": "TW" if lang == LANG_ZH_TW else "CN",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": (
            "Binance/2.89.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) zh-Hant-TW"
            if lang == LANG_ZH_TW
            else "binance-us-stock-fetcher/1.0"
        ),
        "Referer": "https://www.binance.com/zh-TC/markets/tradfi",
        "Origin": "https://www.binance.com",
    }
    if cookie:
        headers["Cookie"] = cookie.strip()
    return headers


def http_get_json(url: str, headers: dict[str, str]) -> Any:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    return _parse_response(raw, url)


def http_post_json(url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    return _parse_response(raw, url)


def _parse_response(raw: bytes, url: str) -> Any:
    text = raw.decode("utf-8", errors="replace").strip()
    if text.startswith("<"):
        raise RuntimeError(
            f"接口返回 HTML（多为 WAF 403），请在本机 App 抓包后使用 --cookie-file 传入登录 Cookie。\n"
            f"URL: {url}\n预览: {text[:200]}"
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"非 JSON 响应: {url}\n预览: {text[:300]}") from e


def ensure_success(payload: dict[str, Any], context: str) -> Any:
    if payload.get("code") not in ("000000", 0, None) and payload.get("success") is not True:
        raise RuntimeError(f"{context} 失败: {payload.get('message') or payload}")
    return payload.get("data", payload)


def _first(item: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in item and item[k] is not None and item[k] != "":
            return item[k]
    return None


def parse_stock_item(item: dict[str, Any]) -> StockRecord | None:
    if not isinstance(item, dict):
        return None
    ticker = _first(item, "ticker", "symbol", "code", "stockCode", "s", "stockSymbol")
    if not ticker:
        return None
    ticker = str(ticker).strip().upper()
    if ticker.endswith("USDT") or ticker.endswith("ON"):
        return None
    return StockRecord(
        ticker=ticker,
        symbol=str(_first(item, "symbol", "stockSymbol") or ticker),
        name=_first(item, "name", "companyName", "stockName"),
        price=str(_first(item, "price", "lastPrice", "close", "last")) if _first(item, "price", "lastPrice", "close", "last") is not None else None,
        change_pct_24h=str(_first(item, "changePercent", "priceChangePercent", "change24h", "percentChange24h", "change")) if _first(item, "changePercent", "priceChangePercent", "change24h", "percentChange24h", "change") is not None else None,
        volume_24h=str(_first(item, "volume24h", "volume", "quoteVolume", "turnover")) if _first(item, "volume24h", "volume", "quoteVolume", "turnover") is not None else None,
        source="us_stock_market",
    )


def extract_page_items(data: Any) -> tuple[list[dict[str, Any]], int | None]:
    """从分页响应中取出列表与 total。"""
    if isinstance(data, list):
        return data, len(data)
    if not isinstance(data, dict):
        return [], None
    total = _first(data, "total", "totalCount", "count", "totalNum")
    if total is not None:
        total = int(total)
    for key in ("list", "rows", "records", "symbols", "items", "data", "content"):
        val = data.get(key)
        if isinstance(val, list):
            return val, total
    return [], total


def fetch_us_stock_market(
    headers: dict[str, str],
    page_size: int = 500,
    max_pages: int = 50,
) -> list[StockRecord]:
    """分页拉取美股全市场列表（App 传统金融-美股）。"""
    body_templates = [
        {"pageNo": 1, "pageSize": page_size, "sortField": "symbol", "sortOrder": "asc"},
        {"pageIndex": 1, "pageSize": page_size, "sort": "symbol", "order": "asc"},
        {"page": 1, "size": page_size, "sort": "symbol", "order": "asc"},
    ]

    last_error: Exception | None = None
    for template in body_templates:
        try:
            return _fetch_pages_with_body(headers, template, page_size, max_pages)
        except Exception as e:
            last_error = e
            continue
    raise RuntimeError(f"美股分页接口全部失败: {last_error}")


def _fetch_pages_with_body(
    headers: dict[str, str],
    template: dict[str, Any],
    page_size: int,
    max_pages: int,
) -> list[StockRecord]:
    by_ticker: dict[str, StockRecord] = {}
    page = 1
    total_expected: int | None = None

    while page <= max_pages:
        body = dict(template)
        if "pageNo" in body:
            body["pageNo"] = page
        elif "pageIndex" in body:
            body["pageIndex"] = page
        else:
            body["page"] = page

        payload = http_post_json(US_STOCK_PAGE_LIST_URL, body, headers)
        data = ensure_success(payload, "美股分页列表")
        items, total = extract_page_items(data)
        if total_expected is None and total is not None:
            total_expected = total

        if not items:
            break

        for item in items:
            if not isinstance(item, dict):
                continue
            rec = parse_stock_item(item)
            if rec:
                by_ticker[rec.ticker] = rec

        print(f"  已拉取第 {page} 页，累计 {len(by_ticker)} 只…", flush=True)

        if total_expected is not None and len(by_ticker) >= total_expected:
            break
        if len(items) < page_size:
            break
        page += 1

    if not by_ticker:
        raise RuntimeError(
            "未解析到任何股票；请确认 lang=zh-TW 且提供 --cookie-file（从 App 抓包复制 Cookie）"
        )
    return sorted(by_ticker.values(), key=lambda r: r.ticker)


def fetch_rwa_stocks(headers: dict[str, str], ondo_only: bool = True) -> list[StockRecord]:
    url = RWA_STOCK_LIST_URL + ("?type=1" if ondo_only else "")
    data = ensure_success(http_get_json(url, headers), "RWA 股票列表")
    if not isinstance(data, list):
        raise RuntimeError("RWA 返回格式异常")

    by_ticker: dict[str, StockRecord] = {}
    for item in data:
        ticker = (item.get("ticker") or "").strip().upper()
        if not ticker:
            continue
        rec = StockRecord(
            ticker=ticker,
            symbol=item.get("symbol"),
            chain_id=str(item.get("chainId")) if item.get("chainId") is not None else None,
            contract_address=item.get("contractAddress"),
            source="rwa",
        )
        if ticker not in by_ticker:
            by_ticker[ticker] = rec
    return sorted(by_ticker.values(), key=lambda r: r.ticker)


def fetch_tradfi_equity_perps() -> list[StockRecord]:
    headers = {"Content-Type": "application/json"}
    raw = http_get_json(FAPI_EXCHANGE_INFO_URL, headers)
    symbols = raw.get("symbols") or []
    commodity_like = {"XAU", "XAG", "XPT", "XPD", "CL", "BZ", "NATGAS", "COPPER"}
    records: list[StockRecord] = []
    for s in symbols:
        if s.get("contractType") != "TRADIFI_PERPETUAL":
            continue
        sub = s.get("underlyingSubType") or []
        if "TradFi" not in sub:
            continue
        base = (s.get("baseAsset") or "").upper()
        if base in commodity_like or "Pre-IPO" in sub:
            continue
        records.append(
            StockRecord(ticker=base, symbol=s.get("symbol"), source="fapi_tradfi_perp")
        )
    return sorted(records, key=lambda r: r.ticker)


def load_cookie(cookie: str | None, cookie_file: str | None) -> str | None:
    if cookie:
        return cookie
    if cookie_file:
        with open(cookie_file, encoding="utf-8") as f:
            return f.read().strip()
    env = os.environ.get("BINANCE_COOKIE")
    return env.strip() if env else None


def export_json(path: str, rows: list[StockRecord]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in rows], f, ensure_ascii=False, indent=2)


def export_csv(path: str, rows: list[StockRecord]) -> None:
    fields = [
        "ticker",
        "symbol",
        "name",
        "price",
        "change_pct_24h",
        "volume_24h",
        "chain_id",
        "contract_address",
        "source",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: getattr(r, k) for k in fields})


def export_tickers_txt(path: str, rows: list[StockRecord]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(r.ticker for r in rows))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="抓取币安传统金融-美股全量列表（默认繁体中文 + 字母序）"
    )
    parser.add_argument(
        "--source",
        choices=("stock", "rwa", "perp", "both"),
        default="stock",
        help="stock=App美股全市场(默认); rwa=代币化证券; perp=TradFi合约; both=rwa+perp",
    )
    parser.add_argument(
        "--lang",
        default=LANG_ZH_TW,
        help="请求语言，默认 zh-TW（繁体，解锁未发布美股列表）",
    )
    parser.add_argument("--cookie", help="Binance 登录 Cookie 字符串")
    parser.add_argument("--cookie-file", help="保存 Cookie 的文本文件路径")
    parser.add_argument("--page-size", type=int, default=500, help="分页大小")
    parser.add_argument("--all-platforms", action="store_true", help="RWA 不限定 Ondo")
    parser.add_argument("-o", "--output", default="us_stocks_all", help="输出文件前缀")
    args = parser.parse_args()

    cookie = load_cookie(args.cookie, args.cookie_file)
    headers = build_headers(args.lang, cookie)

    try:
        if args.source == "stock":
            print(f"正在请求美股全量列表（lang={args.lang}）…")
            stocks = fetch_us_stock_market(headers, page_size=args.page_size)
        elif args.source == "rwa":
            stocks = fetch_rwa_stocks(headers, ondo_only=not args.all_platforms)
        elif args.source == "perp":
            stocks = fetch_tradfi_equity_perps()
        else:
            rwa = fetch_rwa_stocks(headers, ondo_only=not args.all_platforms)
            perp = fetch_tradfi_equity_perps()
            merged = {r.ticker: r for r in rwa}
            for r in perp:
                if r.ticker not in merged:
                    merged[r.ticker] = r
            stocks = sorted(merged.values(), key=lambda x: x.ticker)

    except urllib.error.URLError as e:
        print(f"网络请求失败: {e}", file=sys.stderr)
        return 1
    except RuntimeError as e:
        print(f"错误: {e}", file=sys.stderr)
        print(
            "\n提示: 若出现 WAF 403，请在手机/模拟器打开「市场-传统金融-美股」，"
            "用 Charles/mitmproxy 抓取 us-stock/symbol/page/list 请求的 Cookie，"
            "保存到 cookie.txt 后运行:\n"
            "  python fetch_binance_us_stocks.py --cookie-file cookie.txt\n",
            file=sys.stderr,
        )
        return 1

    prefix = args.output
    export_json(f"{prefix}.json", stocks)
    export_csv(f"{prefix}.csv", stocks)
    export_tickers_txt(f"{prefix}_tickers.txt", stocks)

    print(f"\n共 {len(stocks)} 只股票（已按 ticker 字母序排序）")
    print(f"已保存: {prefix}.json")
    print(f"已保存: {prefix}.csv")
    print(f"已保存: {prefix}_tickers.txt")
    if stocks:
        print(f"首只: {stocks[0].ticker}  末只: {stocks[-1].ticker}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
