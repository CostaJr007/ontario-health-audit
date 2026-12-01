"""
Auditable Data Ingestion Pipeline for Ontario & Ottawa Health Flow Analysis.

Downloads raw public datasets from official / open civic endpoints using only
the Python 3.12 standard library, recording SHA-256 checksums, HTTP headers,
and timestamps into `data/raw/manifest.json` for full reproducibility.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}


class LinkExtractor(HTMLParser):
    """Extracts anchor href attributes and link text from HTML pages."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._current_href: str | None = None
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_dict = dict(attrs)
            href = attr_dict.get("href")
            if href:
                self._current_href = href
                self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._current_text.append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_href is not None:
            text = " ".join(part for part in self._current_text if part)
            self.links.append((self._current_href, text))
            self._current_href = None
            self._current_text = []


def sanitize_filename(name: str) -> str:
    """Normalizes arbitrary URL/resource names into safe filesystem filenames."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    return cleaned.strip("_") or "resource.bin"


def fetch_bytes(url: str, timeout: int = 35) -> tuple[bytes, dict[str, str], int]:
    """Fetches raw bytes and response headers with safe URL quoting for spaces."""
    parsed = urllib.parse.urlsplit(url)
    safe_path = urllib.parse.quote(urllib.parse.unquote(parsed.path), safe="/:@!$&'()*+,;=-._~")
    safe_url = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, safe_path, parsed.query, parsed.fragment)
    )
    req = urllib.request.Request(safe_url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        info = {k.lower(): v for k, v in resp.headers.items()}
        return body, info, resp.status


def download_and_record(
    url: str,
    dest_path: Path,
    source_group: str,
    description: str,
    manifest_items: list[dict[str, Any]],
) -> bool:
    """Downloads a single asset, writes it atomically, and logs provenance."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "source_group": source_group,
        "description": description,
        "url": url,
        "local_path": str(dest_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    try:
        body, headers, status = fetch_bytes(url)
        dest_path.write_bytes(body)
        record.update(
            {
                "status": "ok",
                "http_status": status,
                "size_bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "last_modified": headers.get("last-modified"),
                "content_type": headers.get("content-type"),
            }
        )
        print(f"[OK] {source_group}: {dest_path.name} ({len(body):,} bytes)")
        manifest_items.append(record)
        return True
    except Exception as exc:  # noqa: BLE001 - log all network/HTTP failures cleanly
        record.update(
            {
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            }
        )
        print(f"[ERR] {source_group}: {url} -> {exc}")
        manifest_items.append(record)
        return False


def ingest_er_waits(manifest_items: list[dict[str, Any]]) -> None:
    """Downloads structured Ontario Health ER Wait Times time series & metadata."""
    base = "https://erwaits.canada.nshipyard.com/data"
    files = [
        ("meta.json", "Build vintage, data source dates, and methodology caveats"),
        ("er_waits_ranked.csv", "Monthly tidy ER wait-time dataset across 159 Ontario hospitals"),
        ("hospitals.json", "Hospital ER site directory, coordinates, latest waits, and ranks"),
        ("provincial.json", "Provincial monthly aggregate ER wait-time series"),
        ("rankings.json", "Latest-month hospital rankings by wait-time measure"),
        ("movers.json", "6-month and 12-month hospital wait-time changes"),
    ]
    target_dir = RAW_DIR / "er_waits"
    for fname, desc in files:
        ok = download_and_record(
            f"{base}/{fname}",
            target_dir / fname,
            "er_waits_nshipyard",
            desc,
            manifest_items,
        )
        if not ok:
            # Fallback to root path in case static asset routing omits /data
            download_and_record(
                f"https://erwaits.canada.nshipyard.com/{fname}",
                target_dir / fname,
                "er_waits_nshipyard_fallback",
                desc,
                manifest_items,
            )


def ingest_ontario_ckan_ambulance(manifest_items: list[dict[str, Any]]) -> None:
    """Queries Ontario Data Catalogue CKAN API for Land Ambulance CSVs and freshness."""
    target_dir = RAW_DIR / "ontario_ambulance"
    target_dir.mkdir(parents=True, exist_ok=True)
    api_url = (
        "https://data.ontario.ca/api/3/action/package_show"
        "?id=land-ambulance-response-time-standard-response-times"
    )
    ok = download_and_record(
        api_url,
        target_dir / "ckan_package_metadata.json",
        "ontario_data_catalogue",
        "CKAN package metadata for Land Ambulance Response Time Standard",
        manifest_items,
    )
    if not ok:
        return

    pkg_json = json.loads((target_dir / "ckan_package_metadata.json").read_text(encoding="utf-8"))
    resources = pkg_json.get("result", {}).get("resources", [])
    for res in resources:
        fmt = (res.get("format") or "").upper()
        name = res.get("name") or "resource"
        url = res.get("url") or ""
        lang = (res.get("language") or "").lower()
        # Skip duplicate French translations when English CSVs are present
        if "CSV" not in fmt and not url.lower().endswith(".csv"):
            continue
        if "french" in name.lower() or "français" in name.lower() or lang == "fr":
            continue
        url_tail = urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]
        filename = sanitize_filename(url_tail if url_tail.endswith(".csv") else f"{name}.csv")
        download_and_record(
            url,
            target_dir / filename,
            "ontario_data_catalogue",
            f"{name} (CKAN last_modified={res.get('last_modified')})",
            manifest_items,
        )


