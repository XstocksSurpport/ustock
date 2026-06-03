"""
首页专区 — 最新政策（美联储 RSS + FRED 宏观日程）、财报日历（TradingView）。
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
ZH_NAMES_FILE = ROOT / "cache" / "stock_names_zh.json"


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
POLICY_CACHE = ROOT / "cache" / "policy_zone.json"
EARNINGS_CACHE = ROOT / "cache" / "earnings_zone.json"

POLICY_CACHE_TTL = int(os.environ.get("POLICY_ZONE_CACHE_TTL", str(10 * 60)))
POLICY_REFRESH_AFTER = int(os.environ.get("POLICY_ZONE_REFRESH_AFTER", str(2 * 60)))
POLICY_NEWS_SHOW = 5
POLICY_NEWS_MAX = int(os.environ.get("POLICY_NEWS_MAX", "100"))
POLICY_NEWS_PREFETCH_FULL = int(os.environ.get("POLICY_NEWS_PREFETCH_FULL", "12"))
EARNINGS_CACHE_TTL = int(os.environ.get("EARNINGS_ZONE_CACHE_TTL", str(10 * 60)))
EARNINGS_REFRESH_AFTER = int(os.environ.get("EARNINGS_ZONE_REFRESH_AFTER", str(2 * 60)))
TV_SCAN_URL = "https://scanner.tradingview.com/america/scan"

FED_RSS_MONETARY = "https://www.federalreserve.gov/feeds/press_monetary.xml"
FED_RSS_ALL = "https://www.federalreserve.gov/feeds/press_all.xml"
# 财经 RSS（与联储稿合并后取最新）
FINANCE_RSS_FEEDS: list[tuple[str, str]] = [
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    (
        "Yahoo",
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GSPC&region=US&lang=en-US",
    ),
    ("联储", FED_RSS_MONETARY),
    ("联储", FED_RSS_ALL),
]

FRED_RELEASES_DATES = "https://api.stlouisfed.org/fred/releases/dates"

# FRED 宏观发布 — 关键词筛选 + 中文简称
MACRO_RELEASE_ZH: dict[str, str] = {
    "Consumer Price Index": "CPI 通胀",
    "Employment Situation": "非农就业",
    "Producer Price Index": "PPI 生产者物价",
    "Gross Domestic Product": "GDP",
    "FOMC Press Release": "FOMC 声明",
    "FOMC Meeting": "FOMC 会议",
    "FOMC Statement": "FOMC 声明",
    "Federal Reserve Issues FOMC Statement": "FOMC 声明",
    "Minutes of the Federal Open Market Committee": "FOMC 会议纪要",
    "Personal Income and Outlays": "个人收支",
    "Retail Sales": "零售销售",
    "Industrial Production and Capacity Utilization": "工业产出",
    "Housing Starts": "新屋开工",
    "Job Openings and Labor Turnover": "JOLTS 职位空缺",
    "ADP National Employment Report": "ADP 就业",
    "Beige Book": "褐皮书",
    "Treasury Bulletin": "财政部公报",
    "H.15 Selected Interest Rates": "H.15 利率",
    "G.17 Industrial Production": "工业产出",
    "Economic Policy Uncertainty": "政策不确定性指数",
}

MACRO_KEYWORDS = tuple(MACRO_RELEASE_ZH.keys()) + (
    "FOMC",
    "Employment Situation",
    "Employment",
    "Price Index",
    "Gross Domestic Product",
    "GDP",
    "Beige Book",
    "Payroll",
    "Retail Sales",
    "JOLTS",
    "Housing Starts",
    "Industrial Production",
)

MACRO_RELEASE_SKIP = (
    "coinbase",
    "cryptocur",
    "cboee",
    "commercial paper",
    "foreign exchange rates",
    "h.10",
    "h.15",
    "daily treasury",
    "federal funds data",
    "financial soundness",
    "market statistics",
    "brave-butters",
    "gdpnow",
    "g.5",
    "euro short",
)


def _fred_api_key() -> str:
    return (os.environ.get("FRED_API_KEY") or "").strip()


def _load_zh_names() -> dict[str, str]:
    if not ZH_NAMES_FILE.exists():
        return {}
    try:
        return json.loads(ZH_NAMES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _is_mostly_chinese(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    cjk = sum(1 for c in s if "\u4e00" <= c <= "\u9fff")
    return cjk >= max(2, len(s) * 0.2)


# 财报常见标的 — 避免机器翻译歧义（如 CrowdStrike→群众罢工）
KNOWN_TICKER_ZH: dict[str, str] = {
    "AVGO": "博通",
    "MDT": "美敦力",
    "CRWD": "CrowdStrike",
    "VEEV": "Veeva",
    "PANW": "Palo Alto",
    "IDEXY": "艺达思",
    "IDEXF": "艺达思",
    "DIDIY": "滴滴",
    "PAYP": "PayPay",
    "NJDCY": "日本电产",
    "NNDNF": "卫宁",
    "NVDA": "英伟达",
    "MSFT": "微软",
    "AAPL": "苹果",
    "AMZN": "亚马逊",
    "META": "Meta",
    "GOOG": "谷歌",
    "GOOGL": "谷歌",
    "FIVE": "Five Below",
    "DSGX": "笛卡尔物流",
    "M": "梅西百货",
    "OLLI": "奥利折扣",
    "PVH": "普维士",
    "MH": "麦格劳希尔",
    "AI": "C3.ai",
    "LOT": "路特斯",
    "IDT": "万威",
}


def _resolve_name_zh(ticker: str, name_en: str, zh: dict[str, str]) -> str:
    """财报/专区展示用中文简称，过滤英文名条目。"""
    sym = ticker.upper().split("/")[0]
    if sym in KNOWN_TICKER_ZH:
        return KNOWN_TICKER_ZH[sym]
    for key in (sym, sym.replace(".", "-"), sym.replace("-", ".")):
        v = (zh.get(key) or "").strip()
        if _is_mostly_chinese(v):
            return v[:16]
        # 映射表里的中文短语（如「笛卡尔物流系统集团」）
        if v and len(v) <= 20 and not v.isascii():
            return v[:16]
    base = re.sub(r"\s*,.*$", "", (name_en or sym)).strip()
    base = re.sub(
        r"\s+(Inc\.?|Corp\.?|Corporation|Holdings?|Company|Co\.?|Ltd\.?|PLC)\s*$",
        "",
        base,
        flags=re.I,
    ).strip()
    return ""


def _release_label_zh(name: str) -> str:
    for key, zh in MACRO_RELEASE_ZH.items():
        if key.lower() in name.lower():
            return zh
    if "fomc" in name.lower():
        return "FOMC"
    if "employment" in name.lower():
        return "宏观就业"
    if "price index" in name.lower():
        return "物价指数"
    return name[:28] + ("…" if len(name) > 28 else "")


def _macro_release_match(name: str) -> bool:
    n = name.lower()
    if any(s in n for s in MACRO_RELEASE_SKIP):
        return False
    return any(k.lower() in n for k in MACRO_KEYWORDS)


def _policy_title_zh(title: str) -> str:
    t = title.strip()
    if not t:
        return "—"
    rules: list[tuple[str, str]] = [
        (r"federal open market committee.*minutes", "FOMC 会议纪要"),
        (r"fomc statement", "FOMC 政策声明"),
        (r"discount rate meeting", "贴现率会议纪要"),
        (r"federal reserve issues", "美联储声明"),
        (r"enforcement action", "监管处罚"),
        (r"interest rate", "利率政策"),
        (r"inflation", "通胀"),
        (r"employment|payroll|jobs", "就业"),
        (r"tariff|trade", "贸易"),
        (r"earnings|profit", "财报"),
        (r"fed\b|federal reserve", "美联储"),
        (r"stock market|stocks? rally|stocks? fall", "美股"),
    ]
    low = t.lower()
    for pat, zh in rules:
        if re.search(pat, low):
            return zh
    return t if len(t) <= 32 else f"{t[:32]}…"


def _parse_pub_ts(pub: str) -> float:
    if not pub:
        return 0.0
    for fmt in (
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ):
        try:
            dt = datetime.strptime(pub.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone(timedelta(hours=8)))
            return dt.timestamp()
        except ValueError:
            continue
    return 0.0


def _parse_rss(xml_text: str, *, limit: int = 6) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items
    channel = root.find("channel")
    if channel is None:
        return items
    for item in channel.findall("item"):
        title_el = item.find("title")
        link_el = item.find("link")
        date_el = item.find("pubDate")
        title = (title_el.text or "").strip() if title_el is not None else ""
        link = (link_el.text or "").strip() if link_el is not None else ""
        pub = (date_el.text or "").strip() if date_el is not None else ""
        if not title or title.startswith("FRB:"):
            continue
        title = html.unescape(re.sub(r"\s+", " ", title))
        items.append({"title": title, "link": link, "pubDate": pub})
        if len(items) >= limit:
            break
    return items


def _relative_time(pub: str) -> str:
    if not pub:
        return ""
    try:
        dt = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %z")
    except ValueError:
        return pub[:16]
    delta = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
    mins = int(delta.total_seconds() // 60)
    if mins < 60:
        return f"{max(1, mins)} 分钟前"
    hrs = mins // 60
    if hrs < 48:
        return f"{hrs} 小时前"
    days = hrs // 24
    return f"{days} 天前"


def _fetch_fred_upcoming(client: httpx.Client, *, days: int = 21, limit: int = 8) -> list[dict[str, str]]:
    key = _fred_api_key()
    if not key:
        return []
    start = date.today().isoformat()
    end = (date.today() + timedelta(days=days)).isoformat()
    try:
        r = client.get(
            FRED_RELEASES_DATES,
            params={
                "api_key": key,
                "file_type": "json",
                "include_release_dates_with_no_data": "true",
                "realtime_start": start,
                "realtime_end": end,
                "sort_order": "asc",
                "limit": 500,
            },
            timeout=30.0,
        )
        if r.status_code != 200:
            return []
    except Exception:
        return []

    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for rd in r.json().get("release_dates") or []:
        name = str(rd.get("release_name") or "").strip()
        d = str(rd.get("date") or "").strip()
        if not name or not d or not _macro_release_match(name):
            continue
        key_pair = (d, _release_label_zh(name))
        if key_pair in seen:
            continue
        seen.add(key_pair)
        out.append(
            {
                "date": d,
                "title": name,
                "titleZh": _release_label_zh(name),
            }
        )
        if len(out) >= limit:
            break
    return out


def _pct_change(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur / prev - 1.0) * 100.0


def _earn_word1_surprise(
    eps_actual: float | None, eps_forecast: float | None
) -> str:
    """词1·兑现：上季 EPS 相对当时市场预期的结果。"""
    if eps_actual is None or eps_forecast is None or eps_forecast <= 0:
        return "待披露"
    surprise = (eps_actual - eps_forecast) / abs(eps_forecast) * 100.0
    if surprise > 5:
        return "超预期"
    if surprise < -5:
        return "不及"
    return "达标"


def _earn_word2_momentum(
    eps_forecast_next: float | None,
    eps_actual_last: float | None,
    rev_forecast_next: float | None,
    rev_actual_last: float | None,
) -> str:
    """词2·动能：本季预期相对上季经营是加速还是放缓。"""
    eps_q = _pct_change(eps_forecast_next, eps_actual_last)
    rev_q = _pct_change(rev_forecast_next, rev_actual_last)
    scores = [x for x in (eps_q, rev_q) if x is not None]
    if not scores:
        return "平稳"
    avg = sum(scores) / len(scores)
    if avg >= 12:
        return "高增"
    if avg >= 3:
        return "增长"
    if avg <= -12:
        return "骤降"
    if avg <= -3:
        return "下滑"
    return "平稳"


def _earn_word3_slot(release_time: int | None) -> str:
    """词3·时段：财报发布时间。"""
    if release_time == 0:
        return "盘前"
    if release_time == 1:
        return "盘后"
    return "待发"


# 财报总结形容词：tone=bull|bear|neutral，level=strong|mild|''
EARN_KEYWORD_TONE: dict[str, tuple[str, str]] = {
    "超预期": ("bull", "strong"),
    "达标": ("bull", "mild"),
    "不及预期": ("bear", "strong"),
    "高增": ("bull", "strong"),
    "增长": ("bull", "mild"),
    "平稳": ("neutral", ""),
    "下滑": ("bear", "mild"),
    "骤降": ("bear", "strong"),
    "待披露": ("neutral", ""),
}


def _earn_tone_part(text: str, keyword: str | None = None) -> dict[str, str]:
    key = keyword or text
    tone, level = EARN_KEYWORD_TONE.get(key, ("neutral", ""))
    return {"text": text, "tone": tone, "level": level}


def _build_earnings_highlight_parts(w1: str, w2: str, w3: str) -> list[dict[str, str]]:
    w1s = "不及预期" if w1 == "不及" else w1
    parts: list[dict[str, str]] = [
        _earn_tone_part("上季"),
        _earn_tone_part(w1s, w1s),
        _earn_tone_part("，本季"),
        _earn_tone_part(w2, w2),
    ]
    if w3 != "待发":
        parts.append(_earn_tone_part(f"，{w3}"))
        parts.append(_earn_tone_part("公布"))
    return parts


def _parts_to_highlight_line(parts: list[dict[str, str]]) -> str:
    return "".join(p.get("text") or "" for p in parts)


def _earnings_highlight(
    *,
    eps_forecast_next: float | None,
    eps_actual_last: float | None,
    eps_forecast_last: float | None,
    rev_forecast_next: float | None,
    rev_actual_last: float | None,
    release_time: int | None,
) -> tuple[str, str, list[dict[str, str]]]:
    """
    财报一行三字：兑现·动能·时段
    例：上季超预期，本季高增，盘后公布
    """
    w1 = _earn_word1_surprise(eps_actual_last, eps_forecast_last)
    w2 = _earn_word2_momentum(
        eps_forecast_next, eps_actual_last, rev_forecast_next, rev_actual_last
    )
    w3 = _earn_word3_slot(release_time)

    parts = _build_earnings_highlight_parts(w1, w2, w3)
    line = _parts_to_highlight_line(parts)

    detail_parts: list[str] = []
    if eps_actual_last is not None and eps_forecast_last is not None:
        detail_parts.append(f"上季EPS {eps_actual_last:.2f}，预期 {eps_forecast_last:.2f}")
    if eps_forecast_next is not None and eps_forecast_next > 0:
        detail_parts.append(f"本季EPS预期 {eps_forecast_next:.2f}")
    if rev_forecast_next and rev_actual_last:
        detail_parts.append(
            f"营收预期 {_fmt_rev(rev_forecast_next)}，上季 {_fmt_rev(rev_actual_last)}"
        )
    summary = line + ("；" + "，".join(detail_parts) if detail_parts else "")
    return line, summary, parts


def _fmt_rev(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:.2f}B"
    if v >= 1e6:
        return f"${v / 1e6:.0f}M"
    return f"${v:.0f}"


def _fetch_jin10_news(*, limit: int = 12) -> list[dict[str, Any]]:
    """金十数据市场快讯 — https://www.jin10.com/"""
    try:
        from jin10_flash import fetch_jin10_flash

        rows = fetch_jin10_flash(limit=min(limit, POLICY_NEWS_MAX))
        if rows:
            return rows
    except Exception:
        pass
    return []


