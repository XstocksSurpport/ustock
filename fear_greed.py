"""
CNN Fear & Greed Index — https://money.cnn.com/data/fear-and-greed/
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CACHE_FILE = ROOT / "cache" / "fear_greed.json"
CACHE_TTL = int(os.environ.get("FEAR_GREED_CACHE_TTL", str(6 * 3600)))
CNN_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"'))


_load_dotenv()


def fear_greed_label_zh(score: float) -> str:
    v = max(0, min(100, round(score)))
    if v <= 25:
        return "极度恐慌"
    if v <= 50:
        return "恐慌"
    if v <= 75:
        return "贪婪"
    return "极度贪婪"


def _fetch_cnn() -> dict[str, Any] | None:
    try:
        from curl_cffi import requests as cr

        r = cr.get(
            CNN_URL,
            impersonate="chrome120",
            timeout=25,
            headers={"Accept": "application/json"},
        )
        if r.status_code != 200:
            return None
        body = r.json()
        fg = body.get("fear_and_greed") or {}
        raw = fg.get("score")
        if raw is None:
            return None
        score = float(raw)
        return {
            "score": round(score),
            "scoreRaw": score,
            "label": fear_greed_label_zh(score),
            "rating": str(fg.get("rating") or ""),
            "asOf": str(fg.get("timestamp") or ""),
            "previousClose": round(float(fg.get("previous_close") or 0)) or None,
        }
    except Exception:
        return None


def build_fear_greed_payload() -> dict[str, Any]:
    row = _fetch_cnn()
    if not row:
        return {"error": "cnn_fetch_failed", "score": None, "label": "—"}
    return {
        "source": "CNN Fear & Greed",
        "sourceUrl": "https://money.cnn.com/data/fear-and-greed/",
        "updated": datetime.now(timezone.utc).isoformat(),
        **row,
    }


def load_fear_greed_cached() -> dict[str, Any]:
    cached: dict[str, Any] | None = None
    if CACHE_FILE.exists():
        try:
            raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if raw.get("score") is not None:
                cached = raw
        except Exception:
            pass
    if cached is not None:
        age = time.time() - CACHE_FILE.stat().st_mtime
        if age < CACHE_TTL:
            return cached

        def _refresh() -> None:
            data = build_fear_greed_payload()
            if data.get("score") is not None:
                CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                try:
                    from zone_snapshots import sync_zone_snapshots

                    sync_zone_snapshots()
                except Exception:
                    pass

        threading.Thread(target=_refresh, daemon=True).start()
        return cached
    data = build_fear_greed_payload()
    if data.get("score") is not None:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
