#!/usr/bin/env python3
"""Update the date shown in the site's footer for both locales."""
from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def update(path: Path, value: str) -> bool:
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(r'(?m)^last_updated\s*=\s*"[^"]*"\s*$', f'last_updated = "{value}"', text, count=1)
    if count != 1:
        raise RuntimeError(f"未找到 last_updated：{path}")
    if updated != text:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="ISO date, default: today")
    args = parser.parse_args()
    value = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    changed = []
    if update(ROOT / "content" / "config.toml", f"{value.strftime('%B')} {value.day}, {value.year}"):
        changed.append("content/config.toml")
    if update(ROOT / "content_zh" / "config.toml", f"{value.year}年{value.month}月{value.day}日"):
        changed.append("content_zh/config.toml")
    print(f"updated: {', '.join(changed) if changed else 'no changes'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
