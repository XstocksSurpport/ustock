"""
真实基本面字段（EPS / PE / Beta）— 主要从 StockAnalysis 页面解析，增量写入 stock_quotes.json。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
STOCK_QUOTES_FILE = ROOT / "cache" / "stock_quotes.json"
PUBLIC_QUOTES_FILE = ROOT / "us-narrative-market" / "public" / "stock_quotes.json"

SA_URL = "https://stockanalysis.com/stocks/{sym}/"
SA_STAT_URL = "https://stockanalysis.com/stocks/{sym}/statistics/"

# 新版页面：<td>EPS</td><td ...>8.25</td>
SA_LABEL_RE = re.compile(
    r">([A-Za-z0-9./ %\-]+)</td>\s*<td[^>]*>\s*([^<]+?)\s*</td>",
    re.IGNORECASE,
)
SA_LABEL_RE_LEGACY = re.compile(
    r">([A-Za-z0-9./ %\-]+)</td><td[^>]*>([^<]+)</td>",
    re.IGNORECASE,
)
RANGE_RE = re.compile(r"([\d.,]+)\s*-\s*([\d.,]+)")


def sa_symbol(ticker: str) -> str:
    return ticker.lower().strip().replace("_", "-")


def parse_num(raw: str) -> float:
    s = (raw or "").strip().replace(",", "").replace("$", "")
    if not s or s in ("—", "-", "N/A", "n/a"):
        return 0.0
    mult = 1.0
    if s.endswith("%"):
        s = s[:-1].strip()
    if s.endswith("T"):
        mult = 1e12
        s = s[:-1].strip()
    elif s.endswith("B"):
        mult = 1e9
        s = s[:-1].strip()
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1].strip()
    try:
        return float(s) * mult
    except ValueError:
        return 0.0


def parse_stockanalysis_html(html: str) -> dict[str, Any] | None:
    labels: dict[str, str] = {}
    for label, val in SA_LABEL_RE.findall(html):
        labels[label.strip()] = val.strip()
    if not labels:
        for label, val in SA_LABEL_RE_LEGACY.findall(html):
            labels[label.strip()] = val.strip()
    if not labels:
        return None

    row: dict[str, Any] = {}
    if labels.get("PE Ratio"):
        pe = parse_num(labels["PE Ratio"])
        if pe > 0:
            row["pe"] = pe
    if labels.get("EPS"):
        eps = parse_num(labels["EPS"])
        if eps != 0:
            row["eps"] = eps
    if labels.get("Beta"):
        beta = parse_num(labels["Beta"])
        if beta > 0:
            row["beta"] = beta
    if labels.get("Volume"):
        vol = parse_num(labels["Volume"])
        if vol > 0:
            row["volume"] = vol
    rng = labels.get("52-Week Range") or labels.get("52-Week High")
    if rng:
        m = RANGE_RE.search(rng.replace(",", ""))
        if m:
            row["low52"] = parse_num(m.group(1))
            row["high52"] = parse_num(m.group(2))
    return row or None


def fetch_stockanalysis_fundamentals(
    client: httpx.Client, ticker: str
) -> dict[str, Any] | None:
    sym = sa_symbol(ticker)
    headers = {"User-Agent": "Mozilla/5.0"}
    for url in (SA_URL.format(sym=sym), SA_STAT_URL.format(sym=sym)):
        try:
            r = client.get(url, timeout=22.0, follow_redirects=True)
            if r.status_code != 200:
                continue
            row = parse_stockanalysis_html(r.text)
            if row:
                return row
        except Exception:
            continue
    return None


def derive_eps_from_price_pe(price: float, pe: float) -> float | None:
    if price > 0 and pe > 0:
        return round(price / pe, 4)
    return None


def merge_fundamental_row(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = {**base}
    for k, v in extra.items():
        if v is None:
            continue
        if k in ("pe", "eps", "beta") and float(v or 0) == 0:
            continue
        if k in ("high52", "low52", "volume", "turnover") and float(v or 0) <= 0:
            continue
        out[k] = v
    price = float(out.get("price") or 0)
    pe = float(out.get("pe") or 0)
    if not out.get("eps") and price > 0 and pe > 0:
        eps = derive_eps_from_price_pe(price, pe)
        if eps:
            out["eps"] = eps
    return out


def load_stock_quotes() -> dict[str, dict[str, Any]]:
    if STOCK_QUOTES_FILE.exists():
        try:
            return json.loads(STOCK_QUOTES_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_stock_quotes(quotes: dict[str, dict[str, Any]]) -> None:
    STOCK_QUOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(quotes, ensure_ascii=False)
    STOCK_QUOTES_FILE.write_text(raw, encoding="utf-8")
    PUBLIC_QUOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_QUOTES_FILE.write_text(raw, encoding="utf-8")


def apply_quotes_to_stock(stock: dict[str, Any], quotes: dict[str, dict[str, Any]]) -> None:
    q = quotes.get((stock.get("ticker") or "").upper())
    if not q:
        return
    # 不覆盖 price / marketCap / change24h — 仅来自实时行情，避免 stock_quotes 陈旧价污染
    for k in ("pe", "eps", "beta", "high52", "low52", "volume", "turnover", "exchange"):
        v = q.get(k)
        if v is None or v == "":
            continue
        if k in ("pe", "eps", "beta") and float(v or 0) == 0:
            continue
        if stock.get(k) in (None, 0, "", 0.0):
            stock[k] = v
    price = float(stock.get("price") or 0)
    if not stock.get("eps") and price > 0:
        pe = float(stock.get("pe") or 0)
        eps = derive_eps_from_price_pe(price, pe)
        if eps:
            stock["eps"] = eps


def apply_quotes_to_stocks(stocks: list[dict[str, Any]], quotes: dict[str, dict[str, Any]]) -> None:
    for s in stocks:
        apply_quotes_to_stock(s, quotes)


def enrich_quotes_batch(
    tickers: list[str],
    quotes: dict[str, dict[str, Any]],
    stocks_by_ticker: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 40,
    delay: float = 0.35,
) -> int:
    """拉取缺失 EPS 的标的并写入 quotes；返回成功数。"""
    pending: list[str] = []
    for t in tickers:
        tk = t.upper().strip()
        row = quotes.get(tk, {})
        if row.get("eps") not in (None, 0, 0.0):
            continue
        pending.append(tk)
        if len(pending) >= limit:
            break

    if not pending:
        return 0

    ok = 0
    stocks_by_ticker = stocks_by_ticker or {}
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, trust_env=False) as client:
        for tk in pending:
            fetched = fetch_stockanalysis_fundamentals(client, tk)
            base = dict(quotes.get(tk, {}))
            s = stocks_by_ticker.get(tk)
            if s:
                if s.get("price"):
                    base["price"] = s["price"]
                if s.get("pe"):
                    base["pe"] = s["pe"]
            if fetched:
                quotes[tk] = merge_fundamental_row(base, fetched)
                ok += 1
            elif base:
                quotes[tk] = base
            if delay > 0:
                time.sleep(delay)
    return ok
