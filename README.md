# Ontario & Ottawa Emergency Care Capacity Audit (2025–2026)

Reproducible ETL pipeline, data-quality audit, and queueing/workforce capacity model examining emergency department (ED) bottlenecks across **159 Ontario emergency rooms and urgent care sites**, with a regional deep dive into **Ottawa's five acute-care hospitals**.

<p align="center">
  <img src="outputs/linkedin_post_card.svg" alt="Ontario & Ottawa Emergency Care Audit Infographic" width="680" />
</p>

---

## Executive Summary

Public debate around emergency department crowding frequently attributes delays to low-urgency walk-in visits that could be handled in primary care clinics. By reconciling **12 months of Ontario Health facility-level records (`Sept 2025 – Aug 2026`)** with **CIHI's closed-year FY `2025–2026` NACRS provincial release (`6.61M` ED visits)** and **CIHI `2024–2025` Hospital Beds Staffed and in Operation**, this audit tests both sides of the funnel mathematically:

| Metric | Ontario (Province-Wide) | Ottawa Core (5 Hospitals) | Benchmark / Policy Context |
| :--- | :---: | :---: | :--- |
| **Met `≤ 8.0h` Admitted P90 Target (Aug 2026)** | **2 of 150** (`1.3%`) | **0 of 5** (`0.0%`) | Provincial target: `90%` admitted within `8.0h` |
| **Met `≤ 8.0h` Admitted P90 Target (12-Month Avg)** | **1 of 151** (`0.7%`) | **0 of 5** (`0.0%`) | Only rural Chesley (`66` annual admissions) met `≤8h` |
| **12-Month Admitted ED Volume** | `750,167` | `56,309` | Reconciles within `−2.57%` of CIHI FY `2025–26` (`769,932`) |
| **12-Month Admitted ED Stay (Mean / P90)** | `18.25h` / `36.03h` | `18.43h` / `35.80h` | Empirical healthy mean when `P90 ≤ 8h`: **`4.85h`** |
| **ER Stretchers Blocked 24/7 by Admitted Patients** | **`1,562.5` stretchers** | **`118.5` stretchers** | **`3.79×`** total ER hours of all low-urgency walk-ins |
| **Staffed Inpatient Beds Needed (`@ 85%` Occupancy)** | **`+1,350` beds** | **`+103` beds** | Conservative `8.0h`-mean floor: `+1,040` ON / `+79` Ottawa |
| **Enacted Funded Bed Trajectory (`2025–26` → `2028–29`)** | **`−2,407` beds** | — | FAO `2026` Health Sector Spending Plan Review (`35,850` → `33,443`) |
| **Clinic MD FTEs to Divert `50%` of Walk-Ins** | **`161.4` FTE** | **`8.9` FTE** | Based on `1,162,217` low-urgency visits (`3,600` visits/FTE-yr) |
| **Family MD FTEs for Unattached Residents** | **`2,106` FTE** | **`135` FTE** | `2.5M` ON / `160K` Ottawa unattached (`1,187` active panel) |

---

## Ottawa Hospital-by-Hospital Audit (`Sept 2025 – Aug 2026`)

