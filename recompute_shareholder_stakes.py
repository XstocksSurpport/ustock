#!/usr/bin/env python3
"""重算 cache/shareholders 中缺失的持股比例。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from stock_holders import (  # noqa: E402
    SHAREHOLDERS_DIR,
    apply_stake_percentages,
    save_shareholders_cache,
    sync_all_shareholders_to_public,
)


def main() -> None:
    fixed = 0
    for path in sorted(SHAREHOLDERS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        holders = data.get("holders") or []
        if not holders:
            continue
        data = apply_stake_percentages(data)
        save_shareholders_cache(data)
        fixed += 1
    sync_all_shareholders_to_public()
    print(f"已更新 {fixed} 只股票（中文机构名 + 持股比例）", flush=True)


if __name__ == "__main__":
    main()
