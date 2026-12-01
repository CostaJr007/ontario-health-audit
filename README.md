# Ontario & Ottawa Emergency Care Capacity Audit (2025–2026)

Reproducible ETL, data-quality audit, and queueing/workforce capacity model examining emergency department (ED) bottlenecks across **159 Ontario emergency rooms and urgent care sites** (with a regional deep dive into **Ottawa's 5 hospitals**).

---

## Key Audit Findings

1. **Near-Universal Failure on Inpatient Admission Targets:**
   - In the **August 2026** Ontario Health snapshot, **only 2 of 150 admitting hospital ERs (1.3%)** met Ontario's provincial 8-hour benchmark (90th percentile) for patients requiring a hospital bed (`0 of 5` in Ottawa; `0 of 16` in Eastern Ontario).
   - Across the full **12-month window (`Sept 2025 – Aug 2026`)**, **only 1 of 151 admitting ERs** (a rural site with 66 annual admissions) averaged `≤ 8.0 hours` at P90.
   - *Denominator integrity:* `8` non-admitting Urgent Care / specialty sites (out of `159` reported Ontario Health facilities) are explicitly separated by the ETL pipeline so they do not distort inpatient target compliance.

2. **Doctors vs. Beds — Where Emergency Capacity Actually Goes (Little's Law, $L = \lambda W$):**
   - **Exit-Door Boarding (`admitted_stay`):** `750,167` admitted ER patients spent a case-weighted mean of **`18.25 hours`** (`36.03h` P90) waiting in Ontario ERs (`13.69M` stretcher-hours/year), continuously occupying **`1,562.5` ER stretchers 24/7** across Ontario (**`118.5` stretchers 24/7 across Ottawa's 5 ERs**).
   - **Front-Door Walk-Ins (`low_urgency_stay`):** All `1,162,217` low-urgency non-admitted visits combined (`3.11h` mean) consumed **`3.62M` ER hours/year** (`412.2` spaces 24/7). Admitted patients waiting for ward beds consume **`3.79×` more ER capacity hours** than all low-urgency walk-ins combined.
   - **Outpatient & Family Physician Need:** Diverting **50% of all low-urgency ER visits** into same-day clinics (`3,600` encounters/year per 1.0 clinical FTE) requires **`~161` outpatient MD FTEs** province-wide (**`~9` FTEs in Ottawa**). Attaching Ontario's **`2.5M` unattached residents** (`1,187` active panel per family physician) requires **`~2,106` Family Physician FTEs** (`~2,633` headcount MDs at `0.80` clinical FTE; **`~135` FTEs in Ottawa**). However, diverting walk-ins alone cannot clear hallway medicine when upstairs inpatient beds are full.
   - **Staffed Inpatient Bed Deficit vs. Budget Trajectory:** Restoring the empirical healthy ED admission flow (`4.85h` mean required for `P90 ≤ 8.0h`) at a safe **`85%` acute ward occupancy ceiling** requires **`+1,350` staffed inpatient beds** across Ontario (`+1,040` conservative floor at `8.0h` mean) — including **`+103` staffed beds in Ottawa** (`+35` TOH Civic, `+35` TOH General, `+16` Queensway-Carleton, `+11` Montfort, `+5` CHEO). By contrast, the Financial Accountability Office of Ontario (**FAO 2026**) projects funded hospital beds **falling by `−2,407` beds** (`35,850` in `2025–26` to `33,443` by `2028–29`).

3. **Upstream Open-Data Quality Issues Caught & Remediated:**
   - **Stale Dataset Quarantine:** Ontario Data Catalogue's *Land Ambulance Response Time Standard* CSVs stop at `Reporting Year = 2023` (3-year lag) and are quarantined from the 2025–2026 model.
   - **Spatial Geocoding Remediation:** Fixed **20 misgeocoded hospital campuses** in upstream community geocoding where multi-site corporations were collapsed onto headquarters or wrong cities (e.g., *Brampton Civic* mapped onto Carling Ave in Ottawa; *TOH Civic* collapsed onto Smyth Rd; *Hamilton General* placed in Downtown Toronto; *St. Joseph's Toronto* placed in London).
   - **Cross-Source Reconciliation:** Summed 12-month Ontario Health site admissions (`750,167`) reconcile within **`−2.57%`** of CIHI's closed-year FY `2025–2026` NACRS provincial table (`769,932`, published Sept 2026).

---

## Repository Structure

```text
ontario-health-audit/
├── data/
│   ├── raw/                  # Raw CSV, JSON, CIHI XLSX, Ontario GeoHub GeoJSON + SHA-256 manifest.json
│   └── processed/            # Clean CSVs, SQLite analytical warehouse, audit_report.json, capacity_model_summary.json
├── docs/
│   └── linkedin_post_drafts.md
├── outputs/
│   ├── linkedin_post_card.svg        # 1080x1350 (4:5) vector editorial graphic
│   └── interactive_dashboard.html    # Standalone interactive simulator + 2160x2700 PNG exporter
└── src/
    ├── ingest.py             # Pure Python 3.12 stdlib ingestion with SHA-256 provenance logging
    ├── fetch_geohub.py       # Ontario GeoHub LIO Layers 13 & 14 polygon extractor (WGS84 GeoJSON)
    ├── etl_audit.py          # Freshness gate, spatial remediation, XLSX parser & SQLite builder
    ├── model_capacity.py     # Little's Law bed model & primary-care / outpatient MD FTE model
    └── build_dashboard.py    # Cartographic SVG engine & interactive HTML dashboard generator
```

## Reproducing the Audit (Zero External Python Packages Required)

All scripts run natively on **Python 3.12+ standard library** (`sqlite3`, `csv`, `json`, `zipfile`, `xml.etree.ElementTree`, `urllib.request`):

```bash
python src/ingest.py
python src/fetch_geohub.py
python src/etl_audit.py
python src/model_capacity.py
python src/build_dashboard.py
```

Open `outputs/interactive_dashboard.html` in any browser to explore all 159 hospitals, run live queueing sensitivity simulations, and export the high-resolution `2160×2700` PNG card.