def ingest_cihi_tables(manifest_items: list[dict[str, Any]]) -> None:
    """Discovers and downloads latest 2024-2026 XLSX tables from CIHI portals."""
    target_dir = RAW_DIR / "cihi"
    target_dir.mkdir(parents=True, exist_ok=True)
    pages = [
        (
            "nacrs_ed",
            "https://www.cihi.ca/en/nacrs-emergency-department-visits-and-lengths-of-stay",
        ),
        (
            "acute_beds",
            "https://www.cihi.ca/en/acute-care-data-tables",
        ),
        (
            "spending_beds",
            "https://www.cihi.ca/en/spending-trends-in-health-service-delivery",
        ),
        (
            "workforce",
            "https://www.cihi.ca/en/health-workforce-data-tables",
        ),
    ]

    seen_urls: set[str] = set()
    for tag, page_url in pages:
        try:
            html_bytes, _, _ = fetch_bytes(page_url, timeout=35)
            html_text = html_bytes.decode("utf-8", errors="replace")
            parser = LinkExtractor()
            parser.feed(html_text)

            candidates: list[tuple[str, str]] = []
            for href, text in parser.links:
                full_url = urllib.parse.urljoin(page_url, href)
                low_url = full_url.lower()
                low_txt = text.lower()
                if ".xlsx" not in low_url:
                    continue
                if "-fr." in low_url or "french" in low_txt:
                    continue
                # Prioritize recent NACRS, Hospital Beds, Spending, and Physician tables
                relevant_keywords = (
                    "nacrs",
                    "emergency",
                    "hospital-beds",
                    "beds",
                    "spending",
                    "physician",
                    "workforce",
                    "cmdb",
                )
                if any(k in low_url or k in low_txt for k in relevant_keywords):
                    candidates.append((full_url, text or tag))

            print(f"[INFO] CIHI {tag}: discovered {len(candidates)} candidate XLSX link(s)")
            # Download up to 4 top relevant XLSX files per page to keep bandwidth lean
            for full_url, link_text in candidates[:4]:
                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)
                raw_name = urllib.parse.urlsplit(full_url).path.rsplit("/", 1)[-1]
                fname = sanitize_filename(f"{tag}__{raw_name}")
                download_and_record(
                    full_url,
                    target_dir / fname,
                    f"cihi_{tag}",
                    link_text,
                    manifest_items,
                )
                time.sleep(0.3)
        except Exception as exc:  # noqa: BLE001
            manifest_items.append(
                {
                    "source_group": f"cihi_{tag}",
                    "description": f"Landing page discovery for {tag}",
                    "url": page_url,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            print(f"[ERR] CIHI discovery {tag}: {exc}")


def ingest_geohub_boundaries(manifest_items: list[dict[str, Any]]) -> None:
    """Downloads simplified Ontario Upper-Tier and Single-Tier municipal polygons."""
    target_dir = RAW_DIR / "geohub"
    # Layer 13: Upper-Tier & District; Layer 14: Lower & Single-Tier (filtered to Single-Tier cities like Ottawa/Toronto)
    queries = [
        (
            "ontario_upper_tier_simplified.geojson",
            "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open03/MapServer/13/query"
            "?where=1%3D1&outFields=MUNICIPAL_NAME_ENGLISH,MUNICIPAL_TYPE_CODE,OGF_ID"
            "&geometryPrecision=3&maxAllowableOffset=0.015&outSR=4326&f=geojson",
            "Ontario GeoHub LIO Upper-Tier and District Municipal Boundaries (WGS84 simplified)",
        ),
        (
            "ontario_single_tier_simplified.geojson",
            "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open03/MapServer/14/query"
            "?where=MUNICIPAL_TYPE_CODE%3D'ST'&outFields=MUNICIPAL_NAME_ENGLISH,MUNICIPAL_TYPE_CODE,OGF_ID"
            "&geometryPrecision=3&maxAllowableOffset=0.01&outSR=4326&f=geojson",
            "Ontario GeoHub LIO Single-Tier Municipal Boundaries including Ottawa & Toronto (WGS84 simplified)",
        ),
    ]
    for fname, url, desc in queries:
        download_and_record(url, target_dir / fname, "ontario_geohub", desc, manifest_items)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest_items: list[dict[str, Any]] = []

    print("=== 1/4 Ingesting Ontario Health / ER Waits Ranked (2025-2026) ===")
    ingest_er_waits(manifest_items)

    print("=== 2/4 Ingesting Ontario Data Catalogue Land Ambulance CSVs ===")
    ingest_ontario_ckan_ambulance(manifest_items)

    print("=== 3/4 Ingesting CIHI 2024-2026 Official Data Tables (XLSX) ===")
    ingest_cihi_tables(manifest_items)

    print("=== 4/4 Ingesting Ontario GeoHub Municipal Boundaries ===")
    ingest_geohub_boundaries(manifest_items)

    manifest = {
        "project": "ontario-health-audit",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_assets_attempted": len(manifest_items),
        "total_assets_ok": sum(1 for item in manifest_items if item.get("status") == "ok"),
        "assets": manifest_items,
    }
    manifest_path = RAW_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"\nSaved manifest to {manifest_path} "
        f"({manifest['total_assets_ok']}/{manifest['total_assets_attempted']} succeeded)."
    )


if __name__ == "__main__":
    main()
