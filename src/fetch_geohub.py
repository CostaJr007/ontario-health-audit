"""
Fetches simplified Ontario Municipal Boundaries from Land Information Ontario (LIO)
ArcGIS REST MapServer (Layers 13 & 14) in Esri JSON format and converts them to
standard WGS84 GeoJSON for clean cartographic rendering.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GEOHUB_DIR = PROJECT_ROOT / "data" / "raw" / "geohub"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


def fetch_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8"))


def esri_to_geojson(esri_data: dict[str, Any]) -> dict[str, Any]:
    """Converts ArcGIS Esri JSON polygon features into standard GeoJSON FeatureCollection."""
    features: list[dict[str, Any]] = []
    for feat in esri_data.get("features", []):
        geom = feat.get("geometry") or {}
        rings = geom.get("rings") or []
        if not rings:
            continue
        # Round coordinates to 4 decimal places (~11m precision) to keep repo lightweight
        clean_rings = [
            [[round(pt[0], 4), round(pt[1], 4)] for pt in ring]
            for ring in rings
            if len(ring) >= 4
        ]
        if not clean_rings:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": feat.get("attributes") or {},
                "geometry": {
                    "type": "Polygon" if len(clean_rings) == 1 else "MultiPolygon",
                    "coordinates": clean_rings if len(clean_rings) == 1 else [[r] for r in clean_rings],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def query_all_features(layer_id: int, max_offset: float) -> dict[str, Any]:
    base = (
        f"https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/"
        f"LIO_OPEN_DATA/LIO_Open03/MapServer/{layer_id}/query"
    )
    all_esri_features: list[dict[str, Any]] = []
    offset = 0
    while True:
        params = urllib.parse.urlencode(
            {
                "where": "1=1",
                "outFields": "*",
                "returnGeometry": "true",
                "maxAllowableOffset": str(max_offset),
                "outSR": "4326",
                "resultOffset": str(offset),
                "resultRecordCount": "500",
                "f": "json",
            }
        )
        data = fetch_json(f"{base}?{params}")
        if "error" in data:
            raise RuntimeError(f"Layer {layer_id} error: {data['error']}")
        batch = data.get("features") or []
        all_esri_features.extend(batch)
        if not data.get("exceededTransferLimit") or not batch:
            break
        offset += len(batch)
    return esri_to_geojson({"features": all_esri_features})


def main() -> None:
    GEOHUB_DIR.mkdir(parents=True, exist_ok=True)
    # Layer 13: Upper-Tier & Districts; Layer 14: Lower & Single-Tier Municipalities
    upper = query_all_features(13, max_offset=0.012)
    (GEOHUB_DIR / "ontario_upper_tier_simplified.geojson").write_text(
        json.dumps(upper), encoding="utf-8"
    )
    print(f"[OK] Layer 13 Upper/District features: {len(upper['features'])}")

    lower_single = query_all_features(14, max_offset=0.008)
    (GEOHUB_DIR / "ontario_lower_single_tier_simplified.geojson").write_text(
        json.dumps(lower_single), encoding="utf-8"
    )
    print(f"[OK] Layer 14 Lower/Single-Tier features: {len(lower_single['features'])}")
    if lower_single["features"]:
        print("Sample Layer 14 properties:", lower_single["features"][0]["properties"])


if __name__ == "__main__":
    main()
