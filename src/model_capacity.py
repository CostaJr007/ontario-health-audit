"""
Queueing & Workforce Capacity Model for Ontario & Ottawa Emergency Care.

Implements:
1. Target Compliance Audit (August 2026 latest snapshot + 12-month Sep 2025 - Aug 2026):
   - Admitted ED Length of Stay vs. 8.0-hour provincial P90 target.
   - Low-Urgency Non-Admitted Stay vs. 4.0-hour provincial P90 target.
2. Inpatient Bed Deficit via Little's Law (L = lambda * W):
   - Computes 24/7 ED stretcher census occupied by admitted patients waiting for beds.
   - Derives staffed inpatient beds required (at 85% safe acute occupancy threshold)
     under both Empirical Target-Restoring baseline (mean <= 4.85h, corresponding to
     sites actually meeting P90 <= 8.0h) and Conservative baseline (mean <= 8.0h).
   - Contrasts required bed additions against FAO 2026 projected -2,407 funded bed cut.
3. Primary Care & Outpatient Physician FTE Model:
   - Compares ER capacity hours consumed by Low-Urgency visits vs. Admitted Boarding.
   - Estimates outpatient clinical MD FTEs needed to divert 50% or 100% of low-urgency
     ER visits (at 3,600 encounters/year per 1.0 clinical FTE).
   - Estimates full-scope Family Physician FTEs needed to attach Ontario's 2.5M+
     unattached residents (sensitivity across 1,187 Ontario panel vs. 1,380 national avg).
"""

from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = PROJECT_ROOT / "data" / "processed"
DB_PATH = PROC_DIR / "ontario_health_audit.sqlite"

HOURS_PER_YEAR = 365.0 * 24.0  # 8,760 hours (2025-09 through 2026-08 = 365 days)
SAFE_ACUTE_OCCUPANCY = 0.85    # Standard queuing stability ceiling for acute wards
OUTPATIENT_ENCOUNTERS_PER_FTE = 3600.0  # 18 visits/day * 200 clinical days/yr
ONTARIO_AVG_PANEL = 1187.0     # CFPC / Ontario active family physician panel benchmark
CANADA_AVG_PANEL = 1380.0      # National mid-point panel benchmark (1,351 - 1,430)
CLINICAL_FTE_RATIO = 0.80      # Typical share of headcount physician clinical primary care FTE
ONTARIO_UNATTACHED_POP = 2_500_000  # OMA benchmark (>2.5M Ontarians without family doctor)
OTTAWA_UNATTACHED_POP = 160_000     # Ottawa local primary care gap benchmark (~15% of ~1.1M)


