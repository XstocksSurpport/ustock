"""
金十数据 — 市场快讯（flash-api.jin10.com）
参考公开接口用法：https://github.com/DIYgod/RSSHub/blob/master/lib/routes/jin10/index.ts
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

JIN10_FLASH_URL = "https://flash-api.jin10.com/get_flash_list"
JIN10_APP_ID = "bVBF4FyRTn5NJF5n"
JIN10_VERSION = "1.0.0"
CN_TZ = timezone(timedelta(hours=8))


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


_JIN10_TEXT_PATTERNS = (
    r"金十数据",
    r"金十快讯",
    r"金十财经",
    r"【\s*金十\s*】",
    r"金十",
)


def sanitize_jin10_text(text: str) -> str:
    """去掉快讯正文中的「金十」品牌字样。"""
    s = _strip_html(str(text or ""))
    for pat in _JIN10_TEXT_PATTERNS:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^[：:\-|/\s]+", "", s)
    return s


def _parse_flash_time(time_s: str) -> datetime | None:
    s = (time_s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=CN_TZ)
        except ValueError:
            continue
    return None


def relative_time_cn(time_s: str) -> str:
    dt = _parse_flash_time(time_s)
    if dt is None:
        return time_s[:16] if time_s else ""
    delta = datetime.now(CN_TZ) - dt
    mins = int(delta.total_seconds() // 60)
    if mins < 1:
        return "刚刚"
    if mins < 60:
        return f"{mins} 分钟前"
    hrs = mins // 60
    if hrs < 48:
        return f"{hrs} 小时前"
    return f"{hrs // 24} 天前"


def _flash_title_and_body(item: dict[str, Any]) -> tuple[str, str]:
    data = item.get("data") or {}
    content = _strip_html(str(data.get("content") or ""))
    content = re.sub(r"\s+", " ", content).strip()
    title = _strip_html(str(data.get("title") or "")).strip()

    m = re.match(r"^【(.+?)】", content)
    if m:
        head = m.group(1).strip()
        body = content[m.end() :].strip()
        return head, body or head
    if title:
        return title, content or title
    if content:
        return content[:40] + ("…" if len(content) > 40 else ""), content
    return "", ""


def _flash_link(item: dict[str, Any]) -> str:
    data = item.get("data") or {}
    link = str(data.get("link") or data.get("source_link") or "").strip()
    if link:
        return link
    for rem in item.get("remark") or []:
        if isinstance(rem, dict) and rem.get("link"):
            return str(rem["link"]).strip()
    return "https://www.jin10.com/"


def _jin10_row_from_item(item: dict[str, Any], *, important_only: bool) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    if item.get("type") == 1:
        return None
    if (item.get("extras") or {}).get("ad"):
        return None
    if important_only and not item.get("important"):
        return None

    title, full = _flash_title_and_body(item)
    title = sanitize_jin10_text(title)
    full = sanitize_jin10_text(full)
    if not title and not full:
        return None
    headline = title or full
    body = full or title

    time_s = str(item.get("time") or "")
    dt = _parse_flash_time(time_s)
    short = headline if len(headline) <= 36 else f"{headline[:35]}…"
    flash_id = str(item.get("id") or "")
    return {
        "id": f"jin10-{flash_id}",
        "flashId": flash_id,
        "label": "",
        "source": "金十数据",
        "title": body,
        "titleZh": headline,
        "body": body,
        "value": short,
        "sub": relative_time_cn(time_s),
        "link": _flash_link(item),
        "pubDate": time_s,
        "important": bool(item.get("important")),
        "_ts": dt.timestamp() if dt else 0.0,
    }


def fetch_jin10_flash(*, limit: int = 15, important_only: bool = False) -> list[dict[str, Any]]:
    """拉取金十市场快讯；limit>20 时自动分页（max_time）。"""
    try:
        from curl_cffi import requests as curl_requests
    except ImportError:
        return []

    headers = {
        "x-app-id": JIN10_APP_ID,
        "x-version": JIN10_VERSION,
        "Referer": "https://www.jin10.com/",
        "Origin": "https://www.jin10.com",
        "Accept": "application/json",
    }

    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    max_time: str | None = None
    max_pages = max(3, (limit + 19) // 20)

    for _ in range(max_pages):
        if len(rows) >= limit:
            break
        params: dict[str, str] = {"channel": "-8200", "vip": "1"}
        if max_time:
            params["max_time"] = max_time
        try:
            r = curl_requests.get(
                JIN10_FLASH_URL,
                params=params,
                headers=headers,
                timeout=20,
                impersonate="chrome120",
            )
            if r.status_code != 200:
                break
            body = r.json()
        except Exception:
            break

        batch = body.get("data") or []
        if not batch:
            break

        oldest_time: str | None = None
        added = 0
        for item in batch:
            row = _jin10_row_from_item(item, important_only=important_only)
            if not row:
                continue
            fid = str(row.get("flashId") or "")
            if not fid or fid in seen_ids:
                continue
            seen_ids.add(fid)
            rows.append(row)
            added += 1
            time_s = str(row.get("pubDate") or "")
            if time_s and (oldest_time is None or time_s < oldest_time):
                oldest_time = time_s
            if len(rows) >= limit:
                break

        if not added or not oldest_time:
            break
        max_time = oldest_time

    rows.sort(key=lambda x: x.get("_ts") or 0, reverse=True)
    for row in rows:
        row.pop("_ts", None)
    return rows[:limit]


def fetch_jin10_flash_by_id(flash_id: str, *, limit: int = 120) -> dict[str, Any] | None:
    """按金十快讯 id 拉取单条全文（列表接口内查找）。"""
    fid = str(flash_id or "").strip()
    if not fid:
        return None
    for row in fetch_jin10_flash(limit=limit):
        if str(row.get("flashId") or "") == fid:
            return row
        rid = str(row.get("id") or "")
        if rid == fid or rid == f"jin10-{fid}" or rid.endswith(f"-{fid}"):
            return row
    return None
