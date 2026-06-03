"""
美联储 FRED 宏观数据 — CPI 专区（CPI / Core CPI / NFP / 失业率 / FOMC）。
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
MACRO_CACHE = ROOT / "cache" / "fred_macro.json"
CACHE_TTL = int(os.environ.get("FRED_MACRO_CACHE_TTL", str(6 * 3600)))

SERIES = {
    "cpi": ("CPIAUCSL", "CPI 全项"),
    "core_cpi": ("CPILFESL", "Core CPI 核心"),
    "nfp": ("PAYEMS", "非农就业"),
    "unrate": ("UNRATE", "失业率"),
    "fed_upper": ("DFEDTARU", "联邦基金目标上限"),
    "fed_lower": ("DFEDTARL", "联邦基金目标下限"),
}


def _fred_api_key() -> str:
    return (os.environ.get("FRED_API_KEY") or "").strip()


def _fetch_observations(
    client: httpx.Client,
    series_id: str,
    *,
    limit: int = 24,
) -> list[dict[str, str]]:
    key = _fred_api_key()
    if not key:
        return []
    for attempt in range(3):
        try:
            r = client.get(
                FRED_OBS_URL,
                params={
                    "series_id": series_id,
                    "api_key": key,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": limit,
                },
                timeout=30.0,
            )
            if r.status_code != 200:
                time.sleep(0.4 * (attempt + 1))
                continue
            out: list[dict[str, str]] = []
            for o in r.json().get("observations") or []:
                v = o.get("value")
                if v is None or v == ".":
                    continue
                out.append({"date": str(o.get("date") or ""), "value": str(v)})
            if out:
                return out
        except Exception:
            pass
        time.sleep(0.5 * (attempt + 1))
    return []


def _yoy_from_obs(
    obs: list[dict[str, str]], *, offset: int = 0
) -> tuple[float | None, str]:
    if len(obs) < offset + 13:
        return None, obs[offset]["date"] if len(obs) > offset else ""
    cur = float(obs[offset]["value"])
    prev = float(obs[offset + 12]["value"])
    if prev <= 0:
        return None, obs[offset]["date"]
    return (cur / prev - 1) * 100, obs[offset]["date"]


def _trend_dir(delta: float | None, *, eps: float = 0.005) -> str:
    if delta is None:
        return "flat"
    if delta > eps:
        return "up"
    if delta < -eps:
        return "down"
    return "flat"


def _mom_change(obs: list[dict[str, str]]) -> tuple[float | None, str]:
    if len(obs) < 2:
        return None, obs[0]["date"] if obs else ""
    cur = float(obs[0]["value"])
    prev = float(obs[1]["value"])
    return cur - prev, obs[0]["date"]


def _format_yoy(pct: float | None) -> str:
    if pct is None:
        return "—"
    sign = "+" if pct >= 0 else ""
    return f"同比 {sign}{pct:.2f}%"


def _format_nfp_change(k_thousands: float | None) -> str:
    if k_thousands is None:
        return "—"
    sign = "+" if k_thousands >= 0 else ""
    if abs(k_thousands) >= 100:
        return f"{sign}{k_thousands / 100:.2f}万"
    return f"{sign}{k_thousands:.0f}K"


def build_cpi_zone_payload() -> dict[str, Any]:
    key = _fred_api_key()
    if not key:
        return {"error": "FRED_API_KEY not configured", "items": [], "spark": []}

    items: list[dict[str, Any]] = []
    spark: list[float] = []

    with httpx.Client() as client:
        cpi_obs = _fetch_observations(client, SERIES["cpi"][0], limit=24)
        time.sleep(0.25)
        core_obs = _fetch_observations(client, SERIES["core_cpi"][0], limit=24)
        time.sleep(0.25)
        nfp_obs = _fetch_observations(client, SERIES["nfp"][0], limit=4)
        time.sleep(0.25)
        un_obs = _fetch_observations(client, SERIES["unrate"][0], limit=3)
        time.sleep(0.25)
        up_obs = _fetch_observations(client, SERIES["fed_upper"][0], limit=2)
        time.sleep(0.25)
        lo_obs = _fetch_observations(client, SERIES["fed_lower"][0], limit=2)

        cpi_yoy, cpi_date = _yoy_from_obs(cpi_obs)
        cpi_yoy_prev, _ = _yoy_from_obs(cpi_obs, offset=1)
        core_yoy, core_date = _yoy_from_obs(core_obs)
        core_yoy_prev, _ = _yoy_from_obs(core_obs, offset=1)
        nfp_chg, nfp_date = _mom_change(nfp_obs)

        if cpi_obs:
            yoy_s = _format_yoy(cpi_yoy).replace("同比 ", "")
            items.append(
                {
                    "id": "cpi",
                    "label": "CPI",
                    "value": f"{float(cpi_obs[0]['value']):.1f}",
                    "sub": _format_yoy(cpi_yoy),
                    "meta": yoy_s,
                    "asOf": cpi_date,
                    "trend": _trend_dir(
                        (cpi_yoy - cpi_yoy_prev)
                        if cpi_yoy is not None and cpi_yoy_prev is not None
                        else None
                    ),
                }
            )
            for i in range(11, -1, -1):
                if i + 12 < len(cpi_obs):
                    c = float(cpi_obs[i]["value"])
                    p = float(cpi_obs[i + 12]["value"])
                    if p > 0:
                        spark.append(round((c / p - 1) * 100, 2))

        if core_obs:
            core_yoy_s = _format_yoy(core_yoy).replace("同比 ", "")
            items.append(
                {
                    "id": "core_cpi",
                    "label": "Core",
                    "value": f"{float(core_obs[0]['value']):.1f}",
                    "sub": _format_yoy(core_yoy),
                    "meta": core_yoy_s,
                    "asOf": core_date,
                    "trend": _trend_dir(
                        (core_yoy - core_yoy_prev)
                        if core_yoy is not None and core_yoy_prev is not None
                        else None
                    ),
                }
            )

        if nfp_obs:
            nfp_val = _format_nfp_change(nfp_chg)
            nfp_mo = nfp_date[:7] if nfp_date else ""
            items.append(
                {
                    "id": "nfp",
                    "label": "非农",
                    "value": nfp_val,
                    "sub": f"环比 · {nfp_mo}",
                    "meta": nfp_mo,
                    "asOf": nfp_date,
                    "trend": _trend_dir(nfp_chg),
                }
            )

        if un_obs:
            u = float(un_obs[0]["value"])
            u_prev = float(un_obs[1]["value"]) if len(un_obs) > 1 else u
            du = u - u_prev
            sign = "+" if du >= 0 else ""
            un_mo = un_obs[0]["date"][:7]
            items.append(
                {
                    "id": "unrate",
                    "label": "失业率",
                    "value": f"{u:.1f}%",
                    "sub": f"环比 {sign}{du:.1f}pp · {un_mo}",
                    "meta": f"{sign}{du:.1f}pp",
                    "asOf": un_obs[0]["date"],
                    "trend": _trend_dir(du),
                }
            )

        if up_obs and lo_obs:
            hi = float(up_obs[0]["value"])
            lo = float(lo_obs[0]["value"])
            fomc_date = up_obs[0]["date"]
            fomc_mo = fomc_date[:7] if fomc_date else ""
            fomc_trend = "flat"
            if len(up_obs) > 1 and len(lo_obs) > 1:
                mid_now = (hi + lo) / 2
                mid_prev = (float(up_obs[1]["value"]) + float(lo_obs[1]["value"])) / 2
                fomc_trend = _trend_dir(mid_now - mid_prev, eps=0.001)
            items.append(
                {
                    "id": "fomc",
                    "label": "FOMC",
                    "value": f"{lo:.2f}–{hi:.2f}%",
                    "sub": f"目标 · {fomc_mo}",
                    "meta": fomc_mo,
                    "asOf": fomc_date,
                    "trend": fomc_trend,
                }
            )

    return {
        "source": "FRED",
        "updated": datetime.now(timezone.utc).isoformat(),
        "items": items,
        "spark": spark,
    }


def load_cpi_zone_cached() -> dict[str, Any]:
    cached: dict[str, Any] | None = None
    if MACRO_CACHE.exists():
        try:
            raw = json.loads(MACRO_CACHE.read_text(encoding="utf-8"))
            if len(raw.get("items") or []) >= 4:
                cached = raw
        except Exception:
            pass
    if cached is not None:
        age = time.time() - MACRO_CACHE.stat().st_mtime
        if age < CACHE_TTL:
            return cached
        # 过期仍先返回缓存，后台再刷新
        def _refresh() -> None:
            data = build_cpi_zone_payload()
            if len(data.get("items") or []) >= 4:
                MACRO_CACHE.parent.mkdir(parents=True, exist_ok=True)
                MACRO_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                try:
                    from zone_snapshots import sync_zone_snapshots

                    sync_zone_snapshots()
                except Exception:
                    pass

        import threading

        threading.Thread(target=_refresh, daemon=True).start()
        return cached
    data = build_cpi_zone_payload()
    if len(data.get("items") or []) >= 4:
        MACRO_CACHE.parent.mkdir(parents=True, exist_ok=True)
        MACRO_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
