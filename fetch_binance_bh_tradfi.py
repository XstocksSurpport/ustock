#!/usr/bin/env python3
"""
从 https://www.binance.bh/en/markets/tradfi-Stocks 抓取 US Stocks 列表。

页面受 AWS WAF 保护，需用 Playwright 在浏览器中通过挑战后拦截 bapi 请求。
若 API 分页可用则走 API；否则从 DOM 解析表格并翻页（?p=1,2,...）。

用法:
  python fetch_binance_bh_tradfi.py --cookie-file cookie_binance_bh.txt -o bh_us_stocks
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("请先安装: pip install playwright", file=sys.stderr)
    print("然后安装浏览器: python -m playwright install chromium", file=sys.stderr)
    sys.exit(1)

LIST_URL = "https://www.binance.bh/en/markets/tradfi-Stocks"
STOCK_API_HINTS = (
    "us-stock",
    "tradfi",
    "/stock/v1/",
    "symbol/page",
    "symbol/list",
)


@dataclass
class StockRow:
    ticker: str
    name: str | None = None
    price: str | None = None
    change_pct: str | None = None
    market_cap: str | None = None


def parse_cookie_header(header: str, domain: str = ".binance.bh") -> list[dict[str, str]]:
    cookies: list[dict[str, str]] = []
    for part in header.replace("\n", ";").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, _, value = part.partition("=")
        name, value = name.strip(), value.strip()
        if not name:
            continue
        cookies.append({"name": name, "value": value, "domain": domain, "path": "/"})
    return cookies


def load_cookie_text(path: str | None, inline: str | None) -> str:
    if inline:
        return inline.strip()
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    raise ValueError("需要 --cookie 或 --cookie-file")


def _first(d: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        v = d.get(k)
        if v is not None and v != "":
            return v
    return None


def rows_from_api_payload(payload: Any) -> list[StockRow]:
    """解析 bapi 分页 JSON。"""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data", payload)
    items: list[Any] = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for key in ("list", "rows", "records", "symbols", "items", "content"):
            if isinstance(data.get(key), list):
                items = data[key]
                break
    rows: list[StockRow] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        ticker = _first(item, "ticker", "symbol", "code", "stockCode", "stockSymbol")
        if not ticker:
            continue
        ticker = str(ticker).strip().upper()
        if ticker.endswith("USDT") or ticker.endswith("ON"):
            continue
        rows.append(
            StockRow(
                ticker=ticker,
                name=_first(item, "name", "companyName", "stockName"),
                price=str(_first(item, "price", "lastPrice", "close", "last") or ""),
                change_pct=str(
                    _first(
                        item,
                        "changePercent",
                        "priceChangePercent",
                        "percentChange24h",
                        "change",
                    )
                    or ""
                ),
                market_cap=str(_first(item, "marketCap", "market_cap", "mcap") or ""),
            )
        )
    return rows


def merge_rows(target: dict[str, StockRow], new_rows: list[StockRow]) -> None:
    for r in new_rows:
        if r.ticker and r.ticker not in target:
            target[r.ticker] = r


async def fetch_via_browser(
    cookie_header: str,
    lang_path: str = "en",
    max_pages: int = 200,
    headless: bool = True,
) -> tuple[list[StockRow], list[str]]:
    """返回 (股票列表, 捕获到的 API URL 样本)。"""
    by_ticker: dict[str, StockRow] = {}
    captured_urls: list[str] = []
    api_bodies: list[dict[str, Any]] = []

    cookies = parse_cookie_header(cookie_header)
    start_url = f"https://www.binance.bh/{lang_path}/markets/tradfi-Stocks?p=1"

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            channel="chrome",
        )
        context = await browser.new_context(
            locale="en-US",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        if cookies:
            await context.add_cookies(cookies)

        page = await context.new_page()

        async def on_response(response: Any) -> None:
            url = response.url
            if "/bapi/" not in url:
                return
            if not any(h in url.lower() for h in STOCK_API_HINTS):
                return
            try:
                if response.request.method not in ("POST", "GET"):
                    return
                body = await response.json()
                api_bodies.append(body)
                if url not in captured_urls:
                    captured_urls.append(url)
                merge_rows(by_ticker, rows_from_api_payload(body))
            except Exception:
                pass

        page.on("response", on_response)

        print(f"打开页面（WAF 挑战可能需要 30–90 秒）: {start_url}", flush=True)
        await page.goto(start_url, wait_until="domcontentloaded", timeout=120_000)

        # 等待 WAF token 刷新后进入真实页面
        for _ in range(90):
            title = await page.title()
            html = await page.content()
            if "challenge-container" not in html and len(html) > 8000:
                break
            await asyncio.sleep(1)
        else:
            await browser.close()
            raise RuntimeError(
                "未能通过 AWS WAF 挑战。请在 cookie 文件中加入浏览器里完整的 "
                "aws-waf-token / BNC 登录 Cookie，或设置 --no-headless 手动完成验证。"
            )

        print("页面已加载，开始采集…", flush=True)

        # 若 API 已返回数据，尝试用同一 context 翻页请求
        if by_ticker and captured_urls:
            await _paginate_api(context, captured_urls[0], by_ticker, max_pages)

        # DOM 兜底：解析表格并点击翻页
        if len(by_ticker) < 50:
            await _scrape_dom_pages(page, by_ticker, max_pages)

        await browser.close()

    return sorted(by_ticker.values(), key=lambda r: r.ticker), captured_urls


async def _paginate_api(
    context: Any,
    sample_url: str,
    by_ticker: dict[str, StockRow],
    max_pages: int,
) -> None:
    """根据已捕获的 POST URL 模板翻页。"""
    parsed = urlparse(sample_url)
    base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    is_post = "page/list" in sample_url or "page/query" in sample_url

    for page_no in range(2, max_pages + 1):
        body = {"pageNo": page_no, "pageSize": 500, "sortField": "symbol", "sortOrder": "asc"}
        try:
            if is_post:
                resp = await context.request.post(
                    base,
                    data=json.dumps(body),
                    headers={
                        "Content-Type": "application/json",
                        "clienttype": "web",
                        "lang": "en",
                        "Referer": LIST_URL,
                        "Origin": "https://www.binance.bh",
                    },
                )
            else:
                qs = f"pageNo={page_no}&pageSize=500"
                resp = await context.request.get(f"{base}?{qs}")
            payload = await resp.json()
            rows = rows_from_api_payload(payload)
            if not rows:
                break
            before = len(by_ticker)
            merge_rows(by_ticker, rows)
            print(f"  API 第 {page_no} 页 +{len(by_ticker) - before}，累计 {len(by_ticker)}", flush=True)
            data = payload.get("data") if isinstance(payload, dict) else None
            total = None
            if isinstance(data, dict):
                total = data.get("total") or data.get("totalCount")
            if total and len(by_ticker) >= int(total):
                break
            if len(rows) < 100:
                break
        except Exception:
            break


async def _scrape_dom_pages(
    page: Any,
    by_ticker: dict[str, StockRow],
    max_pages: int,
) -> None:
    """从页面表格解析 ticker / 价格 / 涨跌幅 / 市值。"""
    for p in range(1, max_pages + 1):
        if p > 1:
            url = f"https://www.binance.bh/en/markets/tradfi-Stocks?p={p}"
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        try:
            await page.wait_for_selector(
                "table tbody tr, [role='row']",
                timeout=30_000,
            )
        except Exception:
            pass
        await asyncio.sleep(2 if p > 1 else 4)

        rows = await page.evaluate(
            """() => {
            const out = [];
            const trs = document.querySelectorAll('table tbody tr');
            for (const tr of trs) {
                const cells = [...tr.querySelectorAll('td')].map(td => (td.innerText||'').trim());
                if (!cells.length) continue;
                const tickerEl = tr.querySelector('[class*="symbol"], strong, b, a');
                let ticker = (tickerEl?.innerText || cells[0] || '').split('\\n')[0].trim();
                ticker = ticker.replace(/[^A-Z0-9.-]/gi,'').toUpperCase();
                if (!ticker || ticker.length > 12) continue;
                const name = cells[0]?.includes('\\n')
                    ? cells[0].split('\\n').slice(1).join(' ').trim()
                    : (cells[1] || '').trim();
                const price = cells.find(x => /^\\d+[.,]\\d+$/.test(x)) || null;
                const change = cells.find(x => /[+-]?\\d+\\.\\d+%/.test(x)) || null;
                const mcap = cells.find(x => /^\\$[\\d.]+[KMB]?$/i.test(x)) || null;
                out.push({ ticker, name: name || null, price, change, mcap });
            }
            return out;
        }"""
        )
        new_count = 0
        for item in rows or []:
            t = (item.get("ticker") or "").upper()
            if not t or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", t):
                continue
            if t not in by_ticker:
                by_ticker[t] = StockRow(
                    ticker=t,
                    name=item.get("name"),
                    price=item.get("price"),
                    change_pct=item.get("change"),
                    market_cap=item.get("mcap"),
                )
                new_count += 1
        print(f"  DOM 第 {p} 页 +{new_count}，累计 {len(by_ticker)}", flush=True)
        if new_count == 0 and p > 2:
            break


def export(prefix: str, rows: list[StockRow]) -> None:
    import csv

    data = [asdict(r) for r in rows]
    with open(f"{prefix}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    with open(f"{prefix}.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0].keys()) if data else ["ticker"])
        w.writeheader()
        w.writerows(data)
    with open(f"{prefix}_tickers.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(r.ticker for r in rows))


def main() -> int:
    parser = argparse.ArgumentParser(description="从 binance.bh TradFi US Stocks 页面抓取列表")
    parser.add_argument("--cookie-file", default="cookie_binance_bh.txt")
    parser.add_argument("--cookie", help="Cookie 字符串（覆盖文件）")
    parser.add_argument("-o", "--output", default="bh_us_stocks")
    parser.add_argument("--max-pages", type=int, default=200)
    parser.add_argument("--no-headless", action="store_true", help="显示浏览器，便于手动过 WAF")
    args = parser.parse_args()

    try:
        cookie_text = load_cookie_text(args.cookie_file if not args.cookie else None, args.cookie)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1

    try:
        rows, urls = asyncio.run(
            fetch_via_browser(
                cookie_text,
                max_pages=args.max_pages,
                headless=not args.no_headless,
            )
        )
    except Exception as e:
        print(f"抓取失败: {e}", file=sys.stderr)
        return 1

    if not rows:
        print("未抓到任何股票。", file=sys.stderr)
        if urls:
            print("已捕获 API:", urls[:5], file=sys.stderr)
        print(
            "\n建议:\n"
            "1. 在 Chrome 登录 binance.bh 后，从 DevTools → Application 复制全部 .binance.bh Cookie\n"
            "   （需包含 aws-waf-token、logined、csrftoken 等）到 cookie_binance_bh.txt\n"
            "2. 运行: python fetch_binance_bh_tradfi.py --no-headless\n",
            file=sys.stderr,
        )
        return 1

    export(args.output, rows)
    print(f"\n共 {len(rows)} 只，已导出 {args.output}.json / .csv / _tickers.txt")
    if urls:
        print("API 样本:", urls[0])
    print(f"首: {rows[0].ticker}  末: {rows[-1].ticker}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
