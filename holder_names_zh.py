"""
机构股东英文名 → 财经媒体通用中文译名。
"""

from __future__ import annotations

import re

# 规范化后完全匹配
_EXACT: dict[str, str] = {
    "BLACKROCK": "贝莱德",
    "VANGUARD GROUP": "先锋集团",
    "STATE STREET": "道富集团",
    "FMR": "富达投资",
    "FIDELITY": "富达投资",
    "GEODE CAPITAL MANAGEMENT": "极德资本",
    "MORGAN STANLEY": "摩根士丹利",
    "JPMORGAN CHASE": "摩根大通",
    "INVESCO": "景顺投资",
    "PRICE T ROWE ASSOCIATES": "普信集团",
    "T ROWE PRICE": "普信集团",
    "CAPITAL WORLD INVESTORS": "资本集团",
    "CAPITAL RESEARCH GLOBAL INVESTORS": "资本集团",
    "CAPITAL INTERNATIONAL INVESTORS": "资本国际",
    "WELLINGTON MANAGEMENT": "威灵顿管理",
    "DIMENSIONAL FUND ADVISORS": "德明信基金",
    "BANK OF AMERICA": "美国银行",
    "NORGES BANK": "挪威央行",
    "GOLDMAN SACHS": "高盛集团",
    "AQR CAPITAL MANAGEMENT": "AQR资本管理",
    "UBS GROUP": "瑞银集团",
    "DODGE COX": "道奇与考克斯",
    "MASSACHUSETTS FINANCIAL SERVICES": "万际金融",
    "FRANKLIN RESOURCES": "富兰克林资源",
    "CHARLES SCHWAB INVESTMENT MANAGEMENT": "嘉信理财",
    "ROYAL BANK OF CANADA": "加拿大皇家银行",
    "ARROWSTREET CAPITAL": "Arrowstreet资本",
    "FIL": "盈丰财资",
    "BOSTON PARTNERS": "波士顿合伙人",
    "PRINCIPAL FINANCIAL GROUP": "信安金融集团",
    "FISHER ASSET MANAGEMENT": "费雪投资",
    "AMERICAN CENTURY COMPANIES": "美国世纪投资",
    "VAN ECK ASSOCIATES": "范达投资",
    "TWO SIGMA INVESTMENTS": "双西格玛投资",
    "BAILLIE GIFFORD": "柏基投资",
    "RENAISSANCE TECHNOLOGIES": "文艺复兴科技",
    "FIRST TRUST ADVISORS": "第一信托",
    "BANK OF MONTREAL": "蒙特利尔银行",
    "AMERIPRISE FINANCIAL": "阿默普莱斯金融",
    "BERKSHIRE HATHAWAY": "伯克希尔·哈撒韦",
    "NORTHERN TRUST": "北方信托",
    "DEUTSCHE BANK": "德意志银行",
    "CREDIT SUISSE": "瑞信",
    "BARCLAYS": "巴克莱",
    "HSBC": "汇丰控股",
    "BNP PARIBAS": "法国巴黎银行",
    "ALLIANZ": "安联集团",
    "MITSUBISHI UFJ": "三菱日联金融",
    "SUMITOMO MITSUI": "三井住友金融",
    "MIZUHO": "瑞穗金融",
    "SOFTBANK": "软银集团",
    "CITIGROUP": "花旗集团",
    "WELLS FARGO": "富国银行",
    "PNC FINANCIAL": "PNC金融",
    "US BANCORP": "美国合众银行",
    "TRUIST FINANCIAL": "Truist金融",
    "CAPITAL GROUP": "资本集团",
    "MAN GROUP": "英仕曼集团",
    "LEGAL GENERAL": "法通保险",
    "SCHRODERS": "施罗德投资",
    "EATON VANCE": "伊顿万斯",
    "JANUS HENDERSON": "骏利亨德森",
    "ALLIANCEBERNSTEIN": "联博控股",
    "MACKENZIE FINANCIAL": "麦肯锡金融",
    "SEI INVESTMENTS": "SEI投资",
    "TEACHER RETIREMENT SYSTEM OF TEXAS": "德克萨斯州教师退休系统",
    "CALIFORNIA PUBLIC EMPLOYEES": "加州公共雇员退休基金",
    "CALPERS": "加州公共雇员退休基金",
}

