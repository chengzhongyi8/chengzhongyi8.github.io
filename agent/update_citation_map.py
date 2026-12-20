#!/usr/bin/env python3
"""Regenerate the embedded OpenAlex citation map.

The map aggregates institutions found on works that cite the author's OpenAlex
works. It uses institution coordinates supplied by OpenAlex, so no paid
geocoding service is needed. If the API is unavailable, the existing map is
preserved and the workflow can still report the failure.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import urllib.parse
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def fetch(url: str, config: dict[str, Any]) -> dict[str, Any] | None:
    import urllib.error
    import urllib.request

    headers = {
        "User-Agent": config.get("user_agent", "AcademicHomepageAgent/1.0"),
        "Accept": "application/json",
    }
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=int(config.get("request_timeout_seconds", 30))) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"warning: {url}: {exc}")
        return None


def openalex_works(config: dict[str, Any]) -> list[dict[str, Any]]:
    orcid = urllib.parse.quote(config["orcid"])
    author = fetch(f"https://api.openalex.org/authors/orcid:{orcid}", config)
    if not author or not author.get("id"):
        return []
    author_id = author["id"].rsplit("/", 1)[-1]
    params = urllib.parse.urlencode({
        "filter": f"author.id:{author_id}",
        "per-page": min(int(config.get("max_openalex_works", 200)), 200),
        "sort": "cited_by_count:desc",
    })
    data = fetch(f"https://api.openalex.org/works?{params}", config)
    return (data or {}).get("results", []) if data else []


def citation_institutions(config: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    counts: dict[str, dict[str, Any]] = {}
    citing_work_ids: set[str] = set()
    max_per_paper = int(config.get("max_citing_works_per_paper", 200))
    for work in openalex_works(config):
        cited_by = work.get("cited_by_api_url")
        if not cited_by:
            continue
        separator = "&" if "?" in cited_by else "?"
        url = f"{cited_by}{separator}" + urllib.parse.urlencode({"per-page": max_per_paper})
        data = fetch(url, config)
        if not data:
            continue
        for citing in data.get("results", []):
            citing_id = citing.get("id")
            if citing_id:
                citing_work_ids.add(citing_id)
            seen_in_work: set[str] = set()
            for authorship in citing.get("authorships", []):
                for institution in authorship.get("institutions", []):
                    institution_id = institution.get("id") or institution.get("display_name")
                    if not institution_id or institution_id in seen_in_work:
                        continue
                    seen_in_work.add(institution_id)
                    record = counts.setdefault(institution_id, {
                        "name": institution.get("display_name") or institution_id,
                        "lat": (institution.get("geo") or {}).get("latitude"),
                        "lon": (institution.get("geo") or {}).get("longitude"),
                        "id": institution_id,
                        "count": 0,
                    })
                    record["count"] += 1
    records = sorted(counts.values(), key=lambda item: (-item["count"], item["name"]))
    unresolved = [record for record in records if record["lat"] is None or record["lon"] is None]
    for record in unresolved[: int(config.get("max_institution_geocoding", 120))]:
        institution_id = str(record.get("id", ""))
        if not institution_id.startswith("http"):
            institution_id = f"https://openalex.org/{institution_id}"
        details = fetch(f"https://api.openalex.org/institutions/{urllib.parse.quote(institution_id, safe=':/')}", config)
        geo = (details or {}).get("geo") or {}
        if geo.get("latitude") is not None and geo.get("longitude") is not None:
            record["lat"], record["lon"] = geo["latitude"], geo["longitude"]
    records = [record for record in records if record["lat"] is not None and record["lon"] is not None]
    for record in records:
        record.pop("id", None)
    max_markers = int(config.get("max_citation_map_markers", 150))
    return records[:max_markers], len(citing_work_ids)


def render(records: list[dict[str, Any]], citing_work_count: int) -> str:
    generated = dt.date.today().isoformat()
    payload = json.dumps(records, ensure_ascii=False)
    title = html.escape(f"OpenAlex citation map — updated {generated}")
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/leaflet.css" />
<style>html,body,#map{{height:100%;margin:0}} .legend{{position:absolute;z-index:1000;left:10px;bottom:10px;background:#fff;padding:8px 10px;border-radius:6px;font:12px/1.4 system-ui,sans-serif;box-shadow:0 1px 5px #0003}}</style>
</head>
<body>
<div id="map"></div>
<div class="legend">OpenAlex citing works: {citing_work_count}<br>Institutions shown: {len(records)}<br>Updated: {generated}</div>
<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/leaflet.js"></script>
<script>
const records = {payload};
const map = L.map('map', {{worldCopyJump:true}}).setView([20, 0], 2);
L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'}}).addTo(map);
const maxCount = Math.max(1, ...records.map(r => r.count));
records.forEach(r => {{
  const radius = 5 + 10 * Math.sqrt(r.count / maxCount);
  L.circleMarker([r.lat, r.lon], {{radius, color:'#2563eb', fillColor:'#60a5fa', fillOpacity:0.72, weight:1}})
    .bindPopup(`<strong>${{r.name}}</strong><br>Citing works: ${{r.count}}`)
    .addTo(map);
}});
</script>
</body>
</html>
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "public" / "citation_map.html")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.offline:
        print("offline: citation map preserved")
        return 0
    config = load_json(ROOT / "agent" / "config.json")
    records, citing_work_count = citation_institutions(config)
    if not records:
        print("warning: no citation map records returned; existing map preserved")
        return 0
    args.output.write_text(render(records, citing_work_count), encoding="utf-8")
    print(f"updated: {args.output} ({len(records)} institutions, {citing_work_count} citing works)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
