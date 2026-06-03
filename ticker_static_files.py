"""静态 JSON 文件名：与 ticker 对应，规避 Windows 保留设备名。"""
from __future__ import annotations

import re

_WIN_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def ticker_json_basename(ticker: str) -> str:
    safe = re.sub(r"[^\w.-]", "_", ticker.upper().strip())
    if safe in _WIN_RESERVED:
        return f"_{safe}.json"
    return f"{safe}.json"
