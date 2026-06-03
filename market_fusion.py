"""
多方行情数据交叉验证与融合（NASDAQ / Yahoo / FMP / StockAnalysis / 补全 / 实时 Screener）。

原则：不依赖单一数据源；数值型字段取加权共识，离群值剔除；市值按公司合并避免重复计入总市值。
"""

from __future__ import annotations

import re
import statistics
from typing import Any

# 同源不同代码 → 同一公司（总市值只计一次，取各代码中最大市值那条）
SHARE_CLASS_GROUPS: list[frozenset[str]] = [
    frozenset({"GOOG", "GOOGL"}),
    frozenset({"BRK.A", "BRK-A", "BRK.B", "BRK-B"}),
    frozenset({"BF.A", "BF-A", "BF.B", "BF-B"}),
    frozenset({"HEI", "HEI.A", "HEI-A"}),
    frozenset({"LEN", "LEN.B", "LEN-B"}),
    frozenset({"NVR", "NVR-B"}),
    frozenset({"UHAL", "UHAL-B"}),
    frozenset({"CRD.A", "CRD-A", "CRD.B", "CRD-B"}),
    frozenset({"MOG.A", "MOG-A", "MOG.B", "MOG-B"}),
    frozenset({"CWEN", "CWEN.A", "CWEN-A"}),
]

_TICKER_TO_GROUP: dict[str, str] = {}
for i, grp in enumerate(SHARE_CLASS_GROUPS):
    gid = f"grp_{i}"
    for t in grp:
        _TICKER_TO_GROUP[t.upper()] = gid


def company_group_id(ticker: str, name: str) -> str:
    tk = ticker.upper().strip()
    if tk in _TICKER_TO_GROUP:
        return _TICKER_TO_GROUP[tk]
    root = ticker_root(tk)
    if root != tk and root in _TICKER_TO_GROUP:
        return _TICKER_TO_GROUP[root]
    return ""


def ticker_root(ticker: str) -> str:
    """合并 A/B 类股份等同一代码根。"""
    t = ticker.upper().strip()
    for suffix in (".A", ".B", ".C", "-A", "-B", "-C", ".WS", "-WS", ".U", "-U"):
        if t.endswith(suffix):
            return t[: -len(suffix)]
    return t


def is_etf_or_fund(name: str, ticker: str) -> bool:
    n = (name or "").upper()
    if any(
        x in n
        for x in (
            " ETF",
            "ETF ",
            " EXCHANGE TRADED",
            " MUTUAL FUND",
            " INDEX FUND",
            " TRUST UNITS",
            " PROSHARES",
            " ISHARES ",
            " SPDR ",
            " VANGUARD ",
            " WISDOMTREE",
        )
    ):
        return True
    return False


def is_valid_listing_exchange(exchange: str) -> bool:
    ex = (exchange or "").upper().strip()
    if not ex:
        return True
    allowed = {
        "NASDAQ",
        "NYSE",
        "AMEX",
        "NYSEARCA",
        "NYSEAMERICAN",
        "BATS",
        "OTC",
        "PINK",
    }
    return any(a in ex for a in allowed)


def sanitize_mcap_usd(mcap: float, price: float) -> float:
    """剔除明显离谱的单票市值（单位错误或垃圾报价）。"""
    if mcap <= 0:
        return 0.0
    if price > 0 and mcap / price > 5e12:
        return 0.0
    if mcap > 6e12:
        return 6e12
    return mcap


