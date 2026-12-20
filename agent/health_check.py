#!/usr/bin/env python3
"""Static-site and content consistency checks for Academic Homepage Agent."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
URL_RE = re.compile(r"https?://[^\s\"'<>)}\]]+")
ASSET_RE = re.compile(r"(?:image|images|preview)\s*=\s*[\"{]([^\"}]+)")


def load_agent_config() -> dict[str, Any]:
    path = ROOT / "agent" / "config.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def load_toml(path: Path) -> dict[str, Any] | None:
    try:
        import tomllib  # type: ignore
    except ModuleNotFoundError:
        try:
            import tomli as tomllib  # type: ignore
        except ModuleNotFoundError:
            return None
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except Exception:
        return None


def check_bibtex() -> tuple[list[str], list[str]]:
    from sync import parse_bibtex, normalize_doi, normalize_title  # type: ignore

    errors: list[str] = []
    warnings: list[str] = []
    path = ROOT / "content" / "publications.bib"
    try:
        entries, _ = parse_bibtex(path)
    except Exception as exc:
        return [f"BibTeX 解析失败：{exc}"], warnings
    dois = [normalize_doi(e.get("doi")) for e in entries if e.get("doi")]
    titles = [normalize_title(e.get("title")) for e in entries if e.get("title")]
    for doi, count in Counter(dois).items():
        if doi and count > 1:
            errors.append(f"重复 DOI：{doi}")
    for title, count in Counter(titles).items():
        if title and count > 1:
            errors.append(f"重复标题：{title}")
    for entry in entries:
        if not entry.get("title") or not entry.get("author") or not entry.get("year"):
            errors.append(f"论文 `{entry.key}` 缺少 title、author 或 year")
        journal = entry.get("journal").lower()
        if any(token in journal for token in ("under review", "in revision", "submitted")) and entry.get("doi"):
            warnings.append(f"`{entry.key}` 仍带审稿状态文字但已有 DOI，请确认是否已正式发表。")
    return errors, warnings


def check_toml_and_routes() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    config_path = ROOT / "content" / "config.toml"
    config = load_toml(config_path)
    if config is None:
        warnings.append("当前 Python 环境没有可用的 TOML 解析器，跳过 TOML 结构检查。")
        return errors, warnings
    for path in [ROOT / "content" / "config.toml", *sorted((ROOT / "content").glob("*.toml")), *sorted((ROOT / "content_zh").glob("*.toml"))]:
        if load_toml(path) is None:
            errors.append(f"TOML 解析失败：{path.relative_to(ROOT)}")
    for nav in config.get("navigation", []):
        target = nav.get("target")
        if not target:
            continue
        route = OUT / target / "index.html"
        if target == "about":
            route = OUT / "index.html"
        if not route.exists():
            errors.append(f"导航目标缺少构建页面：{target}")
    return errors, warnings


def check_assets() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not (ROOT / "public" / "citation_map.html").exists():
        errors.append("缺少引用地图：public/citation_map.html")
    paths = list((ROOT / "content").glob("*.toml")) + list((ROOT / "content_zh").glob("*.toml")) + [ROOT / "content" / "publications.bib"]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for asset in ASSET_RE.findall(text):
            if asset.startswith("http"):
                continue
            relative_asset = asset.lstrip("/")
            if path.name == "publications.bib":
                candidate = ROOT / "public" / "papers" / relative_asset
            else:
                candidate = ROOT / "public" / relative_asset
            if not candidate.exists():
                errors.append(f"资源不存在：{path.relative_to(ROOT)} -> {asset}")
    return errors, warnings


def check_internal_links() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not OUT.exists():
        return ["找不到 out/，请先执行 npm run build"], warnings
    for html in OUT.rglob("*.html"):
        text = html.read_text(encoding="utf-8", errors="ignore")
        if "Application error" in text or "NEXT_NOT_FOUND" in text:
            errors.append(f"页面包含 Next.js 错误文本：{html.relative_to(OUT)}")
        for raw in re.findall(r"(?:href|src)=['\"]([^'\"]+)", text):
            if not raw.startswith("/") or raw.startswith("//") or raw.startswith("/#"):
                continue
            path_part = raw.split("?", 1)[0].split("#", 1)[0]
            path_part = urllib.parse.unquote(path_part)
            target = OUT / path_part.lstrip("/")
            candidates = [target]
            if path_part.endswith("/"):
                candidates.insert(0, target / "index.html")
            elif target.suffix == "":
                candidates.insert(0, target / "index.html")
            if not any(candidate.exists() for candidate in candidates):
                errors.append(f"内部链接失效：{html.relative_to(OUT)} -> {raw}")
    return errors, warnings


def check_external_links(network: bool) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not network:
        warnings.append("未执行外部链接访问检查（使用 --network 才会检查）。")
        return errors, warnings
    files = list((ROOT / "content").rglob("*")) + list((ROOT / "content_zh").rglob("*"))
    urls: set[str] = set()
    known_external_issues = set(load_agent_config().get("known_external_issues", []))
    for path in files:
        if path.is_file() and path.suffix.lower() in {".bib", ".toml", ".md"}:
            urls.update(URL_RE.findall(path.read_text(encoding="utf-8", errors="ignore")))
    for url in sorted(url.rstrip(".,;:") for url in urls):
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "AcademicHomepageAgent/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.status >= 400:
                    errors.append(f"外部链接返回 {response.status}：{url}")
        except urllib.error.HTTPError as exc:
            if exc.code in {403, 405, 429}:
                warnings.append(f"外部链接拒绝自动 HEAD 检查（{exc.code}）：{url}")
            elif exc.code >= 400:
                message = f"外部链接返回 {exc.code}：{url}"
                if url in known_external_issues or exc.code >= 500:
                    warnings.append(f"已知外部链接问题（未阻塞部署）：{message}")
                else:
                    errors.append(message)
        except Exception as exc:
            warnings.append(f"外部链接暂时无法验证：{url}（{exc}）")
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--network", action="store_true", help="访问外部链接")
    parser.add_argument("--report-path", type=Path)
    args = parser.parse_args()
    errors: list[str] = []
    warnings: list[str] = []
    for checker in (check_bibtex, check_toml_and_routes, check_assets, check_internal_links):
        check_errors, check_warnings = checker()
        errors.extend(check_errors)
        warnings.extend(check_warnings)
    check_errors, check_warnings = check_external_links(args.network)
    errors.extend(check_errors)
    warnings.extend(check_warnings)
    result = {"date": dt.date.today().isoformat(), "errors": errors, "warnings": warnings, "passed": not errors}
    report = [f"# Academic Homepage Agent health check — {result['date']}", "", f"- 结果：{'通过' if result['passed'] else '失败'}", f"- 错误：{len(errors)}", f"- 警告：{len(warnings)}", ""]
    if errors:
        report += ["## 错误", ""] + [f"- {item}" for item in errors] + [""]
    if warnings:
        report += ["## 警告", ""] + [f"- {item}" for item in warnings] + [""]
    report_text = "\n".join(report)
    if args.report_path:
        args.report_path.parent.mkdir(parents=True, exist_ok=True)
        args.report_path.write_text(report_text, encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