def _merge_policy_news(
    fresh: list[dict[str, Any]],
    cached: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """合并新旧快讯，按时间倒序，最多 POLICY_NEWS_MAX 条。"""
    by_id: dict[str, dict[str, Any]] = {}
    for row in cached or []:
        rid = str(row.get("id") or "").strip()
        if rid:
            by_id[rid] = row
    for row in fresh:
        rid = str(row.get("id") or "").strip()
        if rid:
            by_id[rid] = row
    merged = list(by_id.values())

    def _sort_key(r: dict[str, Any]) -> float:
        pub = str(r.get("pubDate") or "")
        ts = _parse_pub_ts(pub)
        if ts:
            return ts
        return 0.0

    merged.sort(key=_sort_key, reverse=True)
    return merged[:POLICY_NEWS_MAX]


def _fetch_finance_news(client: httpx.Client, *, limit: int = 12) -> list[dict[str, Any]]:
    pool: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for label, url in FINANCE_RSS_FEEDS:
        try:
            r = client.get(url, timeout=20.0)
            if r.status_code != 200:
                continue
            for row in _parse_rss(r.text, limit=6):
                title = row["title"]
                key = re.sub(r"\W+", "", title.lower())[:80]
                if not key or key in seen_titles:
                    continue
                seen_titles.add(key)
                pool.append(
                    {
                        "id": f"news-{len(pool)}",
                        "label": label,
                        "source": label,
                        "title": title,
                        "titleZh": "",
                        "body": title,
                        "value": title[:48] + ("…" if len(title) > 48 else ""),
                        "sub": _relative_time(row["pubDate"]) or row["pubDate"][:12],
                        "link": row.get("link") or "",
                        "pubDate": row.get("pubDate") or "",
                        "_ts": _parse_pub_ts(row.get("pubDate") or ""),
                    }
                )
        except Exception:
            pass
        time.sleep(0.15)
    pool.sort(key=lambda x: x.get("_ts") or 0, reverse=True)
    try:
        from zone_translate import translate_to_zh

        for row in pool[: min(POLICY_NEWS_SHOW, limit)]:
            title = str(row.get("title") or "")
            title_zh = translate_to_zh(title, max_len=80)
            row["titleZh"] = title_zh
            row["body"] = title_zh
            row["value"] = title_zh if len(title_zh) <= 36 else f"{title_zh[:35]}…"
    except Exception:
        for row in pool[:limit]:
            title = str(row.get("title") or "")
            row["titleZh"] = _policy_title_zh(title)
            row["body"] = row["titleZh"]
            row["value"] = row["titleZh"]
    for row in pool:
        row.pop("_ts", None)
    return pool[:limit]


def build_policy_zone_payload() -> dict[str, Any]:
    upcoming: list[dict[str, str]] = []

    cached_payload: dict[str, Any] | None = None
    if POLICY_CACHE.exists():
        try:
            cached_payload = json.loads(POLICY_CACHE.read_text(encoding="utf-8"))
        except Exception:
            cached_payload = None
    cached_news = (cached_payload or {}).get("news") or (cached_payload or {}).get("items") or []

    news = _fetch_jin10_news(limit=POLICY_NEWS_MAX)
    if len(news) < POLICY_NEWS_SHOW:
        with httpx.Client(
            headers={"User-Agent": "Mozilla/5.0 (compatible; UStock/1.0)"},
            follow_redirects=True,
        ) as client:
            fallback = _fetch_finance_news(client, limit=10)
            seen = {re.sub(r"\W+", "", (x.get("title") or "").lower())[:80] for x in news}
            for row in fallback:
                key = re.sub(r"\W+", "", (row.get("title") or "").lower())[:80]
                if key and key not in seen:
                    news.append(row)
                    seen.add(key)
            upcoming = _fetch_fred_upcoming(client)
    elif _fred_api_key():
        with httpx.Client(
            headers={"User-Agent": "Mozilla/5.0 (compatible; UStock/1.0)"},
            follow_redirects=True,
        ) as client:
            upcoming = _fetch_fred_upcoming(client)

    news = _merge_policy_news(news, cached_news if isinstance(cached_news, list) else None)
    items = news[:POLICY_NEWS_MAX]
    headline = items[0] if items else None
    if not headline and upcoming:
        u = upcoming[0]
        headline = {
            "id": "macro-next",
            "label": "宏观",
            "title": u["titleZh"],
            "titleZh": u["titleZh"],
            "value": u["titleZh"],
            "sub": u["date"],
            "link": "",
        }

    fp = "|".join((x.get("title") or "") for x in items[:POLICY_NEWS_SHOW])

    try:
        from jin10_flash import sanitize_jin10_text

        def _clean_news_row(row: dict[str, Any]) -> dict[str, Any]:
            for key in ("title", "titleZh", "value", "body", "label"):
                if row.get(key):
                    row[key] = sanitize_jin10_text(str(row[key]))
            if not row.get("source"):
                row["source"] = row.get("label") or "财经快讯"
            if not row.get("body"):
                row["body"] = row.get("title") or row.get("titleZh") or ""
            return row

        items = [
            _clean_news_row(r)
            for r in items
            if sanitize_jin10_text(str(r.get("titleZh") or r.get("value") or ""))
        ][:POLICY_NEWS_MAX]
        if headline:
            headline = _clean_news_row(dict(headline))
    except Exception:
        pass

    payload = {
        "source": "快讯",
        "updated": datetime.now(timezone.utc).isoformat(),
        "fingerprint": str(hash(fp)),
        "headline": headline,
        "items": items,
        "news": items,
        "historyCount": len(items),
        "upcoming": upcoming[:4],
    }

    def _prefetch_full() -> None:
        for row in items[:POLICY_NEWS_PREFETCH_FULL]:
            rid = str(row.get("id") or "").strip()
            if rid:
                try:
                    get_flash_news_detail(rid)
                except Exception:
                    pass

    import threading

    threading.Thread(target=_prefetch_full, daemon=True).start()
    return payload


def _site_ticker_set() -> set[str]:
    """本站在线股票池（与首页列表一致）。"""
    out: set[str] = set()
    for path in (
        ROOT / "cache" / "live_market.json",
        ROOT / "us-narrative-market" / "public" / "stocks.json",
    ):
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            stocks = raw.get("stocks")
            if stocks is None and isinstance(raw.get("data"), dict):
                stocks = raw["data"].get("stocks")
            for s in stocks or []:
                tk = str(s.get("ticker") or "").strip().upper()
                if tk:
                    out.add(tk)
        except Exception:
            continue
        if out:
            break
    if not out:
        for fname in ("us_full_tickers.txt", "bh_us_stocks_tickers.txt"):
            fpath = ROOT / fname
            if not fpath.exists():
                continue
            for line in fpath.read_text(encoding="utf-8").splitlines():
                tk = line.strip().upper()
                if tk and not tk.startswith("#"):
                    out.add(tk)
            if out:
                break
    return out


def _when_label(d: date, today: date) -> str:
    diff = (d - today).days
    if diff == 0:
        return "今日"
    if diff == 1:
        return "明日"
    if diff < 7:
        return f"{diff} 天后"
    return d.strftime("%m/%d")


def _fetch_tv_earnings(*, horizon_days: int = 14, scan_limit: int = 80) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=horizon_days)
    payload = {
        "filter": [
            {"left": "market_cap_basic", "operation": "nempty"},
            {"left": "earnings_release_next_date", "operation": "nempty"},
            {"left": "earnings_release_next_date", "operation": "greater", "right": int(now.timestamp())},
            {"left": "earnings_release_next_date", "operation": "less", "right": int(end.timestamp())},
        ],
        "options": {"lang": "en"},
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": [
            "name",
            "earnings_release_next_date",
            "earnings_release_next_time",
            "earnings_per_share_forecast_next_fq",
            "earnings_per_share_fq",
            "earnings_per_share_forecast_fq",
            "revenue_forecast_next_fq",
            "revenue_fq",
            "revenue_forecast_fq",
            "market_cap_basic",
        ],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, scan_limit],
    }
    try:
        r = httpx.post(TV_SCAN_URL, json=payload, timeout=45.0)
        if r.status_code != 200:
            return []
        rows = r.json().get("data") or []
    except Exception:
        return []

    zh = _load_zh_names()
    today = date.today()
    by_day: dict[str, dict[str, Any]] = {}

    for row in rows:
        sym_full = str(row.get("s") or "")
        sym = sym_full.split(":")[-1].upper()
        dvals = row.get("d") or []
        if len(dvals) < 10:
            continue
        name_en = str(dvals[0] or sym)
        ts = int(dvals[1] or 0)
        if not ts:
            continue
        release_time = int(dvals[2]) if dvals[2] is not None else None
        eps_fc_next = float(dvals[3]) if dvals[3] is not None else None
        eps_act_last = float(dvals[4]) if dvals[4] is not None else None
        eps_fc_last = float(dvals[5]) if dvals[5] is not None else None
        rev_fc_next = float(dvals[6]) if dvals[6] is not None else None
        rev_act_last = float(dvals[7]) if dvals[7] is not None else None
        ed = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        mcap = float(dvals[9] or 0)
        name_zh = _resolve_name_zh(sym, name_en, zh)
        dedupe_key = f"{ed.isoformat()}:{sym}"
        highlight, summary, highlight_parts = _earnings_highlight(
            eps_forecast_next=eps_fc_next,
            eps_actual_last=eps_act_last,
            eps_forecast_last=eps_fc_last,
            rev_forecast_next=rev_fc_next,
            rev_actual_last=rev_act_last,
            release_time=release_time,
        )
        candidate = {
            "ticker": sym,
            "nameEn": name_en,
            "nameZh": name_zh,
            "date": ed.isoformat(),
            "when": _when_label(ed, today),
            "highlight": highlight,
            "highlightParts": highlight_parts,
            "summary": summary,
            "mcap": mcap,
        }
        prev = by_day.get(dedupe_key)
        if prev is not None:
            prev_zh = bool((prev.get("nameZh") or "").strip())
            cur_zh = bool(name_zh.strip())
            if not (mcap > prev["mcap"] or (cur_zh and not prev_zh)):
                continue
        by_day[dedupe_key] = candidate

    out = list(by_day.values())
    out.sort(key=lambda x: (x["date"], -x["mcap"]))
    return out


