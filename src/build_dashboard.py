"""
Builds the Publication-Grade Editorial Infographic Card (SVG + HTML wrapper)
and Self-Contained Interactive Audit Dashboard (`interactive_dashboard.html`).

Visual language matches the clean Financial Times / NYT editorial style of
`ontario-housing-audit`: warm stone canvas (#F4F3EE), deep slate typography
(#172A3A), official Ontario GeoHub boundaries (province inset + Eastern Ontario
/ Ottawa zoom), non-overlapping leader-line callouts, Little's Law capacity
bars, and rigorous methodological footnotes.
"""

from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_GEO = PROJECT_ROOT / "data" / "raw" / "geohub"
PROC_DIR = PROJECT_ROOT / "data" / "processed"
OUT_DIR = PROJECT_ROOT / "outputs"


class GeoBoxProjector:
    """Projects WGS84 (lon, lat) into an SVG target box with cos(lat0) aspect correction."""

    def __init__(
        self,
        lon_min: float,
        lon_max: float,
        lat_min: float,
        lat_max: float,
        box_x: float,
        box_y: float,
        box_w: float,
        box_h: float,
    ) -> None:
        self.lon_min = lon_min
        self.lon_max = lon_max
        self.lat_min = lat_min
        self.lat_max = lat_max
        lat_mid = 0.5 * (lat_min + lat_max)
        self.cos_lat = math.cos(math.radians(lat_mid))

        geo_w = (lon_max - lon_min) * self.cos_lat
        geo_h = lat_max - lat_min
        scale = min(box_w / geo_w, box_h / geo_h)
        self.scale = scale

        drawn_w = geo_w * scale
        drawn_h = geo_h * scale
        self.offset_x = box_x + 0.5 * (box_w - drawn_w)
        self.offset_y = box_y + 0.5 * (box_h - drawn_h)
        self.drawn_w = drawn_w
        self.drawn_h = drawn_h

    def project(self, lon: float, lat: float) -> tuple[float, float]:
        x = self.offset_x + (lon - self.lon_min) * self.cos_lat * self.scale
        y = self.offset_y + (self.lat_max - lat) * self.scale
        return round(x, 1), round(y, 1)


def rings_to_svg_path(
    geom: dict[str, Any],
    proj: GeoBoxProjector,
    bbox_filter: tuple[float, float, float, float] | None = None,
    min_seg_px: float = 0.8,
) -> str:
    """Converts GeoJSON Polygon/MultiPolygon into compact SVG path data."""
    gtype = geom.get("type")
    coords = geom.get("coordinates") or []
    if gtype == "Polygon":
        polys = [coords]
    elif gtype == "MultiPolygon":
        polys = coords
    else:
        return ""

    parts: list[str] = []
    for poly in polys:
        for ring in poly:
            if not ring:
                continue
            if bbox_filter is not None:
                lmin, lmax, bmin, bmax = bbox_filter
                lons = [pt[0] for pt in ring]
                lats = [pt[1] for pt in ring]
                if max(lons) < lmin or min(lons) > lmax or max(lats) < bmin or min(lats) > bmax:
                    continue

            pts_px: list[tuple[float, float]] = []
            for lon, lat in ring:
                px, py = proj.project(lon, lat)
                if not pts_px or math.hypot(px - pts_px[-1][0], py - pts_px[-1][1]) >= min_seg_px:
                    pts_px.append((px, py))
            if len(pts_px) >= 3:
                xs = [p[0] for p in pts_px]
                ys = [p[1] for p in pts_px]
                if (max(xs) - min(xs)) < min_seg_px * 1.2 and (max(ys) - min(ys)) < min_seg_px * 1.2:
                    continue
                seg = f"M{pts_px[0][0]},{pts_px[0][1]} " + " ".join(
                    f"L{x},{y}" for x, y in pts_px[1:]
                ) + " Z"
                parts.append(seg)
    return " ".join(parts)


def load_municipal_features() -> list[dict[str, Any]]:
    """Combines Upper-Tier/Districts (Layer 13) + Single-Tier cities like Ottawa/Toronto (Layer 14)."""
    upper = json.loads((RAW_GEO / "ontario_upper_tier_simplified.geojson").read_text(encoding="utf-8"))
    lower = json.loads((RAW_GEO / "ontario_lower_single_tier_simplified.geojson").read_text(encoding="utf-8"))
    single_tiers = [
        f for f in lower["features"] if f.get("properties", {}).get("MUNICIPAL_TYPE") == "Single Tier Municipality"
    ]
    return upper["features"] + single_tiers


