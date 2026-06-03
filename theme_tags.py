"""赛道标签补全：按白名单与名称关键词为 stocks.sectors 追加主题。"""

from __future__ import annotations

# 核电 / 铀矿 / SMR（与 NARRATIVES nuclear-theme 对齐并补全）
NUCLEAR_TICKERS: frozenset[str] = frozenset({
    "BWXT",
    "CCJ",
    "CEG",
    "DNN",
    "FNUC",
    "GEV",
    "LEU",
    "LTBR",
    "NNE",
    "NUCL",
    "OKLO",
    "SMR",
    "UEC",
    "URG",
    "UUUU",
    "VST",
    "ETR",
})

_NAME_NUCLEAR_HINTS = ("nuclear", "uranium", "reactor", "nuscale", "oklo")


def dedupe_themes(themes: list[str], limit: int = 3) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for t in themes:
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t)
        if len(out) >= limit:
            break
    return out


def refine_stock_themes(
    ticker: str,
    name: str,
    themes: list[str] | None,
    *,
    limit: int = 3,
) -> list[str]:
    out = list(themes or [])
    tk = ticker.upper().strip().split("/")[0]
    if tk in NUCLEAR_TICKERS and "nuclear" not in out:
        out.append("nuclear")
    n = (name or "").lower()
    if any(h in n for h in _NAME_NUCLEAR_HINTS) and "nuclear" not in out:
        out.append("nuclear")
    return dedupe_themes(out, limit=limit)