def build_earnings_zone_payload() -> dict[str, Any]:
    site = _site_ticker_set()
    rows = _fetch_tv_earnings()
    if site:
        rows = [r for r in rows if str(r.get("ticker") or "").upper() in site]
    today_s = date.today().isoformat()
    today_rows = [r for r in rows if r["date"] == today_s]
    today_count = len(today_rows)

    headline: dict[str, Any] | None = None
    if today_rows:
        top = max(today_rows, key=lambda x: x["mcap"])
        headline = {
            "ticker": top["ticker"],
            "nameZh": top.get("nameZh") or top["nameEn"],
            "nameEn": top["nameEn"],
            "when": "今日财报",
            "date": today_s,
        }
    elif rows:
        nxt = rows[0]
        headline = {
            "ticker": nxt["ticker"],
            "nameZh": nxt.get("nameZh") or nxt["nameEn"],
            "nameEn": nxt["nameEn"],
            "when": nxt["when"],
            "date": nxt["date"],
        }

    display = today_rows if today_rows else rows
    display = sorted(display, key=lambda x: -x["mcap"])

    return {
        "source": "TradingView",
        "updated": datetime.now(timezone.utc).isoformat(),
        "todayCount": today_count,
        "headline": headline,
        "items": display,
        "universeOnly": True,
        "universeCount": len(site),
    }