def fuse_weighted_median(
    candidates: list[tuple[float, float]],
    *,
    outlier_ratio: float = 1.65,
) -> tuple[float, dict[str, Any]]:
    """(value, weight) → 融合值 + 诊断信息。"""
    items = [(float(v), float(w)) for v, w in candidates if v and v > 0 and w > 0]
    if not items:
        return 0.0, {"sources": 0}
    if len(items) == 1:
        return items[0][0], {"sources": 1, "method": "single"}

    values = sorted(v for v, _ in items)
    med = statistics.median(values)
    if med <= 0:
        med = values[len(values) // 2]

    inliers = [
        (v, w)
        for v, w in items
        if med <= 0 or (v / med <= outlier_ratio and med / v <= outlier_ratio)
    ]
    if not inliers:
        inliers = items

    total_w = sum(w for _, w in inliers)
    fused = sum(v * w for v, w in inliers) / total_w if total_w > 0 else med
    spread = max(v for v, _ in inliers) / min(v for v, _ in inliers) if len(inliers) > 1 else 1.0
    return fused, {
        "sources": len(inliers),
        "method": "weighted_median",
        "spread": round(spread, 3),
        "rejected": len(items) - len(inliers),
    }


class FusionContext:
    """预加载的静态参考源。"""

    def __init__(
        self,
        nasdaq: dict[str, dict[str, Any]] | None = None,
        fmp: dict[str, dict[str, Any]] | None = None,
        sa: dict[str, dict[str, Any]] | None = None,
        supplement: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.nasdaq = nasdaq or {}
        self.fmp = fmp or {}
        self.sa = sa or {}
        self.supplement = supplement or {}

    def lookup(self, store: dict[str, dict[str, Any]], ticker: str) -> dict[str, Any] | None:
        t = ticker.upper().strip()
        if t in store:
            return store[t]
        for alt in (t.replace(".", "-"), t.replace("-", ".")):
            if alt in store:
                return store[alt]
        return None


# 字段 → [(源名称, 权重)]
FIELD_SOURCE_WEIGHTS: dict[str, list[tuple[str, float]]] = {
    "marketCap": [
        ("live", 1.0),
        ("nasdaq", 0.92),
        ("fmp", 0.9),
        ("tv", 0.88),
        ("sa", 0.85),
        ("supplement", 0.82),
        ("yahoo", 0.8),
    ],
    "price": [
        ("live", 1.0),
        ("nasdaq", 0.95),
        ("yahoo", 0.93),
        ("tv", 0.9),
        ("fmp", 0.85),
    ],
    "change24h": [
        ("live", 1.0),
        ("nasdaq", 0.95),
        ("yahoo", 0.9),
        ("tv", 0.88),
        ("fmp", 0.85),
    ],
    "volume": [
        ("live", 1.0),
        ("nasdaq", 0.95),
        ("yahoo", 0.9),
        ("tv", 0.88),
        ("fmp", 0.85),
    ],
}


def _pick(
    bag: dict[str, Any],
    key: str,
) -> float:
    v = bag.get(key)
    if v is None:
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def fuse_stock_quote(
    ticker: str,
    base: dict[str, Any],
    ctx: FusionContext,
    *,
    live: dict[str, Any] | None = None,
    tv: dict[str, Any] | None = None,
    yahoo: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """将多源数据融合进单只股票行情 dict，并写入 _fusion 诊断。"""
    t = ticker.upper().strip()
    nd = ctx.lookup(ctx.nasdaq, t)
    fc = ctx.lookup(ctx.fmp, t)
    sa = ctx.lookup(ctx.sa, t)
    ex = ctx.lookup(ctx.supplement, t)

    bags: dict[str, dict[str, Any]] = {
        "base": base,
        "live": live or {},
        "nasdaq": nd or {},
        "fmp": fc or {},
        "sa": sa or {},
        "supplement": ex or {},
        "tv": tv or {},
        "yahoo": yahoo or {},
    }

    out = dict(base)
    fusion_diag: dict[str, Any] = {}

    for field, spec in FIELD_SOURCE_WEIGHTS.items():
        candidates: list[tuple[float, float]] = []
        used_sources: list[str] = []
        for src, weight in spec:
            row = bags.get(src) or {}
            val = _pick(row, field)
            if val > 0:
                candidates.append((val, weight))
                used_sources.append(src)
        fused, diag = fuse_weighted_median(candidates)
        fusion_diag[field] = {**diag, "used": used_sources}
        if fused > 0:
            if field == "marketCap":
                fused = sanitize_mcap_usd(fused, _pick(out, "price") or _pick(base, "price"))
            out[field] = fused if field != "change24h" else round(fused, 2)

    # NASDAQ 实时 Screener（live）优先 — 不与陈旧名录价做加权，避免 MRVL 类 290 vs 219 被平均成 256
    live_row = live or {}
    live_price = _pick(live_row, "price")
    if live_price > 0:
        out["price"] = live_price
        chg = live_row.get("change24h")
        if chg is not None:
            out["change24h"] = round(float(chg), 2)
        live_mcap = _pick(live_row, "marketCap")
        if live_mcap > 0:
            out["marketCap"] = sanitize_mcap_usd(live_mcap, live_price)
        live_vol = _pick(live_row, "volume")
        if live_vol > 0:
            out["volume"] = live_vol
        live_turn = _pick(live_row, "turnover")
        if live_turn > 0:
            out["turnover"] = live_turn

    price = _pick(out, "price")
    vol = _pick(out, "volume")
    if price > 0 and vol > 0 and not _pick(live_row, "turnover"):
        live_turn = _pick(live_row, "turnover")
        nd_turn = _pick(nd or {}, "turnover")
        if live_turn > 0:
            out["turnover"] = live_turn
        elif nd_turn > 0:
            out["turnover"] = nd_turn
        elif not out.get("turnover"):
            out["turnover"] = price * vol

    # TradingView 为现价权威（与 TV 图表一致，覆盖 NASDAQ/Yahoo 融合价）
    tv_row = tv or {}
    tv_price = _pick(tv_row, "price")
    if tv_price > 0:
        out["price"] = tv_price
        if tv_row.get("change24h") is not None:
            out["change24h"] = round(float(tv_row["change24h"]), 2)
        tv_mcap = _pick(tv_row, "marketCap")
        if tv_mcap > 0:
            out["marketCap"] = sanitize_mcap_usd(tv_mcap, tv_price)
        tv_vol = _pick(tv_row, "volume")
        if tv_vol > 0:
            out["volume"] = tv_vol
        tv_turn = _pick(tv_row, "turnover")
        if tv_turn > 0:
            out["turnover"] = tv_turn
        elif tv_vol > 0:
            out["turnover"] = tv_price * tv_vol
        for k in ("pe", "eps", "beta"):
            if tv_row.get(k) is not None:
                out[k] = tv_row[k]

    # 名称 / 板块：多源补全（非数值不取平均）
    for src in ("live", "nasdaq", "fmp", "sa", "supplement"):
        row = bags.get(src) or {}
        if row.get("name") and (not out.get("name") or out.get("name") == t):
            out["name"] = row["name"]
        if row.get("sectors") and not out.get("sectors"):
            out["sectors"] = row["sectors"]
        if row.get("website") and not out.get("website"):
            out["website"] = row["website"]

    out["_fusion"] = fusion_diag
    return out


def is_preferred_or_debt(name: str) -> bool:
    n = (name or "").upper()
    return any(
        token in n
        for token in (
            "PREFERRED",
            "DEPOSITARY SH",
            " PERP ",
            " DEBENTURE",
            " NOTES ",
            "NOTE DUE",
            "%",
            "WARRANT",
            " UNIT ",
        )
    )


def company_key(name: str, ticker: str) -> str:
    n = (name or ticker).upper()
    for pat in (
        r"\s+DEPOSITARY.*",
        r"\s+PREFERRED.*",
        r"\s+PERPETUAL.*",
        r"\s+SERIES\s+.*",
        r"\s+(CLASS|CL)\s+[A-Z]\b.*",
        r"\s+(COMMON|CAPITAL)\s+STOCK.*",
        r"\s+ORDINARY\s+SHARES.*",
        r"\s+AMERICAN DEPOSITARY.*",
        r"\s+NEW YORK REGISTRY.*",
        r"\s+SUBORDINATE VOTING.*",
        r"\s+INCORPORATED",
        r"\s+CORPORATION",
        r"\s+CORP\b",
        r"\s+INC\b",
        r"\s+PLC\b",
        r"\s+LTD\b",
        r"\s+CO\b",
    ):
        n = re.sub(pat, "", n, flags=re.IGNORECASE)
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n[:48] or ticker.upper()


def _dedupe_company_mcaps(stocks: list[dict[str, Any]]) -> tuple[dict[str, dict[str, float]], dict[str, int]]:
    by_company: dict[str, dict[str, float]] = {}
    skipped = {"no_price": 0, "no_mcap": 0, "preferred": 0, "etf": 0}

    for s in stocks:
        if not float(s.get("price") or 0):
            skipped["no_price"] += 1
            continue
        name = s.get("name") or ""
        ticker = s["ticker"]
        if is_preferred_or_debt(name):
            skipped["preferred"] += 1
            continue
        if is_etf_or_fund(name, ticker):
            skipped["etf"] += 1
            continue
        if not is_valid_listing_exchange(str(s.get("exchange") or "")):
            skipped["etf"] += 1
            continue

        price = float(s.get("price") or 0)
        mcap = sanitize_mcap_usd(float(s.get("marketCap") or 0), price)
        if mcap <= 0:
            skipped["no_mcap"] += 1
            continue

        gid = company_group_id(ticker, name)
        root = ticker_root(ticker)
        key = gid or (f"root:{root}" if root else company_key(name, ticker))
        chg = float(s.get("change24h") or 0)
        prev = by_company.get(key)
        if not prev or mcap > prev["mcap"]:
            by_company[key] = {"mcap": mcap, "chg": chg, "ticker": ticker}

    return by_company, skipped


def compute_market_totals(stocks: list[dict[str, Any]]) -> tuple[float, float, dict[str, Any]]:
    """自研加总（去重）；页头总市值请用 Wilshire 5000。"""
    by_company, skipped = _dedupe_company_mcaps(stocks)
    total = sum(v["mcap"] for v in by_company.values())
    if total > 0:
        avg = sum(v["mcap"] * v["chg"] for v in by_company.values()) / total
    else:
        avg = sum(float(s.get("change24h") or 0) for s in stocks) / max(len(stocks), 1)

    diag = {
        "companies": len(by_company),
        "skipped": skipped,
        "method": "dedupe_by_company_share_class",
    }
    return total, avg, diag


def apply_wilshire_total_mcap(
    meta: dict[str, Any],
    computed_mcap: float,
    computed_diag: dict[str, Any],
) -> None:
    from wilshire5000 import get_wilshire5000_total_usd

    wilshire_usd, wmeta = get_wilshire5000_total_usd()
    meta["computedMarketCap"] = computed_mcap
    meta["mcapDiagnostics"] = computed_diag

    if wilshire_usd > 0:
        meta["totalMarketCap"] = wilshire_usd
        meta["totalMarketCapSource"] = "Wilshire 5000"
        meta["wilshire5000"] = wmeta
        meta["computedVsWilshireRatio"] = round(computed_mcap / wilshire_usd, 4)
    else:
        meta["totalMarketCap"] = computed_mcap
        meta["totalMarketCapSource"] = "computed_deduped"


def ensure_wilshire_in_payload(payload: dict[str, Any]) -> None:
    """每次读/写行情包时强制页头总市值走 Wilshire（避免旧进程或漏调 apply）。"""
    if not payload:
        return
    meta = payload.setdefault("meta", {})
    from wilshire5000 import get_wilshire5000_total_usd

    wilshire_usd, wmeta = get_wilshire5000_total_usd()
    if wilshire_usd <= 0:
        return

    if meta.get("totalMarketCapSource") == "Wilshire 5000":
        if abs(float(meta.get("totalMarketCap") or 0) - wilshire_usd) > 1:
            meta["totalMarketCap"] = wilshire_usd
        meta["wilshire5000"] = wmeta
        return

    computed = meta.get("computedMarketCap")
    diag = meta.get("mcapDiagnostics") or {}
    if computed is None:
        stocks: list[dict[str, Any]] = payload.get("stocks") or []
        if stocks:
            computed, _avg, diag = compute_market_totals(stocks)
        else:
            computed = float(meta.get("totalMarketCap") or 0)
    apply_wilshire_total_mcap(meta, float(computed or 0), diag if isinstance(diag, dict) else {})
