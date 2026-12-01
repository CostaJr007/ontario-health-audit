# LinkedIn Post Drafts — Ontario & Ottawa Emergency Care Audit

Both drafts follow the exact editorial structure of your **Building Faster Fund** post: sober, factual, zero sensationalism, exposing the structural mechanism hidden behind official metrics, and pointing readers to the auditable GitHub repository.

---

## Option 1 — Provincial + Ottawa Zoom (Matches Your BFF Post Cadence)

Ontario’s benchmark for moving an admitted emergency patient into a hospital bed is 8 hours. In August 2026, just 2 of 150 admitting hospital ERs met it.

Across Ottawa and eastern Ontario, 0 of 16 admitting hospitals met that threshold.

Ontario Health tracks emergency performance at the 90th percentile — the time within which 9 out of 10 visits are completed. Over the full 12-month period from September 2025 to August 2026, only 1 of 151 admitting ERs across the province averaged 8 hours or less (a small rural site with 66 admissions).

Public debate often treats ER crowding as a front-door problem caused by walk-in visits that belong in family clinics. The flow math tells a different story.

Over 12 months, 1.16 million low-urgency non-admitted visits consumed 3.6 million ER patient-hours across Ontario. Diverting half of them to outpatient clinics would take roughly 161 clinical physician FTEs province-wide (about 9 FTEs in Ottawa), alongside the ~2,106 family physician FTEs needed to attach 2.5 million unattached Ontarians.

By contrast, 750,167 patients who needed hospital admission spent 13.7 million hours waiting inside ERs — 3.8 times the capacity load of all low-urgency walk-ins combined. At any given hour, 1,563 ER stretchers in Ontario (119 across Ottawa’s five hospitals) are occupied 24/7 by patients already admitted and waiting for an upstairs bed.

Applying Little’s Law at an 85% ward occupancy ceiling, clearing that exit bottleneck requires roughly +1,350 staffed inpatient beds continuously available across Ontario (+103 in Ottawa alone). Instead, the Financial Accountability Office’s 2026 spending review projects funded hospital beds falling by 2,407 between 2025–26 and 2028–29.

There is also a denominator detail in the public data: 8 of Ontario’s 159 reported ER sites are non-admitting urgent care or specialty centres, and 20 multi-site hospital campuses had duplicate or mislocated coordinates in public geocodes that required remediation before mapping.

I built an end-to-end Python/SQLite audit reconciling Ontario Health site records with CIHI’s 2025–2026 NACRS release and published the capacity simulator and supporting tables on GitHub:
https://github.com/CostaJr007/ontario-health-audit

---

## Option 2 — Ottawa-First Local Angle (Strong for Ottawa Hiring Managers & Civic Network)

In Ottawa’s five hospital emergency rooms, an average of 119 stretchers are occupied 24 hours a day by patients who have already been admitted — and are simply waiting for an inpatient bed.

In August 2026, 0 of Ottawa’s 5 hospitals met Ontario’s 8-hour (90th percentile) admission target:
• The Ottawa Hospital – Civic: 32.3h P90 (17.0h mean)
• Queensway-Carleton Hospital: 30.9h P90 (and 4.7h average wait just to see a physician — slowest in Ontario)
• The Ottawa Hospital – General: 30.1h P90 (16.8h mean)
• Hôpital Montfort: 27.0h P90 (16.2h mean)
• CHEO: 21.1h P90 (11.5h mean)

Province-wide, only 2 of 150 admitting ERs met the 8-hour benchmark in August 2026.

To test what it would actually take to relieve the bottleneck, I reconciled 12 months of Ontario Health site data (Sept 2025 – Aug 2026) with CIHI’s 2025–2026 emergency and hospital bed tables and modeled both ends of the funnel:

1. Front door (doctors): Attaching Ottawa’s ~160,000 unattached residents takes ~135 family physician FTEs, while diverting 50% of Ottawa’s low-urgency ER walk-ins takes ~9 outpatient clinic physician FTEs. Yet across Ontario, admitted boarding consumes 3.8× more ER hours than all low-urgency walk-ins combined.
2. Exit door (beds): Using Little’s Law at a safe 85% ward occupancy ceiling, restoring the 8-hour admission benchmark requires +103 staffed inpatient beds across Ottawa (+35 Civic, +35 General, +16 Queensway-Carleton, +11 Montfort, +5 CHEO) and +1,350 across Ontario — while enacted provincial budgets project 2,407 fewer funded beds by 2028–29 (FAO 2026).

Full ETL audit, spatial remediation notes, and interactive capacity simulator:
https://github.com/CostaJr007/ontario-health-audit
