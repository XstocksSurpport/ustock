"""
将首页专区缓存同步到前端 public/，供 Vite 静态直出（毫秒级首屏）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "us-narrative-market" / "public"
FRED_MACRO_CACHE = ROOT / "cache" / "fred_macro.json"
POLICY_CACHE = ROOT / "cache" / "policy_zone.json"
EARNINGS_CACHE = ROOT / "cache" / "earnings_zone.json"
FEAR_GREED_CACHE = ROOT / "cache" / "fear_greed.json"
CAPITAL_FLOW_CACHE = ROOT / "cache" / "capital_flow_leaders.json"

ZONE_FILES = {
    "cpi_zone.json": FRED_MACRO_CACHE,
    "policy_zone.json": POLICY_CACHE,
    "earnings_zone.json": EARNINGS_CACHE,
    "fear_greed.json": FEAR_GREED_CACHE,
    "capital_flow_leaders.json": CAPITAL_FLOW_CACHE,
}


def sync_zone_snapshots() -> list[str]:
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for name, src in ZONE_FILES.items():
        if not src.exists():
            continue
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not data:
            continue
        dest = PUBLIC_DIR / name
        dest.write_text(json.dumps({"data": data}, ensure_ascii=False), encoding="utf-8")
        written.append(name)
    return written


def load_public_zone(name: str) -> dict[str, Any] | None:
    path = PUBLIC_DIR / name
    if not path.exists():
        return None
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
        return body.get("data") if isinstance(body, dict) else None
    except Exception:
        return None