# 按优先级：更具体的模式在前
_SUBSTRING_RULES: list[tuple[str, str]] = [
    (r"BLACK\s*ROCK|BLACKROCK", "贝莱德"),
    (r"VANGUARD\s+PORTFOLIO", "先锋集团（组合管理）"),
    (r"VANGUARD\s+CAPITAL", "先锋集团（资本管理）"),
    (r"VANGUARD", "先锋集团"),
    (r"STATE\s+STREET", "道富集团"),
    (r"GEODE\s+CAPITAL", "极德资本"),
    (r"\bFMR\b|FIDELITY", "富达投资"),
    (r"JPMORGAN|JP\s+MORGAN", "摩根大通"),
    (r"MORGAN\s+STANLEY", "摩根士丹利"),
    (r"GOLDMAN\s+SACHS", "高盛集团"),
    (r"BANK\s+OF\s+AMERICA", "美国银行"),
    (r"WELLS\s+FARGO", "富国银行"),
    (r"CITIGROUP|CITI\b", "花旗集团"),
    (r"INVESCO", "景顺投资"),
    (r"T\.?\s*ROWE\s+PRICE|PRICE\s+T\s+ROWE", "普信集团"),
    (r"CAPITAL\s+(RESEARCH|WORLD|INTERNATIONAL)", "资本集团"),
    (r"WELLINGTON\s+MANAGEMENT", "威灵顿管理"),
    (r"DIMENSIONAL\s+FUND", "德明信基金"),
    (r"NORGES\s+BANK", "挪威央行"),
    (r"UBS\b", "瑞银集团"),
    (r"AQR\s+CAPITAL", "AQR资本管理"),
    (r"DODGE\s*&\s*COX", "道奇与考克斯"),
    (r"FRANKLIN\s+RESOURCES", "富兰克林资源"),
    (r"SCHWAB", "嘉信理财"),
    (r"ROYAL\s+BANK\s+OF\s+CANADA", "加拿大皇家银行"),
    (r"BANK\s+OF\s+MONTREAL", "蒙特利尔银行"),
    (r"RENAISSANCE\s+TECH", "文艺复兴科技"),
    (r"BAILLIE\s+GIFFORD", "柏基投资"),
    (r"TWO\s+SIGMA", "双西格玛投资"),
    (r"FIRST\s+TRUST", "第一信托"),
    (r"AMERIPRISE", "阿默普莱斯金融"),
    (r"BERKSHIRE\s+HATHAWAY", "伯克希尔·哈撒韦"),
    (r"NORTHERN\s+TRUST", "北方信托"),
    (r"DEUTSCHE\s+BANK", "德意志银行"),
    (r"BARCLAYS", "巴克莱"),
    (r"\bHSBC\b", "汇丰控股"),
    (r"BNP\s+PARIBAS", "法国巴黎银行"),
    (r"FISHER\s+ASSET", "费雪投资"),
    (r"AMERICAN\s+CENTURY", "美国世纪投资"),
    (r"VAN\s+ECK", "范达投资"),
    (r"PRINCIPAL\s+FINANCIAL", "信安金融集团"),
    (r"MASSACHUSETTS\s+FINANCIAL", "万际金融"),
    (r"ARROWSTREET", "Arrowstreet资本"),
    (r"BOSTON\s+PARTNERS", "波士顿合伙人"),
    (r"MAN\s+GROUP", "英仕曼集团"),
    (r"SCHRODERS", "施罗德投资"),
    (r"ALLIANCE\s*BERNSTEIN", "联博控股"),
    (r"JANUS\s+HENDERSON", "骏利亨德森"),
    (r"EATON\s+VANCE", "伊顿万斯"),
    (r"LEGAL\s+&\s+GENERAL|LEGAL\s+GENERAL", "法通保险"),
    (r"TEACHER\s+RETIREMENT.*TEXAS", "德克萨斯州教师退休系统"),
    (r"CALPERS|CALIFORNIA\s+PUBLIC\s+EMPLOYEES", "加州公共雇员退休基金"),
    (r"SUSQUEHANNA", "萨斯奎哈纳"),
    (r"MILLENNIUM\s+MANAGEMENT", "千禧管理"),
    (r"CITADEL", "城堡投资"),
    (r"ELLIOTT\s+MANAGEMENT", "埃利奥特管理"),
    (r"BRIDGEWATER", "桥水基金"),
    (r"DE\s+SHAW", "德劭集团"),
    (r"POINT72", "Point72资产"),
    (r"MILLENNIUM", "千禧管理"),
    (r"SUSQUEHANNA", "萨斯奎哈纳国际"),
    (r"INTERNATIONAL\s+BUSINESS\s+MACHINES", "IBM"),
]


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _normalize_key(name: str) -> str:
    n = (name or "").upper()
    n = re.sub(r"[,./\\()]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    for suf in (
        " INC",
        " CORP",
        " LLC",
        " LLP",
        " LP",
        " LTD",
        " CO",
        " PLC",
        " AG",
        " SA",
        " NV",
        " GROUP",
    ):
        if n.endswith(suf):
            n = n[: -len(suf)].strip()
    return n


def translate_holder_name(name_en: str) -> str:
    """机构英文名 → 标准中文名；已是中文则原样返回。"""
    raw = (name_en or "").strip()
    if not raw or _has_cjk(raw):
        return raw

    key = _normalize_key(raw)
    if key in _EXACT:
        return _EXACT[key]

    # 去掉常见法律后缀后再试
    for part in re.split(r"\s+", key):
        if part in _EXACT:
            return _EXACT[part]

    upper = raw.upper()
    for pattern, zh in _SUBSTRING_RULES:
        if re.search(pattern, upper, re.I):
            return zh

    # 短名兜底
    if "MANAGEMENT" in key or "ADVISORS" in key or "CAPITAL" in key:
        base = re.sub(
            r"\b(INC|CORP|LLC|LLP|LP|LTD|CO|GROUP|MANAGEMENT|ADVISORS|CAPITAL|INVESTMENT|FINANCIAL|SERVICES)\b",
            "",
            key,
        ).strip()
        base = re.sub(r"\s+", " ", base)
        if 2 <= len(base) <= 24:
            return f"{base.title()}（机构）"

    return raw


def localize_holder_row(holder: dict) -> dict:
    en = str(holder.get("nameEn") or holder.get("name") or "").strip()
    if not holder.get("nameEn") and en and not _has_cjk(en):
        holder["nameEn"] = en
    holder["name"] = translate_holder_name(en or holder.get("name", ""))
    return holder


def localize_shareholders_data(data: dict) -> dict:
    for h in data.get("holders") or []:
        if isinstance(h, dict):
            localize_holder_row(h)
    return data