def build_editorial_svg(
    summary: dict[str, Any],
    hospitals: list[dict[str, Any]],
    muni_features: list[dict[str, Any]],
) -> str:
    """Generates the mobile-optimized, responsive 1080x1350 (4:5) editorial SVG card."""
    W, H = 1080, 1350

    # Projectors: Left = Entire Ontario; Right = Focused Ottawa & Eastern Ontario zoom
    proj_on = GeoBoxProjector(-95.2, -74.2, 41.7, 56.9, box_x=48, box_y=366, box_w=274, box_h=336)
    east_bbox = (-76.88, -74.48, 44.54, 45.76)
    proj_east = GeoBoxProjector(*east_bbox, box_x=348, box_y=320, box_w=682, box_h=428)

    # Render Entire Province polygons
    prov_paths: list[str] = []
    for feat in muni_features:
        d = rings_to_svg_path(feat["geometry"], proj_on, min_seg_px=2.6)
        if d:
            is_ott = "OTTAWA" in (feat.get("properties", {}).get("MUNICIPAL_NAME_SHORTFORM") or "")
            fill = "#C7D2DC" if is_ott else "#DDE2E6"
            prov_paths.append(
                f'<path d="{d}" fill="{fill}" stroke="#F4F3EE" stroke-width="0.6" />'
            )

    # Zoom indicator box on province inset
    zx1, zy1 = proj_on.project(east_bbox[0], east_bbox[3])
    zx2, zy2 = proj_on.project(east_bbox[1], east_bbox[2])
    zoom_box_svg = (
        f'<rect x="{zx1}" y="{zy1}" width="{round(zx2 - zx1, 1)}" height="{round(zy2 - zy1, 1)}" '
        f'fill="rgba(23,42,58,0.07)" stroke="#172A3A" stroke-width="1.2" stroke-dasharray="3,2" />'
    )

    # Render Eastern Ontario & Ottawa zoom polygons (clipped to zoom viewport)
    east_paths: list[str] = []
    ottawa_highlight_paths: list[str] = []
    for feat in muni_features:
        d = rings_to_svg_path(feat["geometry"], proj_east, bbox_filter=(-77.6, -74.0, 44.1, 46.3), min_seg_px=1.6)
        if not d:
            continue
        short = (feat.get("properties", {}).get("MUNICIPAL_NAME_SHORTFORM") or "").upper()
        if "OTTAWA" in short:
            ottawa_highlight_paths.append(
                f'<path d="{d}" fill="#CBD6E0" stroke="#8FA3B5" stroke-width="1.7" />'
            )
        else:
            east_paths.append(
                f'<path d="{d}" fill="#E1E6EA" stroke="#F4F3EE" stroke-width="1.2" />'
            )

    admitting_aug = [h for h in hospitals if h["aug2026_adm_p90_h"] not in ("", None, "None")]

    def dot_color(p90_val: float) -> str:
        if p90_val <= 8.0:
            return "#1F6391"  # Met <=8h P90 target (steel blue)
        if p90_val >= 30.0:
            return "#A62B2B"  # Severe >=30h P90 (crimson)
        return "#D97254"      # Missed 8.1-29.9h P90 (terracotta)

    prov_dots: list[str] = []
    for h in sorted(admitting_aug, key=lambda r: 1 if float(r["aug2026_adm_p90_h"]) <= 8.0 else 0):
        p90 = float(h["aug2026_adm_p90_h"])
        px, py = proj_on.project(float(h["lon"]), float(h["lat"]))
        r_px = 4.8 if p90 <= 8.0 else 2.4
        stroke = 'stroke="#FFFFFF" stroke-width="1.3"' if p90 <= 8.0 else 'opacity="0.80"'
        prov_dots.append(f'<circle cx="{px}" cy="{py}" r="{r_px}" fill="{dot_color(p90)}" {stroke} />')

    # Subtle cartographic separation for Smyth Rd co-located campuses (TOH General & CHEO)
    jitter_px: dict[str, tuple[float, float]] = {
        "4852": (6.5, -5.0),  # TOH General
        "4855": (4.5, 7.5),   # CHEO (same health campus on Smyth Rd)
    }

    east_dots: list[str] = []
    east_lookup: dict[str, tuple[float, float, dict[str, Any]]] = {}
    in_zoom_count = 0
    for h in admitting_aug:
        lon, lat = float(h["lon"]), float(h["lat"])
        if east_bbox[0] <= lon <= east_bbox[1] and east_bbox[2] <= lat <= east_bbox[3]:
            in_zoom_count += 1
            p90 = float(h["aug2026_adm_p90_h"])
            beds_need = float(h["staffed_beds_needed_target_85occ"])
            px, py = proj_east.project(lon, lat)
            jx, jy = jitter_px.get(h["snum"], (0.0, 0.0))
            px, py = round(px + jx, 1), round(py + jy, 1)
            is_ott = int(h["is_ottawa_core"]) == 1
            radius = max(5.8, min(11.5, 4.8 + math.sqrt(max(0.0, beds_need)) * 1.05)) if is_ott else 5.0
            east_dots.append(
                f'<circle cx="{px}" cy="{py}" r="{round(radius, 1)}" fill="{dot_color(p90)}" '
                f'stroke="#F4F3EE" stroke-width="1.7" />'
            )
            east_lookup[h["snum"]] = (px, py, h)

    # Mobile-legible (>=15px-17px), zero-overlap callout labels for Ottawa's 5 ERs + 2 regional anchors
    callouts_spec = [
        ("4849", "TOH Civic", "32.3h · +35 beds", 654, 366, "end"),
        ("4825", "Queensway-Carleton", "30.9h · +16 beds", 636, 468, "end"),
        ("4884", "Hôpital Montfort", "27.0h · +11 beds", 770, 362, "start"),
        ("4852", "TOH General", "30.1h · +35 beds", 782, 432, "start"),
        ("4855", "CHEO (Pediatric)", "21.1h · +5 beds", 776, 504, "start"),
        ("4912", "Renfrew · 15.0h", "", 416, 390, "middle"),
        ("4969", "Cornwall · 14.2h", "", 934, 616, "middle"),
    ]

    callout_svgs: list[str] = []
    for snum, title, sub, lx, ly, anchor in callouts_spec:
        if snum not in east_lookup:
            continue
        dx, dy, _ = east_lookup[snum]
        line_end_x = lx + (8 if anchor == "end" else (-8 if anchor == "start" else 0))
        line_end_y = (ly + 8) if (anchor == "middle" and ly < dy) else (ly - 14 if anchor == "middle" else ly - 4)
        box_w = max(len(title) * 9.2, len(sub) * 8.4) + 18
        box_h = 44 if sub else 26
        bx = lx - box_w if anchor == "end" else (lx - box_w / 2 if anchor == "middle" else lx)
        by = ly - 19
        callout_svgs.append(
            f'<line x1="{dx}" y1="{dy}" x2="{line_end_x}" y2="{line_end_y}" '
            f'stroke="#334E68" stroke-width="1.35" />'
            f'<rect x="{round(bx, 1)}" y="{round(by, 1)}" width="{round(box_w, 1)}" height="{box_h}" '
            f'rx="4" fill="#F4F3EE" fill-opacity="0.93" />'
            f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" font-family="Inter, Segoe UI, Arial, sans-serif" '
            f'font-size="16.5" font-weight="700" fill="#172A3A">{html.escape(title)}</text>'
        )
        if sub:
            callout_svgs.append(
                f'<text x="{lx}" y="{ly + 19}" text-anchor="{anchor}" font-family="Inter, Segoe UI, Arial, sans-serif" '
                f'font-size="15" font-weight="600" fill="#486581">{html.escape(sub)}</text>'
            )

    # Annotate the 2 province-wide target-meeting ERs cleanly at 14.5px
    prov_callouts: list[str] = []
    for h in admitting_aug:
        if float(h["aug2026_adm_p90_h"]) <= 8.0:
            px, py = proj_on.project(float(h["lon"]), float(h["lat"]))
            is_lions = "Lions Head" in h["hospital_name"]
            short_nm = "Lion's Head (6.5h)" if is_lions else "St. Thomas (8.0h)"
            ly_off = py - 24 if is_lions else py + 28
            lx_off = px - 24 if is_lions else px - 12
            prov_callouts.append(
                f'<line x1="{px}" y1="{py}" x2="{lx_off + 2}" y2="{ly_off - 5}" stroke="#1F6391" stroke-width="1.3" />'
                f'<text x="{lx_off}" y="{ly_off}" text-anchor="end" font-family="Inter, Segoe UI, Arial, sans-serif" '
                f'font-size="14.5" font-weight="700" fill="#1F6391">{html.escape(short_nm)}</text>'
            )

    # Flow comparison bar proportions (12-month Ontario patient-hours)
    on_sum = summary["ontario"]
    adm_hrs_m = round(on_sum["admitted_patient_hours_12m"] / 1_000_000, 1)  # 13.7M
    low_hrs_m = round(on_sum["low_urgency_patient_hours_12m"] / 1_000_000, 1)  # 3.6M
    bar_max_w = 470.0
    adm_bar_w = bar_max_w
    low_bar_w = round(bar_max_w * (on_sum["low_urgency_patient_hours_12m"] / on_sum["admitted_patient_hours_12m"]), 1)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Ontario and Ottawa Emergency Care Capacity Audit">
  <defs>
    <clipPath id="east-clip">
      <rect x="348" y="320" width="682" height="428" rx="6" />
    </clipPath>
  </defs>

  <!-- Editorial Warm Paper Canvas -->
  <rect width="{W}" height="{H}" fill="#F4F3EE" />

  <!-- Top Kicker -->
  <text x="58" y="64" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="17" font-weight="700"
        letter-spacing="1.4" fill="#486581">ONTARIO &amp; OTTAWA  /  EMERGENCY CARE AUDIT</text>

  <!-- Primary Headline -->
  <text x="55" y="148" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="82" font-weight="800"
        letter-spacing="-1.6" fill="#172A3A">Only 2 of 150</text>

  <text x="58" y="198" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="36" font-weight="700"
        letter-spacing="-0.4" fill="#172A3A">admitting hospital ERs met</text>
  <text x="58" y="241" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="36" font-weight="700"
        letter-spacing="-0.4" fill="#172A3A">the 8-hour bed wait target.</text>

  <!-- Dateline -->
  <text x="58" y="274" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="19" font-weight="400"
        fill="#52606D">August 2026 performance · 90th-percentile (P90) wait for a bed</text>

  <!-- Map Section Headers -->
  <text x="184" y="348" text-anchor="middle" font-family="Inter, Segoe UI, Arial, sans-serif"
        font-size="17" font-weight="600" fill="#486581">Entire province</text>
  <text x="689" y="310" text-anchor="middle" font-family="Inter, Segoe UI, Arial, sans-serif"
        font-size="17" font-weight="600" fill="#486581">Ottawa and eastern Ontario (0 of {in_zoom_count} met target)</text>

  <!-- Left Map: Entire Province -->
  <g id="province-map">
    {"".join(prov_paths)}
    {zoom_box_svg}
    {"".join(prov_dots)}
    {"".join(prov_callouts)}
  </g>

  <!-- Right Map: Ottawa & Eastern Ontario Zoom -->
  <g id="eastern-ontario-map" clip-path="url(#east-clip)">
    <rect x="348" y="320" width="682" height="428" fill="#EAE9E1" rx="6" />
    {"".join(east_paths)}
    {"".join(ottawa_highlight_paths)}
    <text x="660" y="530" text-anchor="middle" font-family="Inter, Segoe UI, Arial, sans-serif"
          font-size="15" font-weight="700" letter-spacing="2.2" fill="#627D98">CITY OF OTTAWA</text>
    {"".join(east_dots)}
    {"".join(callout_svgs)}
  </g>

  <!-- Map Legend (Mobile-Ready 17.5px) -->
  <g transform="translate(58, 782)" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="17" fill="#172A3A">
    <rect x="0" y="-13" width="28" height="13" rx="2.5" fill="#1F6391" />
    <text x="38" y="-1" font-weight="700">Met ≤8h target (2)</text>

    <rect x="242" y="-13" width="28" height="13" rx="2.5" fill="#D97254" />
    <text x="280" y="-1" font-weight="500">8.1–29.9h wait (106)</text>

    <rect x="492" y="-13" width="28" height="13" rx="2.5" fill="#A62B2B" />
    <text x="530" y="-1" font-weight="700">≥30h boarding (42 · incl. 3 in Ottawa)</text>
  </g>

  <!-- Divider 1 -->
  <line x1="58" y1="812" x2="1022" y2="812" stroke="#CBD2D9" stroke-width="1.5" />

  <!-- Objective Capacity Comparison Strip -->
  <text x="58" y="846" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="16" font-weight="700"
        letter-spacing="0.8" fill="#486581">12-MONTH ER CAPACITY LOAD: BED BOARDING VS. WALK-INS</text>

  <!-- Bar 1: Admitted Boarding -->
  <text x="58" y="886" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="17" font-weight="700"
        fill="#172A3A">Admitted waiting for beds</text>
  <rect x="310" y="868" width="{adm_bar_w}" height="24" rx="3" fill="#A62B2B" />
  <text x="{310 + adm_bar_w + 14}" y="887" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="17.5"
        font-weight="800" fill="#A62B2B">{adm_hrs_m}M hrs (3.8×)</text>
  <text x="310" y="912" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="15.5" font-weight="500" fill="#52606D">
    750K admissions · blocks 1,563 ER stretchers 24/7 (119 in Ottawa)
  </text>

  <!-- Bar 2: Low-Urgency Walk-Ins -->
  <text x="58" y="952" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="17" font-weight="500"
        fill="#334E68">Low-urgency walk-ins</text>
  <rect x="310" y="934" width="{low_bar_w}" height="24" rx="3" fill="#6E8CA0" />
  <text x="{310 + low_bar_w + 14}" y="953" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="16.5"
        font-weight="600" fill="#334E68">{low_hrs_m}M hrs · 1.16M visits (~161 clinic MD FTEs divert 50%)</text>

  <!-- Divider 2 -->
  <line x1="58" y1="984" x2="1022" y2="984" stroke="#CBD2D9" stroke-width="1.5" />

  <!-- Symmetric Two-Column Editorial KPIs (Pure Bed Need vs. Planned Bed Cut) -->
  <g transform="translate(58, 1054)" font-family="Inter, Segoe UI, Arial, sans-serif">
    <text x="0" y="0" font-size="52" font-weight="800" letter-spacing="-1.0" fill="#172A3A">+1,350 beds</text>
    <text x="0" y="34" font-size="19" font-weight="500" fill="#52606D">Staffed beds needed at 85% ward</text>
    <text x="0" y="60" font-size="19" font-weight="700" fill="#1F6391">occupancy to meet ≤8h (+103 in Ottawa)</text>

    <text x="512" y="0" font-size="52" font-weight="800" letter-spacing="-1.0" fill="#A62B2B">−2,407 beds</text>
    <text x="512" y="34" font-size="19" font-weight="500" fill="#52606D">Projected drop in funded Ontario</text>
    <text x="512" y="60" font-size="19" font-weight="500" fill="#52606D">hospital beds by 2028–29 (FAO 2026)</text>
  </g>

  <!-- Crisp, Mobile-Readable Methodological Caveats & Sources -->
  <g transform="translate(58, 1192)" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="15" fill="#52606D">
    <text x="0" y="0">Targets: Ontario Health Wait Time Strategy (8h P90) &amp; OHA/OECD 85% ward cap; 8 non-admitting urgent care sites excluded.</text>
    <text x="0" y="25">Little's Law (L = λW) above 4.85h healthy mean; attaching 2.5M Ontarians requires ~2,106 family MD FTEs (~135 in Ottawa).</text>
    <text x="0" y="62" font-size="14.5" font-weight="500" fill="#627D98">
      Source: Ontario Health &amp; CIHI NACRS (2025–26), CIHI Beds (2024–25), FAO (2026) · Boundaries: Ontario GeoHub
    </text>
  </g>