def run_capacity_models() -> dict[str, Any]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 1. Empirical healthy mean admitted stay when P90 <= 8.0h is actually achieved
    cur.execute(
        """
        SELECT
            COUNT(*) AS site_months,
            SUM(cases) AS total_cases,
            SUM(patient_hours) / SUM(cases) AS empirical_healthy_mean_h
        FROM fact_er_monthly
        WHERE indicator = 'admitted_stay'
          AND month BETWEEN '2025-09' AND '2026-08'
          AND p90_hours <= 8.0
        """
    )
    emp_row = dict(cur.fetchone())
    healthy_mean_h = round(float(emp_row["empirical_healthy_mean_h"]), 2)

    # 2. Latest month (2026-08) compliance across Ontario & Ottawa
    cur.execute(
        """
        SELECT
            f.snum,
            h.hospital_name,
            h.lat,
            h.lon,
            h.is_ottawa_core,
            h.is_eastern_ontario,
            f.indicator,
            f.mean_hours,
            f.p90_hours,
            f.cases
        FROM fact_er_monthly f
        JOIN dim_hospital h ON h.snum = f.snum
        WHERE f.month = '2026-08'
        """
    )
    aug_rows = [dict(r) for r in cur.fetchall()]
    aug_adm = [r for r in aug_rows if r["indicator"] == "admitted_stay"]
    aug_low = [r for r in aug_rows if r["indicator"] == "low_urgency_stay"]
    aug_pia = [r for r in aug_rows if r["indicator"] == "first_assessment"]

    met_8h_aug = [r for r in aug_adm if r["p90_hours"] <= 8.0]
    met_4h_aug = [r for r in aug_low if r["p90_hours"] <= 4.0]

    # 3. Hospital-by-Hospital 12-Month Flow & Little's Law Bed Deficit (2025-09 to 2026-08)
    cur.execute(
        """
        SELECT
            h.snum,
            h.hospital_name,
            h.lat,
            h.lon,
            h.is_admitting_er,
            h.is_ottawa_core,
            h.is_eastern_ontario,
            f.month,
            f.indicator,
            f.mean_hours,
            f.p90_hours,
            f.cases,
            f.patient_hours
        FROM dim_hospital h
        JOIN fact_er_monthly f ON h.snum = f.snum
        WHERE f.month BETWEEN '2025-09' AND '2026-08'
        """
    )
    m12_rows = [dict(r) for r in cur.fetchall()]

    # Aggregate per hospital across 12 months
    hosp_index: dict[str, dict[str, Any]] = {}
    cur.execute("SELECT * FROM dim_hospital ORDER BY snum")
    for h in cur.fetchall():
        hd = dict(h)
        hosp_index[hd["snum"]] = {
            "snum": hd["snum"],
            "hospital_name": hd["hospital_name"],
            "lat": hd["lat"],
            "lon": hd["lon"],
            "is_admitting_er": hd["is_admitting_er"],
            "is_ottawa_core": hd["is_ottawa_core"],
            "is_eastern_ontario": hd["is_eastern_ontario"],
            "adm_cases_12m": 0,
            "adm_hours_12m": 0.0,
            "adm_p90_weighted_num": 0.0,
            "adm_excess_hours_target": 0.0,
            "adm_excess_hours_conserv8": 0.0,
            "low_cases_12m": 0,
            "low_hours_12m": 0.0,
            "low_p90_weighted_num": 0.0,
            "high_cases_12m": 0,
            "high_hours_12m": 0.0,
            "pia_cases_12m": 0,
            "pia_hours_12m": 0.0,
            "pia_p90_weighted_num": 0.0,
            "aug2026_adm_p90": None,
            "aug2026_adm_mean": None,
            "aug2026_adm_cases": 0,
            "aug2026_low_p90": None,
            "aug2026_pia_mean": None,
            "aug2026_pia_p90": None,
        }

    for r in m12_rows:
        rec = hosp_index[r["snum"]]
        ind = r["indicator"]
        c = int(r["cases"])
        ph = float(r["patient_hours"])
        mh = float(r["mean_hours"])
        p90 = float(r["p90_hours"])

        if ind == "admitted_stay":
            rec["adm_cases_12m"] += c
            rec["adm_hours_12m"] += ph
            rec["adm_p90_weighted_num"] += p90 * c
            rec["adm_excess_hours_target"] += max(0.0, mh - healthy_mean_h) * c
            rec["adm_excess_hours_conserv8"] += max(0.0, mh - 8.0) * c
        elif ind == "low_urgency_stay":
            rec["low_cases_12m"] += c
            rec["low_hours_12m"] += ph
            rec["low_p90_weighted_num"] += p90 * c
        elif ind == "high_urgency_stay":
            rec["high_cases_12m"] += c
            rec["high_hours_12m"] += ph
        elif ind == "first_assessment":
            rec["pia_cases_12m"] += c
            rec["pia_hours_12m"] += ph
            rec["pia_p90_weighted_num"] += p90 * c

    for r in aug_rows:
        rec = hosp_index[r["snum"]]
        if r["indicator"] == "admitted_stay":
            rec["aug2026_adm_p90"] = r["p90_hours"]
            rec["aug2026_adm_mean"] = r["mean_hours"]
            rec["aug2026_adm_cases"] = r["cases"]
        elif r["indicator"] == "low_urgency_stay":
            rec["aug2026_low_p90"] = r["p90_hours"]
        elif r["indicator"] == "first_assessment":
            rec["aug2026_pia_mean"] = r["mean_hours"]
            rec["aug2026_pia_p90"] = r["p90_hours"]

    hospital_model_rows: list[dict[str, Any]] = []
    for snum, rec in hosp_index.items():
        adm_c = rec["adm_cases_12m"]
        low_c = rec["low_cases_12m"]
        pia_c = rec["pia_cases_12m"]

        adm_mean = round(rec["adm_hours_12m"] / adm_c, 2) if adm_c else None
        adm_p90 = round(rec["adm_p90_weighted_num"] / adm_c, 2) if adm_c else None
        low_mean = round(rec["low_hours_12m"] / low_c, 2) if low_c else None
        low_p90 = round(rec["low_p90_weighted_num"] / low_c, 2) if low_c else None
        pia_mean = round(rec["pia_hours_12m"] / pia_c, 2) if pia_c else None
        pia_p90 = round(rec["pia_p90_weighted_num"] / pia_c, 2) if pia_c else None

        stretchers_24_7 = round(rec["adm_hours_12m"] / HOURS_PER_YEAR, 2)
        beds_needed_target = round((rec["adm_excess_hours_target"] / HOURS_PER_YEAR) / SAFE_ACUTE_OCCUPANCY, 2)
        beds_needed_conserv = round((rec["adm_excess_hours_conserv8"] / HOURS_PER_YEAR) / SAFE_ACUTE_OCCUPANCY, 2)
        low_spaces_24_7 = round(rec["low_hours_12m"] / HOURS_PER_YEAR, 2)
        clinic_md_fte_50pct = round((0.5 * low_c) / OUTPATIENT_ENCOUNTERS_PER_FTE, 2)

        hospital_model_rows.append(
            {
                "snum": snum,
                "hospital_name": rec["hospital_name"],
                "lat": rec["lat"],
                "lon": rec["lon"],
                "is_admitting_er": rec["is_admitting_er"],
                "is_ottawa_core": rec["is_ottawa_core"],
                "is_eastern_ontario": rec["is_eastern_ontario"],
                "adm_cases_12m": adm_c,
                "adm_mean_h_12m": adm_mean,
                "adm_p90_h_12m": adm_p90,
                "aug2026_adm_mean_h": rec["aug2026_adm_mean"],
                "aug2026_adm_p90_h": rec["aug2026_adm_p90"],
                "aug2026_met_8h_target": (
                    1 if (rec["aug2026_adm_p90"] is not None and rec["aug2026_adm_p90"] <= 8.0) else 0
                ),
                "boarded_stretchers_24_7": stretchers_24_7,
                "staffed_beds_needed_target_85occ": beds_needed_target,
                "staffed_beds_needed_conserv_85occ": beds_needed_conserv,
                "low_cases_12m": low_c,
                "low_mean_h_12m": low_mean,
                "low_p90_h_12m": low_p90,
                "aug2026_low_p90_h": rec["aug2026_low_p90"],
                "low_urgency_spaces_24_7": low_spaces_24_7,
                "clinic_md_fte_to_divert_50pct_low": clinic_md_fte_50pct,
                "pia_cases_12m": pia_c,
                "pia_mean_h_12m": pia_mean,
                "pia_p90_h_12m": pia_p90,
                "aug2026_pia_mean_h": rec["aug2026_pia_mean"],
                "aug2026_pia_p90_h": rec["aug2026_pia_p90"],
            }
        )

    # Sort descending by staffed beds needed
    hospital_model_rows.sort(key=lambda x: x["staffed_beds_needed_target_85occ"], reverse=True)

    # Export hospital-level capacity CSV
    csv_out = PROC_DIR / "hospital_capacity_model_12m.csv"
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(hospital_model_rows[0].keys()))
        writer.writeheader()
        writer.writerows(hospital_model_rows)

    # 4. Aggregate Provincial vs. Ottawa Core Summaries
    def summarize_group(rows_subset: list[dict[str, Any]]) -> dict[str, Any]:
        tot_adm = sum(r["adm_cases_12m"] for r in rows_subset)
        tot_adm_h = sum((r["adm_mean_h_12m"] or 0.0) * r["adm_cases_12m"] for r in rows_subset)
        tot_adm_p90_num = sum((r["adm_p90_h_12m"] or 0.0) * r["adm_cases_12m"] for r in rows_subset)
        tot_low = sum(r["low_cases_12m"] for r in rows_subset)
        tot_low_h = sum((r["low_mean_h_12m"] or 0.0) * r["low_cases_12m"] for r in rows_subset)
        tot_pia = sum(r["pia_cases_12m"] for r in rows_subset)
        tot_pia_h = sum((r["pia_mean_h_12m"] or 0.0) * r["pia_cases_12m"] for r in rows_subset)

        admitting_aug = [r for r in rows_subset if r["aug2026_adm_p90_h"] is not None]
        met_8h = [r for r in admitting_aug if r["aug2026_adm_p90_h"] <= 8.0]
        low_aug_sub = [r for r in rows_subset if r["aug2026_low_p90_h"] is not None]
        met_4h = [r for r in low_aug_sub if r["aug2026_low_p90_h"] <= 4.0]
        admitting_12m = [r for r in rows_subset if r["adm_p90_h_12m"] is not None]
        met_8h_12m = [r for r in admitting_12m if r["adm_p90_h_12m"] <= 8.0]

        return {
            "total_sites": len(rows_subset),
            "admitting_sites_aug2026": len(admitting_aug),
            "sites_meeting_8h_p90_aug2026": len(met_8h),
            "sites_meeting_8h_p90_12m": len(met_8h_12m),
            "admitting_sites_12m": len(admitting_12m),
            "sites_meeting_4h_low_p90_aug2026": len(met_4h),
            "low_urgency_sites_aug2026": len(low_aug_sub),
            "admitted_cases_12m": tot_adm,
            "admitted_patient_hours_12m": round(tot_adm_h, 1),
            "admitted_weighted_mean_h": round(tot_adm_h / tot_adm, 2) if tot_adm else 0.0,
            "admitted_weighted_p90_h": round(tot_adm_p90_num / tot_adm, 2) if tot_adm else 0.0,
            "boarded_stretchers_24_7": round(tot_adm_h / HOURS_PER_YEAR, 1),
            "staffed_beds_needed_target_85occ": round(
                sum(r["staffed_beds_needed_target_85occ"] for r in rows_subset), 1
            ),
            "staffed_beds_needed_conserv_85occ": round(
                sum(r["staffed_beds_needed_conserv_85occ"] for r in rows_subset), 1
            ),
            "low_urgency_cases_12m": tot_low,
            "low_urgency_patient_hours_12m": round(tot_low_h, 1),
            "low_urgency_weighted_mean_h": round(tot_low_h / tot_low, 2) if tot_low else 0.0,
            "low_urgency_spaces_24_7": round(tot_low_h / HOURS_PER_YEAR, 1),
            "admitted_to_low_urgency_hour_ratio": round(tot_adm_h / tot_low_h, 2) if tot_low_h else 0.0,
            "clinic_md_fte_divert_50pct_low": round((0.5 * tot_low) / OUTPATIENT_ENCOUNTERS_PER_FTE, 1),
            "clinic_md_fte_divert_100pct_low": round(tot_low / OUTPATIENT_ENCOUNTERS_PER_FTE, 1),
            "first_assessment_cases_12m": tot_pia,
            "first_assessment_weighted_mean_h": round(tot_pia_h / tot_pia, 2) if tot_pia else 0.0,
        }

    ontario_summary = summarize_group(hospital_model_rows)
    ottawa_rows = [r for r in hospital_model_rows if r["is_ottawa_core"] == 1]
    ottawa_summary = summarize_group(ottawa_rows)
    east_rows = [r for r in hospital_model_rows if r["is_eastern_ontario"] == 1]
    east_summary = summarize_group(east_rows)

    # Monthly trend across Ontario & Ottawa (2025-08 to 2026-08)
    cur.execute(
        """
        SELECT
            f.month,
            f.indicator,
            SUM(f.cases) AS cases,
            ROUND(SUM(f.patient_hours) / SUM(f.cases), 2) AS mean_h,
            ROUND(SUM(f.p90_hours * f.cases) / SUM(f.cases), 2) AS p90_h,
            SUM(CASE WHEN h.is_ottawa_core = 1 THEN f.cases ELSE 0 END) AS ottawa_cases,
            ROUND(
                SUM(CASE WHEN h.is_ottawa_core = 1 THEN f.patient_hours ELSE 0 END) /
                NULLIF(SUM(CASE WHEN h.is_ottawa_core = 1 THEN f.cases ELSE 0 END), 0),
                2
            ) AS ottawa_mean_h,
            ROUND(
                SUM(CASE WHEN h.is_ottawa_core = 1 THEN f.p90_hours * f.cases ELSE 0 END) /
                NULLIF(SUM(CASE WHEN h.is_ottawa_core = 1 THEN f.cases ELSE 0 END), 0),
                2
            ) AS ottawa_p90_h
        FROM fact_er_monthly f
        JOIN dim_hospital h ON h.snum = f.snum
        GROUP BY f.month, f.indicator
        ORDER BY f.month, f.indicator
        """
    )
    monthly_trends = [dict(r) for r in cur.fetchall()]

    # CIHI Ottawa baseline beds
    cur.execute(
        """
        SELECT hospital_name, total_acute_beds, mental_health_beds, rehab_beds, ltc_beds, total_hospital_beds
        FROM fact_cihi_hospital_beds
        WHERE hospital_name LIKE '%Ottawa Hospital%'
           OR hospital_name LIKE '%Montfort%'
           OR hospital_name LIKE '%Queensway Carleton%'
           OR hospital_name LIKE '%Eastern Ontario%'
        ORDER BY total_hospital_beds DESC
        """
    )
    ottawa_cihi_beds = [dict(r) for r in cur.fetchall()]
    conn.close()

    primary_care_workforce = {
        "ontario": {
            "unattached_residents_estimate": ONTARIO_UNATTACHED_POP,
            "family_md_fte_at_ontario_panel_1187": round(ONTARIO_UNATTACHED_POP / ONTARIO_AVG_PANEL),
            "family_md_fte_at_canada_panel_1380": round(ONTARIO_UNATTACHED_POP / CANADA_AVG_PANEL),
            "family_md_headcount_at_080_clinical_fte": round(
                (ONTARIO_UNATTACHED_POP / ONTARIO_AVG_PANEL) / CLINICAL_FTE_RATIO
            ),
        },
        "ottawa": {
            "unattached_residents_estimate": OTTAWA_UNATTACHED_POP,
            "family_md_fte_at_ontario_panel_1187": round(OTTAWA_UNATTACHED_POP / ONTARIO_AVG_PANEL),
            "family_md_fte_at_canada_panel_1380": round(OTTAWA_UNATTACHED_POP / CANADA_AVG_PANEL),
            "family_md_headcount_at_080_clinical_fte": round(
                (OTTAWA_UNATTACHED_POP / ONTARIO_AVG_PANEL) / CLINICAL_FTE_RATIO
            ),
        },
    }

    policy_context = {
        "fao_2026_funded_beds_2025_26": 35850,
        "fao_2026_projected_funded_beds_2028_29": 33443,
        "fao_2026_funded_bed_change": -2407,
        "cihi_2024_25_ontario_acute_beds": 23290,
        "cihi_2024_25_ontario_total_beds_excl_ltc": 23290 + 4935 + 2609,
        "cihi_2025_26_ontario_admitted_p90_h": 38.3,
        "cihi_2025_26_ontario_admitted_median_h": 13.5,
    }

    summary_payload = {
        "modeled_at_utc": datetime.now(timezone.utc).isoformat(),
        "window_12m": "2025-09 to 2026-08",
        "latest_month": "2026-08",
        "assumptions": {
            "empirical_healthy_admitted_mean_hours": healthy_mean_h,
            "empirical_healthy_basis": (
                f"Case-weighted mean across {emp_row['site_months']} Ontario hospital-months "
                f"({emp_row['total_cases']:,} admissions) that met P90 <= 8.0h"
            ),
            "safe_acute_occupancy_target": SAFE_ACUTE_OCCUPANCY,
            "outpatient_encounters_per_clinical_fte": OUTPATIENT_ENCOUNTERS_PER_FTE,
            "ontario_family_md_panel": ONTARIO_AVG_PANEL,
            "canada_family_md_panel": CANADA_AVG_PANEL,
            "clinical_fte_to_headcount_ratio": CLINICAL_FTE_RATIO,
        },
        "ontario": ontario_summary,
        "ottawa_core_5_hospitals": ottawa_summary,
        "eastern_ontario_region": east_summary,
        "ottawa_hospital_breakdown": ottawa_rows,
        "ottawa_cihi_beds_2024_25": ottawa_cihi_beds,
        "primary_care_workforce_gap": primary_care_workforce,
        "fao_and_cihi_policy_context": policy_context,
        "sites_meeting_8h_aug2026": [
            {
                "snum": r["snum"],
                "hospital_name": r["hospital_name"],
                "mean_hours": r["mean_hours"],
                "p90_hours": r["p90_hours"],
                "cases": r["cases"],
            }
            for r in met_8h_aug
        ],
        "top_15_bed_bottleneck_hospitals": hospital_model_rows[:15],
        "monthly_trends": monthly_trends,
    }

    (PROC_DIR / "capacity_model_summary.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary_payload


def main() -> None:
    res = run_capacity_models()
    on = res["ontario"]
    ott = res["ottawa_core_5_hospitals"]
    pc = res["primary_care_workforce_gap"]
    print("=== CAPACITY & WORKFORCE MODEL SUMMARY (2025-09 to 2026-08) ===")
    print(
        f"August 2026 Target Compliance (P90 <= 8h Admitted): "
        f"{on['sites_meeting_8h_p90_aug2026']} of {on['admitting_sites_aug2026']} admitting ERs in Ontario "
        f"({ott['sites_meeting_8h_p90_aug2026']} of {ott['admitting_sites_aug2026']} in Ottawa)"
    )
    print(
        f"12-Month Target Compliance (P90 <= 8h Admitted): "
        f"{on['sites_meeting_8h_p90_12m']} of {on['admitting_sites_12m']} admitting ERs"
    )
    print(
        f"Ontario ER Stretchers Blocked 24/7 by Admitted Patients: {on['boarded_stretchers_24_7']} "
        f"(vs {on['low_urgency_spaces_24_7']} spaces for ALL low-urgency visits -> "
        f"{on['admitted_to_low_urgency_hour_ratio']}x more hours!)"
    )
    print(
        f"Staffed Inpatient Beds Needed (@85% occ): Ontario = {on['staffed_beds_needed_target_85occ']} "
        f"(conservative: {on['staffed_beds_needed_conserv_85occ']}) | "
        f"Ottawa = {ott['staffed_beds_needed_target_85occ']} (conservative: {ott['staffed_beds_needed_conserv_85occ']})"
    )
    print(
        f"Outpatient MD FTEs to Divert 50% of Low-Urgency ER Visits: "
        f"Ontario = {on['clinic_md_fte_divert_50pct_low']} FTE | Ottawa = {ott['clinic_md_fte_divert_50pct_low']} FTE"
    )
    print(
        f"Family Physician FTEs to Attach Unattached Population: "
        f"Ontario = {pc['ontario']['family_md_fte_at_ontario_panel_1187']} FTE "
        f"({pc['ontario']['family_md_headcount_at_080_clinical_fte']} headcount) | "
        f"Ottawa = {pc['ottawa']['family_md_fte_at_ontario_panel_1187']} FTE"
    )


if __name__ == "__main__":
    main()