| Hospital Site (`snum`) | Aug 2026 Admitted P90 | 12m Admitted P90 | 12m Admitted Mean | 12m Admissions | 24/7 Blocked ER Stretchers | Staffed Beds Needed (`@85%`) | CIHI Baseline Hospital Beds (`2024–25`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **The Ottawa Hospital – Civic (`4849`)** | `32.3h` | `41.1h` | `19.8h` | `17,502` | `39.6` | **`+35.2`** | `1,297` *(TOH combined)* |
| **The Ottawa Hospital – General (`4852`)** | `30.1h` | `38.7h` | `19.8h` | `17,304` | `39.2` | **`+34.8`** | *(included above; +`153` UOHI)* |
| **Queensway-Carleton Hospital (`4825`)** | `30.9h` | `31.5h` | `18.4h` | `8,907` | `18.7` | **`+16.2`** | `359` (`293` acute) |
| **Hôpital Montfort (`4884`)** | `27.0h` | `26.9h` | `15.7h` | `7,804` | `14.0` | **`+11.4`** | `334` (`251` acute) |
| **CHEO – Pediatric (`4855`)** | `21.1h` | `24.4h` | `12.8h` | `4,792` | `7.0` | **`+5.1`** | `140` (`+16` NICU) |
| **Ottawa 5-Hospital Total** | **`0 / 5 ≤ 8h`** | **`35.8h`** | **`18.4h`** | **`56,309`** | **`118.5`** | **`+102.7` (`+103`)** | **`2,130` (`+153` UOHI)** |

> **Front-Door Note (Queensway-Carleton):** In August 2026, Queensway-Carleton also recorded the longest average wait to initial physician assessment in Ontario (`4.7h` mean / `10.1h` P90 across `5,923` visits) — illustrating how severe exit-door boarding (`18.7` stretchers blocked 24/7) starves front-door triage of physical examination bays.

---

## Data Sources & Freshness Audit Gate

Every candidate public dataset was audited for recency prior to modeling (`min_acceptable_period >= 2024-04`) to prevent mixing pre-recovery historical records with current hospital flow:

| Dataset & Publisher | Coverage Window | Rows Scanned | Audit Gate Status | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Ontario Health – Time Spent in EDs** *(structured via Open Nshipyard `er_waits_ranked.csv`)* | `2025-08` → `2026-08` | `8,115` | `FRESH_APPROVED` | Monthly `mean_hours`, `p90_hours`, and `cases` across `159` sites (`built 2026-10-10`). |
| **CIHI NACRS ED Visits & Lengths of Stay** *(FY `2025–2026` Q1–Q4 XLSX)* | `2025-04` → `2026-03` | `9` jurisdictions | `FRESH_APPROVED` | Final closed-year release published **Sept 17, 2026** (`>95%` Ontario ED coverage). |
| **CIHI Hospital Beds Staffed and in Operation** *(FY `2024–2025` CMDB XLSX)* | `2024-04` → `2025-03` | `137` ON corps | `FRESH_APPROVED` | Latest official facility-level bed capacity release published **May 14, 2026**. |
| **Ontario GeoHub (LIO `LIO_Open03` Layers 13 & 14)** | Current (`2026`) | `783` polygons | `FRESH_APPROVED` | Official Upper-Tier, District, and Single-Tier municipal boundaries (`WGS84`). |
| **Ontario Data Catalogue – Land Ambulance Response Time Standard** | `2013` → **`2023`** | `4,617` | `STALE_EXCLUDED` | Quarantined by ETL gate: latest provincial CSV row stops at `2023` (3-year lag). |

---

## Methodology & Queueing Formulation

### 1. Inpatient Bed Deficit via Little's Law ($L = \lambda W$)
Because the Ontario Health monthly extract provides **true arithmetic mean durations (`mean_hours`)** alongside **exact monthly visit volumes (`cases`)**, steady-state stretcher occupancy by admitted patients requires zero parametric distribution assumptions:

$$L_{\text{boarded}} = \frac{\sum_{i, m} N_{i, m} \cdot \bar{W}_{i, m}}{365 \times 24}$$

* **Empirical Healthy Flow Baseline (`4.85h`):** Across the `47` hospital-months (`5,260` admissions) in `Sept 2025 – Aug 2026` that actually achieved Ontario's `P90 ≤ 8.0h` benchmark, the case-weighted mean admitted ED stay was **`4.85 hours`** (covering triage, workup, stabilization, and ward transfer).
* **Safe Acute Occupancy Buffer (`85%`):** Hospital queueing literature (and Erlang-C / Kingman's VUT equation, $W_q \propto \frac{\rho}{1-\rho}$) establishes that ward waiting times escalate non-linearly above `85%` utilization (Ontario acute wards average `~96%` occupancy per FAO). Staffed inpatient beds needed to absorb excess ED boarding are computed as:

$$\text{Beds}_{\text{target}} = \frac{\sum_{i, m} N_{i, m} \cdot \max\left(0,\; \bar{W}_{i, m} - 4.85\right)}{8,760 \times 0.85}$$

* **Sensitivity Floor (`+1,040` beds ON / `+79` Ottawa):** Replacing the `4.85h` empirical baseline with an ultra-conservative `8.0h` mean ceiling still requires `+1,040` staffed inpatient beds province-wide.
* **Systemic Caveat:** Expanding acute bed staffing relieves ED boarding only if downstream **Alternate Level of Care (ALC)** discharges (long-term care, home care, rehabilitation) prevent new acute beds from re-saturating above `90%` occupancy.

### 2. Primary Care & Outpatient Physician FTE Sizing
* **Outpatient Walk-In Diversion (`161.4` FTE @ 50%):** Modeled at `3,600` encounters/year per `1.0` clinical outpatient physician FTE (`18` visits/day × `200` clinical days) applied to Ontario's `1,162,217` low-urgency non-admitted ED visits.
* **Primary Care Attachment (`2,106` FTE / `2,633` headcount):** Divides Ontario's `2.5M` unattached residents (`160K` in Ottawa) by Ontario's average active family physician roster (`1,187` patients per CFPC/CIHI; sensitivity tested up to `1,380` Canadian average and `0.80` clinical FTE per headcount physician).

---

## Upstream Data-Quality Issues Caught & Remediated

1. **Denominator Separation (`151` Admitting ERs vs. `8` Urgent Care Sites):**
   Eight facilities in Ontario Health's 159-site reporting cohort (e.g., *Trillium Health Partners – Queensway Health Centre*, *Mackenzie Health – Jane Street Urgent Care*) do not admit inpatients (`is_admitting_er = 0`). Including them in inpatient benchmark denominators would artificially distort compliance rates.
2. **Spatial Geocoding Audit (`20` Multi-Site Hospital Campuses Remediated):**
   Auditing upstream Nominatim coordinates in `hospitals.json` against longitude/latitude bounds and facility addresses uncovered **20 misgeocoded campuses** where multi-site hospital corporations were collapsed onto corporate headquarters or homonymous cities — including *William Osler – Brampton Civic* (`68.6h` P90) erroneously placed on Carling Ave in Ottawa, *The Ottawa Hospital – Civic* collapsed onto the General Campus on Smyth Rd, *Hamilton General* placed in Downtown Toronto, and *Unity Health – St. Joseph's Toronto* placed in London. All 20 coordinates are deterministically remediated in `src/etl_audit.py` (`0` remaining coordinate collisions; audit trail in `data/processed/audit_report.json`).
3. **December 2025 Reporting Cohort Refresh:**
   Ontario Health added 43 smaller community sites in its December 2025 refresh; all 13 months in this repository (`2025-08` to `2026-08`) come from the post-refresh backfill, maintaining cohort consistency.

---

## Repository Structure & Zero-Dependency Reproduction

All ingestion, XML `.xlsx` parsing, SQLite warehousing, queueing calculations, and vector SVG/HTML generation run exclusively on the **Python 3.12+ standard library** (no external `pip` packages required):

```text
ontario-health-audit/
├── data/
│   ├── raw/                  # Raw CSV, JSON, CIHI XLSX, Ontario GeoHub GeoJSON + SHA-256 manifest.json
│   └── processed/            # Clean CSVs, SQLite warehouse, audit_report.json, capacity_model_summary.json
├── docs/
│   └── linkedin_post_drafts.md       # Ready-to-use editorial LinkedIn post copy (Provincial + Ottawa angles)
├── outputs/
│   ├── linkedin_post_card.svg        # Responsive 1080x1350 (4:5) vector editorial infographic
│   └── interactive_dashboard.html    # Standalone simulator + Mobile (375px) preview + 2160x2700 PNG exporter
└── src/
    ├── ingest.py             # Pure stdlib downloader with SHA-256 checksum & HTTP header provenance
    ├── fetch_geohub.py       # Ontario GeoHub LIO Layers 13 & 14 polygon extractor (WGS84 GeoJSON)
    ├── etl_audit.py          # Freshness gate, spatial geocode remediation, XLSX parser & SQLite builder
    ├── model_capacity.py     # Little's Law bed deficit & primary-care / outpatient MD FTE model
    └── build_dashboard.py    # Cosine-projected SVG cartography & interactive HTML simulator generator
```

### Run End-to-End

```bash
# 1. Re-fetch raw public datasets & GeoHub boundaries (optional; raw files already included)
python src/ingest.py
python src/fetch_geohub.py

# 2. Run ETL, freshness gate, spatial remediation & SQLite build
python src/etl_audit.py

# 3. Compute 12-month queueing & physician capacity models
python src/model_capacity.py

# 4. Generate responsive 4:5 SVG infographic & interactive HTML dashboard
python src/build_dashboard.py
```

Open `outputs/interactive_dashboard.html` in any browser to test sensitivity assumptions live, preview mobile (`375px`) vs. desktop legibility, and export a `2160 × 2700` Retina PNG for LinkedIn.

---

## License & Attribution

* **Code & Analytical Models:** MIT License — Adeilson Da Costa (`@CostaJr007`).
* **Underlying Public Data:** Ontario Health (*Time Spent in Emergency Departments* via Open Nshipyard), Canadian Institute for Health Information (*NACRS 2025–2026* & *CMDB Hospital Beds 2024–2025*), Financial Accountability Office of Ontario (*2026 Health Sector Spending Plan Review*), and Land Information Ontario / Ontario GeoHub (*Open Government Licence – Ontario*).