def _load_cached(
    path: Path,
    ttl: int,
    builder,
    *,
    refresh_after: int | None = None,
) -> dict[str, Any]:
    cached: dict[str, Any] | None = None
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("items") or raw.get("headline") or raw.get("upcoming"):
                cached = raw
        except Exception:
            pass

    def _refresh() -> None:
        data = builder()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        try:
            from zone_snapshots import sync_zone_snapshots

            sync_zone_snapshots()
        except Exception:
            pass

    import threading

    if cached is not None:
        age = time.time() - path.stat().st_mtime
        stale_at = refresh_after if refresh_after is not None else ttl
        if age >= stale_at:
            threading.Thread(target=_refresh, daemon=True).start()
        return cached
    data = builder()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


FLASH_FULL_CACHE = ROOT / "cache" / "flash_news_full"


def _fetch_rss_article_body(link: str, *, max_len: int = 8000) -> str:
    link = (link or "").strip()
    if not link.startswith("http"):
        return ""
    try:
        with httpx.Client(
            headers={"User-Agent": "Mozilla/5.0 (compatible; UStock/1.0)"},
            follow_redirects=True,
            timeout=18.0,
        ) as client:
            r = client.get(link)
            if r.status_code != 200:
                return ""
            text = r.text
    except Exception:
        return ""
    for pat in (
        r"<article[^>]*>([\s\S]*?)</article>",
        r'<div[^>]+class="[^"]*article[^"]*"[^>]*>([\s\S]*?)</div>',
        r"<description>([\s\S]*?)</description>",
    ):
        m = re.search(pat, text, re.I)
        if m:
            chunk = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
            chunk = re.sub(r"\s+", " ", chunk).strip()
            if len(chunk) > 80:
                return chunk[:max_len]
    plain = html.unescape(re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I))
    plain = re.sub(r"<style[\s\S]*?</style>", " ", plain, flags=re.I)
    plain = re.sub(r"<[^>]+>", " ", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain[:max_len] if plain else ""


def _policy_row_from_cache(news_id: str) -> dict[str, Any] | None:
    if not POLICY_CACHE.exists():
        return None
    try:
        payload = json.loads(POLICY_CACHE.read_text(encoding="utf-8"))
    except Exception:
        return None
    for key in ("news", "items"):
        for row in payload.get(key) or []:
            if str(row.get("id") or "") == news_id:
                return dict(row)
    return None


def get_flash_news_detail(news_id: str) -> dict[str, Any]:
    """快讯全文：金十实时拉取，RSS 尝试抓取链接正文。"""
    news_id = (news_id or "").strip()
    cached_path = FLASH_FULL_CACHE / f"{re.sub(r'[^a-zA-Z0-9._-]+', '_', news_id)}.json"
    if cached_path.exists():
        try:
            hit = json.loads(cached_path.read_text(encoding="utf-8"))
            if hit.get("titleZh") or hit.get("body"):
                return hit
        except Exception:
            pass

    row = _policy_row_from_cache(news_id) or {"id": news_id}
    source = str(row.get("source") or row.get("label") or "财经快讯").strip()
    title_zh = str(row.get("titleZh") or row.get("value") or "").strip()
    body = str(row.get("body") or row.get("title") or "").strip()
    sub = str(row.get("sub") or "").strip()

    if news_id.startswith("jin10-"):
        flash_id = str(row.get("flashId") or news_id.split("-", 1)[-1])
        try:
            from jin10_flash import fetch_jin10_flash_by_id, sanitize_jin10_text

            live = fetch_jin10_flash_by_id(flash_id)
            if live:
                source = str(live.get("source") or "金十数据")
                title_zh = sanitize_jin10_text(str(live.get("titleZh") or ""))
                body = sanitize_jin10_text(str(live.get("body") or ""))
                sub = str(live.get("sub") or sub)
        except Exception:
            pass
    elif row.get("link"):
        try:
            from jin10_flash import sanitize_jin10_text

            extra = _fetch_rss_article_body(str(row["link"]))
            if extra:
                body = sanitize_jin10_text(extra)
        except Exception:
            pass

    try:
        from jin10_flash import sanitize_jin10_text

        title_zh = sanitize_jin10_text(title_zh)
        body = sanitize_jin10_text(body)
    except Exception:
        pass

    if not title_zh:
        title_zh = body[:80] + ("…" if len(body) > 80 else "") if body else "快讯"
    if not body:
        body = title_zh

    out = {
        "id": news_id,
        "titleZh": title_zh,
        "body": body,
        "source": source or "财经快讯",
        "sub": sub,
        "value": row.get("value") or "",
    }
    FLASH_FULL_CACHE.mkdir(parents=True, exist_ok=True)
    try:
        cached_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return out


def load_policy_zone_cached() -> dict[str, Any]:
    return _load_cached(
        POLICY_CACHE,
        POLICY_CACHE_TTL,
        build_policy_zone_payload,
        refresh_after=POLICY_REFRESH_AFTER,
    )


def load_earnings_zone_cached() -> dict[str, Any]:
    return _load_cached(
        EARNINGS_CACHE,
        EARNINGS_CACHE_TTL,
        build_earnings_zone_payload,
        refresh_after=EARNINGS_REFRESH_AFTER,
    )
