"""
专区文案英译中（带磁盘缓存）— 政策新闻标题等。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
TRANS_CACHE = ROOT / "cache" / "zone_translate.json"
_CACHE: dict[str, str] = {}
_CACHE_LOADED = False


def _load_cache() -> None:
    global _CACHE_LOADED, _CACHE
    if _CACHE_LOADED:
        return
    _CACHE_LOADED = True
    if not TRANS_CACHE.exists():
        return
    try:
        raw = json.loads(TRANS_CACHE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _CACHE = {str(k): str(v) for k, v in raw.items()}
    except Exception:
        _CACHE = {}


def _save_cache() -> None:
    TRANS_CACHE.parent.mkdir(parents=True, exist_ok=True)
    # 只保留最近 500 条
    items = list(_CACHE.items())[-500:]
    TRANS_CACHE.write_text(
        json.dumps(dict(items), ensure_ascii=False, indent=0),
        encoding="utf-8",
    )


def _mostly_chinese(text: str) -> bool:
    if not text:
        return False
    cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    return cjk >= max(4, len(text) * 0.25)


def _cache_key(text: str) -> str:
    return hashlib.md5(text.strip().encode("utf-8")).hexdigest()


def translate_to_zh(text: str, *, max_len: int = 120) -> str:
    """将英文标题译为中文；已是中文则原样返回。"""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return "—"
    if _mostly_chinese(t):
        return t if len(t) <= max_len else f"{t[: max_len - 1]}…"

    _load_cache()
    key = _cache_key(t)
    if key in _CACHE:
        hit = _CACHE[key]
        return hit if len(hit) <= max_len else f"{hit[: max_len - 1]}…"

    zh = ""
    try:
        r = httpx.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "en",
                "tl": "zh-CN",
                "dt": "t",
                "q": t[:500],
            },
            headers={"User-Agent": "Mozilla/5.0 (compatible; UStock/1.0)"},
            timeout=12.0,
        )
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data[0], list):
                zh = "".join(part[0] for part in data[0] if part and part[0]).strip()
    except Exception:
        zh = ""

    if not zh or not _mostly_chinese(zh):
        zh = t

    _CACHE[key] = zh
    _save_cache()
    time.sleep(0.12)
    return zh if len(zh) <= max_len else f"{zh[: max_len - 1]}…"
