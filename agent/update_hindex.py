#!/usr/bin/env python3
"""Update the English and Chinese About titles with the current OpenAlex H-index."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "agent" / "config.json"


def fetch_h_index(orcid: str, timeout: int, user_agent: str) -> int:
    url = f"https://api.openalex.org/authors/orcid:{orcid}"
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    value = ((data.get("summary_stats") or {}).get("h_index"))
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("OpenAlex returned no valid summary_stats.h_index")
    return value


def update_title(path: Path, label: str, h_index: int) -> bool:
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'(?m)^title = "' + re.escape(label) + r'(?: · H-index \d+)?"$',
        f'title = "{label} · H-index {h_index}"',
        text,
    )
    if count != 2:
        raise RuntimeError(f"未找到页面标题：{path}")
    if updated != text:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    try:
        h_index = fetch_h_index(
            config["orcid"],
            int(config.get("request_timeout_seconds", 30)),
            config.get("user_agent", "AcademicHomepageAgent/1.0"),
        )
        changed = []
        if update_title(ROOT / "content" / "about.toml", "About", h_index):
            changed.append("content/about.toml")
        if update_title(ROOT / "content_zh" / "about.toml", "关于我", h_index):
            changed.append("content_zh/about.toml")
        print(f"OpenAlex H-index: {h_index}; updated: {', '.join(changed) if changed else 'no changes'}")
    except (OSError, ValueError, urllib.error.URLError, KeyError) as exc:
        print(f"OpenAlex H-index update skipped: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
