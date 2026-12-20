#!/usr/bin/env python3
"""Synchronize publications from ORCID, OpenAlex and Crossref.

The synchronizer is deliberately conservative: ORCID/OpenAlex identity is used
for discovery, DOI is the primary merge key, and an existing BibTeX author field
is never overwritten. The script can run without network access and will emit a
report describing what could not be verified.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "agent" / "config.json"
DEFAULT_OVERRIDES = ROOT / "agent" / "author_overrides.json"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"\\[a-zA-Z]+\s*", "", text)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(value: str) -> str:
    value = clean(value).strip().lower()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value)
    value = value.removeprefix("doi:").strip()
    return value.rstrip(" .;,")


def normalize_title(value: str) -> str:
    value = clean(value).lower()
    return re.sub(r"[^a-z0-9]+", "", value)


def slug(value: str) -> str:
    words = re.findall(r"[a-z0-9]+", clean(value).lower())
    return "".join(words[:4]) or "paper"


def parse_date(value: Any) -> tuple[int | None, int | None, int | None]:
    if not isinstance(value, dict):
        return None, None, None
    year = value.get("year")
    month = value.get("month")
    day = value.get("day")
    if isinstance(year, dict):
        year = year.get("value")
    if isinstance(month, dict):
        month = month.get("value")
    if isinstance(day, dict):
        day = day.get("value")
    if isinstance(value.get("date-parts"), list) and value.get("date-parts"):
        parts = value["date-parts"][0]
        year = year or (parts[0] if len(parts) > 0 else None)
        month = month or (parts[1] if len(parts) > 1 else None)
        day = day or (parts[2] if len(parts) > 2 else None)
    try:
        year = int(year) if year is not None else None
    except (TypeError, ValueError):
        year = None
    try:
        month = int(month) if month is not None else None
    except (TypeError, ValueError):
        month = None
    try:
        day = int(day) if day is not None else None
    except (TypeError, ValueError):
        day = None
    return year, month, day


@dataclass
class BibEntry:
    entry_type: str
    key: str
    fields: OrderedDict[str, str]
    raw: str = ""

    def get(self, key: str) -> str:
        return self.fields.get(key.lower(), "")

    def set(self, key: str, value: str) -> None:
        self.fields[key.lower()] = value

    def render(self) -> str:
        lines = [f"@{self.entry_type}{{{self.key},"]
        items = list(self.fields.items())
        for index, (key, value) in enumerate(items):
            comma = "," if index < len(items) - 1 else ""
            lines.append(f"{key} = {{{value}}}{comma}")
        lines.append("}")
        return "\n".join(lines)


def scan_balanced(text: str, start: int, opening: str = "{", closing: str = "}") -> int:
    depth = 0
    in_quote = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"' and opening == '{':
            in_quote = not in_quote
        if in_quote:
            continue
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return index
    raise ValueError("Unbalanced BibTeX entry")


def split_entries(text: str) -> list[str]:
    starts = list(re.finditer(r"(?m)^\s*@", text))
    entries: list[str] = []
    for match in starts:
        start = match.start()
        brace = text.find("{", start)
        if brace == -1:
            continue
        end = scan_balanced(text, brace) + 1
        entries.append(text[start:end].strip())
    return entries


def parse_bib_entry(raw: str) -> BibEntry:
    header = re.match(r"@([^\s{]+)\s*\{\s*([^,]+)\s*,", raw, re.S)
    if not header:
        raise ValueError(f"Invalid BibTeX header: {raw[:40]}")
    entry_type, key = header.group(1).strip(), header.group(2).strip()
    body_start = header.end()
    body_end = len(raw) - 1
    body = raw[body_start:body_end]
    fields: OrderedDict[str, str] = OrderedDict()
    index = 0
    while index < len(body):
        while index < len(body) and body[index] in " \t\r\n,":
            index += 1
        if index >= len(body):
            break
        key_match = re.match(r"([A-Za-z][A-Za-z0-9_-]*)\s*=\s*", body[index:])
        if not key_match:
            break
        field_key = key_match.group(1).lower()
        index += key_match.end()
        if index >= len(body):
            fields[field_key] = ""
            break
        if body[index] == "{":
            end = scan_balanced(body, index)
            value = body[index + 1:end]
            index = end + 1
        elif body[index] == '"':
            end = index + 1
            escaped = False
            while end < len(body):
                if escaped:
                    escaped = False
                elif body[end] == "\\":
                    escaped = True
                elif body[end] == '"':
                    break
                end += 1
            value = body[index + 1:end]
            index = min(end + 1, len(body))
        else:
            end = index
            while end < len(body) and body[end] not in ",\n":
                end += 1
            value = body[index:end].strip()
            index = end
        fields[field_key] = clean(value)
    return BibEntry(entry_type, key, fields, raw)


def parse_bibtex(path: Path) -> tuple[list[BibEntry], str]:
    text = path.read_text(encoding="utf-8")
    return [parse_bib_entry(raw) for raw in split_entries(text)], text


@dataclass
class Candidate:
    title: str
    year: int | None = None
    month: int | None = None
    day: int | None = None
    doi: str = ""
    journal: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    authors: list[str] = field(default_factory=list)
    citations: int | None = None
    source: set[str] = field(default_factory=set)
    url: str = ""
    confidence: str = "high"
    warnings: list[str] = field(default_factory=list)

    def merge(self, other: "Candidate") -> None:
        self.source |= other.source
        for attr in ("title", "journal", "volume", "issue", "pages", "doi", "url"):
            if not getattr(self, attr) and getattr(other, attr):
                setattr(self, attr, getattr(other, attr))
        for attr in ("year", "month", "day"):
            if getattr(self, attr) is None and getattr(other, attr) is not None:
                setattr(self, attr, getattr(other, attr))
        if self.citations is None and other.citations is not None:
            self.citations = other.citations
        if len(other.authors) > len(self.authors):
            self.authors = other.authors
        self.warnings.extend(x for x in other.warnings if x not in self.warnings)

    @property
    def normalized_title(self) -> str:
        return normalize_title(self.title)


class Fetcher:
    def __init__(self, config: dict[str, Any], offline: bool = False) -> None:
        self.config = config
        self.offline = offline
        self.errors: list[str] = []
        self.headers = {
            "User-Agent": config.get("user_agent", "AcademicHomepageAgent/1.0"),
            "Accept": "application/json",
        }

    def get_json(self, url: str, accept: str = "application/json") -> dict[str, Any] | None:
        if self.offline:
            return None
        request = urllib.request.Request(url, headers={**self.headers, "Accept": accept})
        try:
            with urllib.request.urlopen(request, timeout=int(self.config.get("request_timeout_seconds", 30))) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            self.errors.append(f"{url}: {exc}")
            return None

    def orcid(self, orcid: str) -> list[Candidate]:
        url = f"https://pub.orcid.org/v3.0/{urllib.parse.quote(orcid)}/works"
        data = self.get_json(url, "application/vnd.orcid+json")
        if not data:
            return []
        candidates: list[Candidate] = []
        for group in data.get("group", []):
            summary = (group.get("work-summary") or [{}])[0]
            title = clean(((summary.get("title") or {}).get("title") or {}).get("value"))
            if not title:
                continue
            external_ids = ((summary.get("external-ids") or {}).get("external-id")) or []
            doi = ""
            for external in external_ids:
                if external.get("external-id-type", "").lower() == "doi":
                    doi = normalize_doi(external.get("external-id-value", ""))
                    break
            year, month, day = parse_date(summary.get("publication-date") or {})
            journal = clean(((summary.get("journal-title") or {}).get("value")))
            candidates.append(Candidate(title=title, year=year, month=month, day=day, doi=doi, journal=journal, source={"ORCID"}, url=f"https://doi.org/{doi}" if doi else ""))
        return candidates

    def openalex(self, orcid: str) -> list[Candidate]:
        author_url = f"https://api.openalex.org/authors/orcid:{urllib.parse.quote(orcid)}"
        author = self.get_json(author_url)
        if not author or not author.get("id"):
            return []
        author_id = author["id"].rsplit("/", 1)[-1]
        params = urllib.parse.urlencode({"filter": f"author.id:{author_id}", "per-page": self.config.get("max_openalex_works", 200), "sort": "publication_date:desc"})
        data = self.get_json(f"https://api.openalex.org/works?{params}")
        if not data:
            return []
        candidates: list[Candidate] = []
        for work in data.get("results", []):
            title = clean(work.get("title"))
            if not title:
                continue
            biblio = work.get("biblio") or {}
            primary = work.get("primary_location") or {}
            source = primary.get("source") or {}
            doi = normalize_doi(work.get("doi", ""))
            authors = [clean((a.get("author") or {}).get("display_name")) for a in work.get("authorships", [])]
            authors = [a for a in authors if a]
            cited_by_count = work.get("cited_by_count")
            try:
                cited_by_count = int(cited_by_count) if cited_by_count is not None else None
            except (TypeError, ValueError):
                cited_by_count = None
            candidates.append(Candidate(title=title, year=work.get("publication_year"), doi=doi, journal=clean(source.get("display_name")), volume=clean(biblio.get("volume")), issue=clean(biblio.get("issue")), pages=clean(biblio.get("first_page")) + (f"-{clean(biblio.get('last_page'))}" if biblio.get("last_page") else ""), authors=authors, citations=cited_by_count, source={"OpenAlex"}, url=f"https://doi.org/{doi}" if doi else clean(work.get("landing_page_url"))))
        return candidates

    def crossref(self, doi: str) -> Candidate | None:
        doi = normalize_doi(doi)
        if not doi:
            return None
        mailto = self.config.get("crossref_mailto")
        query = f"?mailto={urllib.parse.quote(mailto)}" if mailto else ""
        data = self.get_json(f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}{query}")
        item = (data or {}).get("message")
        if not isinstance(item, dict):
            return None
        date = item.get("published-print") or item.get("published-online") or item.get("issued") or {}
        year, month, day = parse_date(date)
        authors = []
        for author in item.get("author", []):
            given = clean(author.get("given"))
            family = clean(author.get("family"))
            name = " ".join(x for x in (given, family) if x)
            if name:
                authors.append(name)
        pages = clean(item.get("page")) or clean(item.get("article-number"))
        return Candidate(title=clean((item.get("title") or [""])[0]), year=year, month=month, day=day, doi=doi, journal=clean((item.get("container-title") or [""])[0]), volume=clean(item.get("volume")), issue=clean(item.get("issue")), pages=pages, authors=authors, source={"Crossref"}, url=f"https://doi.org/{doi}")


def merge_candidates(candidates: Iterable[Candidate]) -> list[Candidate]:
    merged: list[Candidate] = []
    by_doi: dict[str, Candidate] = {}
    by_title: dict[str, Candidate] = {}
    for candidate in candidates:
        if not candidate.title:
            continue
        doi = normalize_doi(candidate.doi)
        title = candidate.normalized_title
        existing = by_doi.get(doi) if doi else by_title.get(title)
        if existing is None and title:
            existing = by_title.get(title)
        if existing is None:
            candidate.doi = doi
            merged.append(candidate)
        else:
            existing.merge(candidate)
        target = existing or candidate
        if doi:
            by_doi[doi] = target
        if title:
            by_title[title] = target
    return merged


def field_value(value: str) -> str:
    return clean(value)


def find_match(entry: BibEntry, candidates: list[Candidate]) -> Candidate | None:
    doi = normalize_doi(entry.get("doi"))
    title = normalize_title(entry.get("title"))
    if doi:
        for candidate in candidates:
            if candidate.doi and normalize_doi(candidate.doi) == doi:
                return candidate
    if title:
        exact = [c for c in candidates if c.normalized_title == title]
        if len(exact) == 1:
            return exact[0]
    return None


def existing_key(entry: BibEntry, used: set[str]) -> str:
    base = f"{slug(entry.get('title'))}{entry.get('year') or 'paper'}"
    key = base
    suffix = 2
    while key in used:
        key = f"{base}{suffix}"
        suffix += 1
    used.add(key)
    return key


def apply_candidate(entry: BibEntry, candidate: Candidate) -> list[str]:
    changes: list[str] = []
    old_status = entry.get("journal").lower()
    status_like = any(token in old_status for token in ("under review", "in revision", "submitted", "under review"))
    fields: list[tuple[str, str, bool]] = [
        ("doi", normalize_doi(candidate.doi), True),
        ("url", candidate.url, True),
        ("journal", candidate.journal, status_like),
        ("volume", candidate.volume, False),
        ("number", candidate.issue, False),
        ("pages", candidate.pages, False),
        ("year", str(candidate.year) if candidate.year else "", False),
        ("month", str(candidate.month) if candidate.month else "", False),
        ("citations", str(candidate.citations) if candidate.citations is not None else "", True),
        ("citation_source", "OpenAlex" if candidate.citations is not None else "", True),
        ("citation_updated", dt.date.today().isoformat() if candidate.citations is not None else "", True),
    ]
    for key, value, replace in fields:
        if not value:
            continue
        current = entry.get(key)
        if not current or (replace and current != value):
            entry.set(key, value)
            changes.append(f"{key}: {current or 'missing'} → {value}")
    if status_like and candidate.doi:
        note = entry.get("note")
        if note and "automatically" not in note.lower():
            entry.set("note", f"{note}; publication metadata verified by ORCID/OpenAlex/Crossref")
            changes.append("note: publication metadata verification appended")
    return changes


def new_entry(candidate: Candidate, used: set[str], overrides: dict[str, Any]) -> BibEntry:
    key = f"{slug(candidate.authors[0] if candidate.authors else 'cheng')}{candidate.year or 'paper'}{slug(candidate.title)[:18]}"
    key = re.sub(r"[^a-z0-9]+", "", key.lower()) or "newpaper"
    base = key
    suffix = 2
    while key in used:
        key = f"{base}{suffix}"
        suffix += 1
    used.add(key)
    doi = normalize_doi(candidate.doi)
    author = " and ".join(candidate.authors)
    override = overrides.get("by_doi", {}).get(doi) or overrides.get("by_title", {}).get(normalize_title(candidate.title))
    if override:
        author = override
    fields: OrderedDict[str, str] = OrderedDict()
    fields["title"] = candidate.title
    fields["author"] = author or "Zhongyi Cheng"
    if candidate.year:
        fields["year"] = str(candidate.year)
    if candidate.journal:
        fields["journal"] = candidate.journal
    if candidate.volume:
        fields["volume"] = candidate.volume
    if candidate.issue:
        fields["number"] = candidate.issue
    if candidate.pages:
        fields["pages"] = candidate.pages
    if doi:
        fields["doi"] = doi
        fields["url"] = candidate.url or f"https://doi.org/{doi}"
    if candidate.citations is not None:
        fields["citations"] = str(candidate.citations)
        fields["citation_source"] = "OpenAlex"
        fields["citation_updated"] = dt.date.today().isoformat()
    fields["keywords"] = ""
    if not override:
        fields["note"] = "Automatically discovered; author-role markers should be checked in agent/author_overrides.json"
    return BibEntry("article", key, fields)


def markdown_report(date: str, source_count: dict[str, int], changes: list[dict[str, Any]], warnings: list[str], errors: list[str], offline: bool) -> str:
    lines = [f"# Academic Homepage Agent report — {date}", "", "## 执行摘要", ""]
    lines.append("- 运行模式：离线模拟" if offline else "- 运行模式：在线同步")
    lines.append(f"- ORCID 候选：{source_count.get('ORCID', 0)}；OpenAlex 候选：{source_count.get('OpenAlex', 0)}；合并后候选：{source_count.get('merged', 0)}")
    lines.append(f"- 变更记录：{len(changes)}")
    lines.append("")
    if changes:
        lines += ["## 变更", ""]
        for item in changes:
            lines.append(f"### {item['kind']}: `{item['key']}`")
            lines.append(f"- 标题：{item['title']}")
            for change in item.get("changes", []):
                lines.append(f"- {change}")
            if item.get("sources"):
                lines.append(f"- 来源：{', '.join(sorted(item['sources']))}")
            lines.append("")
    else:
        lines += ["## 变更", "", "本次没有可安全合并的内容变更。", ""]
    if warnings:
        lines += ["## 需要人工关注", ""]
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")
    if errors:
        lines += ["## 数据源错误", ""]
        lines.extend(f"- {error}" for error in errors)
        lines.append("")
    lines += ["## 审核规则", "", "本报告由确定性校验生成：已有作者字段和作者标记不会被 API 覆盖；DOI 是首选匹配键；同名或标题冲突不会自动收录。"]
    return "\n".join(lines) + "\n"


def synchronize(config: dict[str, Any], overrides: dict[str, Any], apply: bool, offline: bool, report_path: Path) -> int:
    publications_path = ROOT / config.get("publications_file", "content/publications.bib")
    entries, original = parse_bibtex(publications_path)
    fetcher = Fetcher(config, offline=offline)
    candidates = fetcher.orcid(config["orcid"]) + fetcher.openalex(config["orcid"])
    merged = merge_candidates(candidates)
    for candidate in merged:
        if candidate.doi:
            enriched = fetcher.crossref(candidate.doi)
            if enriched:
                candidate.merge(enriched)
    changes: list[dict[str, Any]] = []
    warnings: list[str] = []
    used_keys = {entry.key for entry in entries}
    for entry in entries:
        candidate = find_match(entry, merged)
        if candidate is None:
            continue
        before = entry.render()
        entry_changes = apply_candidate(entry, candidate)
        if entry_changes and entry.render() != before:
            changes.append({"kind": "更新", "key": entry.key, "title": entry.get("title"), "changes": entry_changes, "sources": candidate.source})
    existing_titles = {normalize_title(entry.get("title")) for entry in entries}
    existing_dois = {normalize_doi(entry.get("doi")) for entry in entries if entry.get("doi")}
    for candidate in merged:
        if not candidate.doi or not candidate.title:
            continue
        if candidate.doi in existing_dois or candidate.normalized_title in existing_titles:
            continue
        if "ORCID" not in candidate.source:
            warnings.append(f"新论文 `{candidate.title}` 仅由 OpenAlex 发现，未得到 ORCID 身份确认，未自动收录。")
            continue
        if not candidate.authors:
            warnings.append(f"新论文 `{candidate.title}` 缺少作者列表，未自动收录。")
            continue
        entry = new_entry(candidate, used_keys, overrides)
        entries.append(entry)
        existing_titles.add(candidate.normalized_title)
        existing_dois.add(candidate.doi)
        changes.append({"kind": "新增", "key": entry.key, "title": entry.get("title"), "changes": ["新增 BibTeX 记录"], "sources": candidate.source})
        if "note" in entry.fields:
            warnings.append(f"新论文 `{entry.key}` 的共同第一作者/通讯作者标记需在 `agent/author_overrides.json` 中确认。")
    rendered = "\n\n".join(entry.render() for entry in entries) + "\n"
    if apply and rendered != original:
        publications_path.write_text(rendered, encoding="utf-8")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    source_count = {"ORCID": sum("ORCID" in c.source for c in candidates), "OpenAlex": sum("OpenAlex" in c.source for c in candidates), "merged": len(merged)}
    report_path.write_text(markdown_report(dt.date.today().isoformat(), source_count, changes, warnings, fetcher.errors, offline), encoding="utf-8")
    print(json.dumps({"changes": len(changes), "applied": bool(apply and rendered != original), "report": str(report_path), "errors": len(fetcher.errors)}, ensure_ascii=False))
    return 0 if not fetcher.errors else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="write safe changes to content/publications.bib")
    parser.add_argument("--offline", action="store_true", help="skip network calls; useful for local validation")
    parser.add_argument("--report-path", type=Path, default=ROOT / "reports" / "academic-homepage" / f"{dt.date.today().isoformat()}.md")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    args = parser.parse_args()
    config = load_json(args.config)
    overrides = load_json(args.overrides)
    return synchronize(config, overrides, args.apply, args.offline, args.report_path)


if __name__ == "__main__":
    sys.exit(main())