</svg>
"""
    return svg


def build_interactive_html(
    summary: dict[str, Any],
    audit: dict[str, Any],
    hospitals: list[dict[str, Any]],
    svg_content: str,
) -> str:
    """Builds a standalone interactive HTML audit dashboard with embedded JSON & live sliders."""
    payload_json = json.dumps(
        {
            "summary": summary,
            "audit": audit,
            "hospitals": hospitals,
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Ontario &amp; Ottawa Emergency Care Capacity Audit (2025–2026)</title>
  <style>
    :root {{
      --bg: #F4F3EE;
      --card: #FFFFFF;
      --ink: #172A3A;
      --muted: #566370;
      --border: #D5DCE2;
      --blue: #1F6391;
      --crimson: #A62B2B;
      --coral: #D97254;
      --green: #2B6CB0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.5;
    }}
    header {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 36px 24px 20px;
      border-bottom: 1px solid var(--border);
    }}
    .kicker {{
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 1.4px;
      text-transform: uppercase;
      color: var(--muted);
    }}
    h1 {{
      margin: 8px 0 10px;
      font-size: 34px;
      font-weight: 800;
      letter-spacing: -0.6px;
    }}
    .subtitle {{ color: var(--muted); font-size: 16px; max-width: 880px; }}
    main {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 24px;
      display: grid;
      grid-template-columns: 1fr;
      gap: 28px;
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: 1.08fr 0.92fr;
      gap: 24px;
      align-items: start;
    }}
    @media (max-width: 980px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 22px;
      box-shadow: 0 1px 3px rgba(23, 42, 58, 0.04);
    }}
    .panel h2 {{
      margin: 0 0 6px;
      font-size: 19px;
      font-weight: 700;
    }}
    .panel p.lead {{
      margin: 0 0 16px;
      font-size: 14px;
      color: var(--muted);
    }}
    .svg-preview {{
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
      background: #F4F3EE;
    }}
    .svg-preview svg {{
      display: block;
      width: 100%;
      height: auto;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
      margin-bottom: 18px;
    }}
    .kpi-box {{
      background: #F9F9F6;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 14px;
    }}
    .kpi-box .num {{
      font-size: 28px;
      font-weight: 800;
      letter-spacing: -0.5px;
    }}
    .kpi-box .lbl {{
      font-size: 12.5px;
      color: var(--muted);
      margin-top: 4px;
    }}
    .control-group {{
      margin-bottom: 14px;
    }}
    .control-group label {{
      display: flex;
      justify-content: space-between;
      font-size: 13.5px;
      font-weight: 600;
      margin-bottom: 4px;
    }}
    input[type="range"], select, input[type="text"] {{
      width: 100%;
      padding: 7px 10px;
      border: 1px solid var(--border);
      border-radius: 5px;
      font-size: 14px;
    }}
    input[type="range"] {{ padding: 0; }}
    .filter-bar {{
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }}
    .filter-bar > * {{ flex: 1; min-width: 180px; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}
    th, td {{
      padding: 9px 10px;
      text-align: left;
      border-bottom: 1px solid #E7ECEF;
    }}
    th {{
      background: #F6F7F4;
      font-weight: 700;
      color: var(--ink);
      position: sticky;
      top: 0;
    }}
    .table-wrap {{
      max-height: 440px;
      overflow-y: auto;
      border: 1px solid var(--border);
      border-radius: 6px;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 7px;
      border-radius: 4px;
      font-size: 11.5px;
      font-weight: 700;
    }}
    .badge-ok {{ background: #E3F0F8; color: #1F6391; }}
    .badge-warn {{ background: #FBE9E3; color: #9E3A22; }}
    .badge-crit {{ background: #F9E1E1; color: #A62B2B; }}
    .badge-stale {{ background: #EEECE6; color: #566370; }}
  </style>
</head>
<body>
  <header>
    <div class="kicker">Ontario &amp; Ottawa · Reproducible Open-Data Audit</div>
    <h1>Emergency Care Bottleneck &amp; Capacity Simulator (2025–2026)</h1>
    <div class="subtitle">
      Auditing 8,115 monthly facility records across 159 Ontario emergency rooms (Sept 2025 – Aug 2026),
      cross-reconciled against CIHI NACRS FY 2025–2026 (6.61M visits) and CIHI Hospital Beds (2024–2025).
    </div>
  </header>

  <main>
    <div class="grid-2">
      <section class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px;">
          <h2 style="margin:0;">Editorial Infographic Card (4:5 Responsive)</h2>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button id="btn-view-desk" style="cursor:pointer; background:#E3F0F8; color:#1F6391; border:1px solid #B6D4E8; border-radius:5px; padding:6px 10px; font-size:12px; font-weight:700;">Desktop View</button>
            <button id="btn-view-mob" style="cursor:pointer; background:#F4F3EE; color:#566370; border:1px solid #C5CDD4; border-radius:5px; padding:6px 10px; font-size:12px; font-weight:600;">Mobile Feed (375px)</button>
            <button id="btn-dl-png" style="cursor:pointer; background:#172A3A; color:#FFF; border:none; border-radius:5px; padding:6px 12px; font-size:12px; font-weight:700;">Download PNG (2160×2700)</button>
            <button id="btn-dl-svg" style="cursor:pointer; background:#F4F3EE; color:#172A3A; border:1px solid #C5CDD4; border-radius:5px; padding:6px 10px; font-size:12px; font-weight:600;">SVG</button>
          </div>
        </div>
        <p class="lead">Mobile-optimized typography (≥15px) and official Ontario GeoHub municipal polygons. Toggle Mobile Feed (375px) to verify smartphone legibility.</p>
        <div class="svg-preview" id="svg-card-holder" style="margin:0 auto; transition:max-width 0.2s ease;">
          {svg_content}
        </div>
      </section>

      <section class="panel">
        <h2>Interactive Queueing &amp; Workforce Simulator</h2>
        <p class="lead">Test how changing ward occupancy buffers, healthy ED flow baselines, and primary-care diversion alters required beds and physician FTEs.</p>

        <div class="control-group">
          <label>
            <span>Geography Scope</span>
          </label>
          <select id="sim-scope">
            <option value="ontario">Entire Province (159 ER/UCC sites · 750,167 admissions)</option>
            <option value="ottawa">Ottawa Core (5 Hospitals · 56,309 admissions)</option>
            <option value="eastern">Eastern Ontario Region (17 Sites · 75,000+ admissions)</option>
          </select>
        </div>

        <div class="control-group">
          <label>
            <span>Target Safe Ward Occupancy Ceiling</span>
            <span id="lbl-occ">85%</span>
          </label>
          <input type="range" id="sim-occ" min="78" max="95" step="1" value="85" />
        </div>

        <div class="control-group">
          <label>
            <span>Target Mean Admitted ED Stay (4.85h = empirical P90≤8h; 8.0h = conservative)</span>
            <span id="lbl-base">4.85 h</span>
          </label>
          <input type="range" id="sim-base" min="4.5" max="8.5" step="0.05" value="4.85" />
        </div>

        <div class="control-group">
          <label>
            <span>Low-Urgency ER Visits Diverted to Clinics</span>
            <span id="lbl-div">50%</span>
          </label>
          <input type="range" id="sim-div" min="10" max="100" step="5" value="50" />
        </div>

        <div class="control-group">
          <label>
            <span>Active Roster Panel per Family Physician FTE</span>
            <span id="lbl-panel">1,187 patients</span>
          </label>
          <input type="range" id="sim-panel" min="1000" max="1600" step="25" value="1187" />
        </div>

        <div class="kpi-grid">
          <div class="kpi-box">
            <div class="num" id="out-beds" style="color: var(--crimson);">+1,350</div>
            <div class="lbl">Staffed Inpatient Beds Needed (Little's Law)</div>
          </div>
          <div class="kpi-box">
            <div class="num" id="out-stretchers">1,563</div>
            <div class="lbl">ER Stretchers Blocked 24/7 by Admitted Patients</div>
          </div>
          <div class="kpi-box">
            <div class="num" id="out-clinic-md" style="color: var(--blue);">161 FTE</div>
            <div class="lbl">Outpatient Clinic MD FTEs to Divert Walk-Ins</div>
          </div>
          <div class="kpi-box">
            <div class="num" id="out-family-md">2,106 FTE</div>
            <div class="lbl">Family MDs for Unattached Population</div>
          </div>
        </div>

        <div class="panel" style="background:#F9F9F6; padding:14px;">
          <h2 style="font-size:15px;">ETL &amp; Freshness Audit Summary</h2>
          <ul style="margin:8px 0 0; padding-left:18px; font-size:13px; color:var(--ink);">
            <li><strong>Approved (2025–2026):</strong> Ontario Health ER monthly series (Aug 2025 – Aug 2026) &amp; CIHI NACRS FY 2025–2026 (published Sept 2026; −2.57% volume variance).</li>
            <li><strong>Approved (2024–2025):</strong> CIHI Hospital Beds Staffed &amp; in Operation (published May 2026; 137 Ontario hospital corporations).</li>
            <li><strong>Excluded (Stale):</strong> Ontario Data Catalogue Land Ambulance CSVs stopped at <code>Reporting Year = 2023</code> (flagged &amp; quarantined by ETL gate).</li>
            <li><strong>Spatial Remediation:</strong> Fixed <strong>20 misgeocoded hospital campuses</strong> in upstream open data (including Brampton Civic mapped onto Ottawa Carling Ave, Ottawa Civic collapsed onto Smyth Rd, and Hamilton General mapped onto Downtown Toronto).</li>
          </ul>
        </div>
      </section>
    </div>

    <section class="panel">
      <h2>Hospital-by-Hospital Audit Table (Sept 2025 – Aug 2026)</h2>
      <p class="lead">Filter across all 159 Ontario ER &amp; Urgent Care sites to inspect August 2026 P90 waits, 12-month admitted volume, 24/7 blocked stretchers, and modeled staffed bed needs.</p>
      <div class="filter-bar">
        <select id="tbl-region">
          <option value="all">All Ontario Sites (159)</option>
          <option value="ottawa">Ottawa Core Hospitals (5)</option>
          <option value="eastern">Eastern Ontario Region (17)</option>
          <option value="met8">Met ≤8h P90 in Aug 2026 (2)</option>
        </select>
        <input type="text" id="tbl-search" placeholder="Search hospital name (e.g. Ottawa, Montfort, Queensway, Civic)..." />
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Hospital Site</th>
              <th>Aug 2026 Admitted P90</th>
              <th>12m Admitted P90</th>
              <th>12m Admitted Mean</th>
              <th>12m Admissions</th>
              <th>24/7 Blocked Stretchers</th>
              <th>Staffed Beds Needed (@85%)</th>
              <th>Aug 2026 Low-Urg P90</th>
            </tr>
          </thead>
          <tbody id="hosp-tbody"></tbody>
        </table>
      </div>
    </section>
  </main>

  <script>
    const DATA = {payload_json};
    const HOURS_YR = 8760.0;
    const ENCOUNTERS_FTE = 3600.0;

    function fmtInt(n) {{ return Math.round(n).toLocaleString('en-CA'); }}

    function updateSimulator() {{
      const scope = document.getElementById('sim-scope').value;
      const occ = parseFloat(document.getElementById('sim-occ').value) / 100.0;
      const baseH = parseFloat(document.getElementById('sim-base').value);
      const divPct = parseFloat(document.getElementById('sim-div').value) / 100.0;
      const panel = parseFloat(document.getElementById('sim-panel').value);

      document.getElementById('lbl-occ').textContent = Math.round(occ * 100) + '%';
      document.getElementById('lbl-base').textContent = baseH.toFixed(2) + ' h';
      document.getElementById('lbl-div').textContent = Math.round(divPct * 100) + '%';
      document.getElementById('lbl-panel').textContent = fmtInt(panel) + ' patients';

      const rows = DATA.hospitals.filter(h => {{
        if (scope === 'ottawa') return Number(h.is_ottawa_core) === 1;
        if (scope === 'eastern') return Number(h.is_eastern_ontario) === 1;
        return true;
      }});

      let totAdmHours = 0;
      let excessHours = 0;
      let totLowCases = 0;
      for (const h of rows) {{
        const admC = Number(h.adm_cases_12m || 0);
        const admM = Number(h.adm_mean_h_12m || 0);
        totAdmHours += admC * admM;
        excessHours += Math.max(0, admM - baseH) * admC;
        totLowCases += Number(h.low_cases_12m || 0);
      }}

      const stretchers = totAdmHours / HOURS_YR;
      const bedsNeeded = (excessHours / HOURS_YR) / occ;
      const clinicFte = (totLowCases * divPct) / ENCOUNTERS_FTE;
      const unattached = scope === 'ottawa' ? 160000 : (scope === 'eastern' ? 260000 : 2500000);
      const famFte = unattached / panel;

      document.getElementById('out-beds').textContent = '+' + fmtInt(bedsNeeded);
      document.getElementById('out-stretchers').textContent = stretchers.toFixed(1);
      document.getElementById('out-clinic-md').textContent = clinicFte.toFixed(1) + ' FTE';
      document.getElementById('out-family-md').textContent = fmtInt(famFte) + ' FTE';
    }}

    function renderTable() {{
      const reg = document.getElementById('tbl-region').value;
      const q = document.getElementById('tbl-search').value.trim().toLowerCase();
      const tbody = document.getElementById('hosp-tbody');
      const filtered = DATA.hospitals.filter(h => {{
        if (reg === 'ottawa' && Number(h.is_ottawa_core) !== 1) return false;
        if (reg === 'eastern' && Number(h.is_eastern_ontario) !== 1) return false;
        if (reg === 'met8' && !(h.aug2026_adm_p90_h !== null && h.aug2026_adm_p90_h !== '' && Number(h.aug2026_adm_p90_h) <= 8.0)) return false;
        if (q && !h.hospital_name.toLowerCase().includes(q)) return false;
        return true;
      }});

      tbody.innerHTML = filtered.map(h => {{
        const augP90 = h.aug2026_adm_p90_h !== null && h.aug2026_adm_p90_h !== '' ? Number(h.aug2026_adm_p90_h) : null;
        let badge = '<span class="badge badge-stale">Urgent Care / N/A</span>';
        if (augP90 !== null) {{
          const cls = augP90 <= 8.0 ? 'badge-ok' : (augP90 >= 30.0 ? 'badge-crit' : 'badge-warn');
          badge = `<span class="badge ${{cls}}">${{augP90.toFixed(1)}} h</span>`;
        }}
        return `<tr>
          <td><strong>${{h.hospital_name}}</strong></td>
          <td>${{badge}}</td>
          <td>${{h.adm_p90_h_12m ? Number(h.adm_p90_h_12m).toFixed(1) + ' h' : '—'}}</td>
          <td>${{h.adm_mean_h_12m ? Number(h.adm_mean_h_12m).toFixed(1) + ' h' : '—'}}</td>
          <td>${{Number(h.adm_cases_12m).toLocaleString('en-CA')}}</td>
          <td>${{Number(h.boarded_stretchers_24_7).toFixed(1)}}</td>
          <td><strong>+${{Number(h.staffed_beds_needed_target_85occ).toFixed(1)}}</strong></td>
          <td>${{h.aug2026_low_p90_h ? Number(h.aug2026_low_p90_h).toFixed(1) + ' h' : '—'}}</td>
        </tr>`;
      }}).join('');
    }}

    ['sim-scope', 'sim-occ', 'sim-base', 'sim-div', 'sim-panel'].forEach(id => {{
      document.getElementById(id).addEventListener('input', updateSimulator);
    }});
    ['tbl-region', 'tbl-search'].forEach(id => {{
      document.getElementById(id).addEventListener('input', renderTable);
    }});

    updateSimulator();
    renderTable();

    document.getElementById('btn-view-desk').addEventListener('click', () => {{
      document.getElementById('svg-card-holder').style.maxWidth = '100%';
      document.getElementById('btn-view-desk').style.background = '#E3F0F8';
      document.getElementById('btn-view-desk').style.color = '#1F6391';
      document.getElementById('btn-view-mob').style.background = '#F4F3EE';
      document.getElementById('btn-view-mob').style.color = '#566370';
    }});

    document.getElementById('btn-view-mob').addEventListener('click', () => {{
      document.getElementById('svg-card-holder').style.maxWidth = '375px';
      document.getElementById('btn-view-mob').style.background = '#E3F0F8';
      document.getElementById('btn-view-mob').style.color = '#1F6391';
      document.getElementById('btn-view-desk').style.background = '#F4F3EE';
      document.getElementById('btn-view-desk').style.color = '#566370';
    }});

    document.getElementById('btn-dl-svg').addEventListener('click', () => {{
      const svgEl = document.querySelector('#svg-card-holder svg');
      const xml = new XMLSerializer().serializeToString(svgEl);
      const blob = new Blob([xml], {{ type: 'image/svg+xml;charset=utf-8' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ontario_ottawa_er_audit_card.svg';
      a.click();
      URL.revokeObjectURL(url);
    }});

    document.getElementById('btn-dl-png').addEventListener('click', () => {{
      const origSvg = document.querySelector('#svg-card-holder svg');
      const clone = origSvg.cloneNode(true);
      // Force native 2x vector rasterization before drawing onto 2160x2700 canvas
      clone.setAttribute('width', '2160');
      clone.setAttribute('height', '2700');
      const xml = new XMLSerializer().serializeToString(clone);
      const blob = new Blob([xml], {{ type: 'image/svg+xml;charset=utf-8' }});
      const url = URL.createObjectURL(blob);
      const img = new Image();
      img.onload = () => {{
        const canvas = document.createElement('canvas');
        canvas.width = 2160;
        canvas.height = 2700;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#F4F3EE';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        const a = document.createElement('a');
        a.href = canvas.toDataURL('image/png');
        a.download = 'ontario_ottawa_er_audit_card_2160x2700.png';
        a.click();
      }};
      img.src = url;
    }});
  </script>
</body>
</html>
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = json.loads((PROC_DIR / "capacity_model_summary.json").read_text(encoding="utf-8"))
    audit = json.loads((PROC_DIR / "audit_report.json").read_text(encoding="utf-8"))
    with open(PROC_DIR / "hospital_capacity_model_12m.csv", encoding="utf-8") as f:
        hospitals = list(csv.DictReader(f))
    # Convert numeric strings properly for JSON embedding
    for h in hospitals:
        for k in list(h.keys()):
            if k in ("snum", "hospital_name"):
                continue
            val = h[k]
            h[k] = None if val in ("", None, "None") else (int(val) if val.isdigit() else float(val))

    muni_features = load_municipal_features()
    svg_str = build_editorial_svg(summary, hospitals, muni_features)

    svg_path = OUT_DIR / "linkedin_post_card.svg"
    svg_path.write_text(svg_str, encoding="utf-8")

    # Standalone zero-margin HTML wrapper for crisp headless browser PNG screenshot
    card_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  html, body {{ margin: 0; padding: 0; width: 1080px; height: 1350px; overflow: hidden; background: #F4F3EE; }}
  svg {{ display: block; width: 1080px; height: 1350px; }}
</style></head><body>{svg_str}</body></html>"""
    card_html_path = OUT_DIR / "linkedin_post_card_render.html"
    card_html_path.write_text(card_html, encoding="utf-8")

    dash_html = build_interactive_html(summary, audit, hospitals, svg_str)
    dash_path = OUT_DIR / "interactive_dashboard.html"
    dash_path.write_text(dash_html, encoding="utf-8")

    print(f"[OK] Wrote {svg_path}")
    print(f"[OK] Wrote {dash_path}")


if __name__ == "__main__":
    main()
