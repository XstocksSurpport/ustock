"""
Wilshire 5000 全美股市总市值（与 MacroMicro / 业界口径对齐）。

参考: https://sc.macromicro.me/series/616/wilshire5000
单位: 十亿美元 (Billions USD) → 美元
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
WILSHIRE_CACHE = ROOT / "cache" / "wilshire5000.json"
WILSHIRE_CACHE_TTL = int(os.environ.get("WILSHIRE_CACHE_TTL", str(6 * 3600)))
MACROMICRO_URL = "https://sc.macromicro.me/series/616/wilshire5000"
# 合理区间（美元）：约 55–95 万亿美元，防止 Yahoo 错误指数覆盖种子缓存
_PLAUSIBLE_MIN_USD = 55e12
_PLAUSIBLE_MAX_USD = 95e12


def _plausible_wilshire_usd(usd: float) -> bool:
    return _PLAUSIBLE_MIN_USD <= usd <= _PLAUSIBLE_MAX_USD


def _parse_macromicro_html(html: str) -> tuple[float, str] | None:
    """从页面文本解析最新 Wilshire 总市值（美元）。"""
    # 例: 75,827.98 b  (Billions)
    patterns = [
        r"([\d,]+\.?\d*)\s*b\b",
        r"Wilshire\s*5000[^0-9]{0,80}([\d,]+\.?\d*)",
    ]
    billions: list[float] = []
    for pat in patterns:
        for m in re.finditer(pat, html, re.IGNORECASE):
            raw = m.group(1).replace(",", "")
            try:
                val = float(raw)
            except ValueError:
                continue
            if 40_000 < val < 120_000:  # 合理区间 ~40–120 万亿美元
                billions.append(val)
    if not billions:
        return None
    # 取最常见 / 中位数（页面上通常重复最新值）
    billions.sort()
    b = billions[len(billions) // 2]
    usd = b * 1e9
    return usd, datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _fetch_yahoo_wilshire_proxy() -> dict[str, Any] | None:
    """部分环境可用 Yahoo 上的 Wilshire 全市场系列（指数×10^9 ≈ 美元总市值）。"""
    symbols = ("W5000", "^W5000", "W5000USD")
    headers = {"User-Agent": "Mozilla/5.0"}
    for sym in symbols:
        try:
            r = httpx.get(
                f"https://query2.finance.yahoo.com/v8/finance/chart/{sym}",
                params={"range": "5d", "interval": "1d"},
                headers=headers,
                timeout=18.0,
            )
            if r.status_code != 200:
                continue
            result = (r.json().get("chart") or {}).get("result") or []
            if not result:
                continue
            meta = result[0].get("meta") or {}
            idx = float(meta.get("regularMarketPrice") or 0)
            if 50_000 < idx < 120_000:
                return {
                    "totalMarketCap": idx * 1e9,
                    "asOf": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "source": f"Yahoo:{sym}×1e9",
                }
        except Exception:
            continue
    return None


def fetch_wilshire5000_mcap() -> dict[str, Any] | None:
    """拉取 Wilshire 5000 总市值；失败返回 None。"""
    override = os.environ.get("WILSHIRE_MCAP_USD", "").strip()
    if override:
        try:
            usd = float(override)
            if usd > 0:
                return {
                    "totalMarketCap": usd,
                    "asOf": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "source": "env:WILSHIRE_MCAP_USD",
                }
        except ValueError:
            pass

    override_t = os.environ.get("WILSHIRE_MCAP_TRILLIONS", "").strip()
    if override_t:
        try:
            usd = float(override_t) * 1e12
            if usd > 0:
                return {
                    "totalMarketCap": usd,
                    "asOf": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "source": "env:WILSHIRE_MCAP_TRILLIONS",
                }
        except ValueError:
            pass

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    try:
        r = httpx.get(
            MACROMICRO_URL,
            headers=headers,
            timeout=25.0,
            follow_redirects=True,
        )
        if r.status_code == 200:
            parsed = _parse_macromicro_html(r.text)
            if parsed:
                usd, as_of = parsed
                return {
                    "totalMarketCap": usd,
                    "asOf": as_of,
                    "source": "MacroMicro:Wilshire5000",
                    "referenceUrl": MACROMICRO_URL,
                }
    except Exception as e:
        print(f"MacroMicro Wilshire5000: {e}", flush=True)

    yahoo = _fetch_yahoo_wilshire_proxy()
    if yahoo:
        yahoo["referenceUrl"] = MACROMICRO_URL
        return yahoo

    return None


def load_wilshire5000_cached() -> dict[str, Any] | None:
    if WILSHIRE_CACHE.exists():
        age = time.time() - WILSHIRE_CACHE.stat().st_mtime
        if age < WILSHIRE_CACHE_TTL:
            try:
                return json.loads(WILSHIRE_CACHE.read_text(encoding="utf-8"))
            except Exception:
                pass
    fresh = fetch_wilshire5000_mcap()
    if fresh and _plausible_wilshire_usd(float(fresh.get("totalMarketCap") or 0)):
        WILSHIRE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        fresh["fetchedAt"] = datetime.now(timezone.utc).isoformat()
        WILSHIRE_CACHE.write_text(json.dumps(fresh, ensure_ascii=False), encoding="utf-8")
        return fresh
    if WILSHIRE_CACHE.exists():
        try:
            return json.loads(WILSHIRE_CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def get_wilshire5000_total_usd() -> tuple[float, dict[str, Any]]:
    """返回 (总市值美元, 元数据)。"""
    row = load_wilshire5000_cached()
    if row and float(row.get("totalMarketCap") or 0) > 0:
        return float(row["totalMarketCap"]), row
    return 0.0, {}
