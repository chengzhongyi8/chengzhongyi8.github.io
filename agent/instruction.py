#!/usr/bin/env python3
"""Natural-language instruction boundary for future Codex integration.

The initial release records an instruction as a reviewable draft. A future
provider can implement `apply_instruction` and write only the requested content
files; the workflow will still run the same checks and auto-merge only after a
successful self-review.
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", required=True)
    parser.add_argument("--report-path", type=Path, required=True)
    args = parser.parse_args()
    instruction = args.instruction.strip()
    categories = []
    mapping = {
        "research": ("Research", "研究"),
        "projects": ("Projects", "项目"),
        "awards": ("Awards", "奖"),
        "activities": ("Activities", "活动", "动态"),
        "cv": ("CV", "简历"),
    }
    lower = instruction.lower()
    for category, words in mapping.items():
        if any(word.lower() in lower for word in words):
            categories.append(category)
    args.report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Natural-language instruction draft — {dt.date.today().isoformat()}",
        "",
        "当前工作流已接收该指令，但尚未启用外部 LLM/Codex provider，因此没有直接修改网站内容。",
        "",
        f"- 识别的内容类别：{', '.join(categories) if categories else '未识别'}",
        f"- 原始指令：{instruction}",
        "",
        "后续接入 Codex provider 后，可在此接口生成内容补丁；补丁仍需经过构建、链接和一致性检查。",
        "",
    ]
    args.report_path.write_text("\n".join(lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    main()
