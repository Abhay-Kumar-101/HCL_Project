# Manual Length-of-Stay (LOS) Verification — 20 Patient Audit

To guarantee 100% accuracy across Python ETL, Oracle SQL queries, and Power BI DAX measures, **20 representative patient admissions** (spanning standard multi-day stays, month-boundary crossings, same-day discharges, active open stays, stale missing-discharge anomalies, patient-level overlaps, and bed-level double bookings) were manually audited from raw hospital timestamps (`data/verification/manual_los_verification_20_patients.csv`).

## Audit Rules Applied
- **Standard Discharged Stay:** `Calendar LOS = discharge_date - admission_date`; `Effective Bed-Days = Calendar LOS`.
- **Same-Day Discharge (`admission_date == discharge_date`):** `Calendar LOS = 0`; `Effective Bed-Days = 1` (single calendar day bed utilization); exact duration tracked in `los_hours`.
- **Active Open Stay (Missing Discharge ≥ 2026-06-01):** `Calendar LOS = NULL` (excluded from completed-stay ALOS); imputed through `2026-06-30` cutoff inclusive (`Effective Bed-Days = (2026-06-30 - admission_date) + 1`).
- **Stale Missing Discharge (< 2026-06-01):** `Calendar LOS = NULL`; flagged `stale_missing_discharge_flag = 1` and imputed using department median completed LOS (`Effective Bed-Days = dept_median_los`).
- **Overlapping Stays:** Patient-level overlaps flagged (`patient_overlap_flag = 1`); bed-level double bookings reassigned (`bed_reassigned_flag = 1`); LOS remains true stay duration.

## 20-Patient Manual Verification Table

| # | Admission ID | Patient ID | Department | Raw Admission Timestamp | Raw Discharge Timestamp | Cleaned Stay Status | Manual Calendar LOS | Manual Eff. Bed-Days | Exact Hours | Edge Case / Audit Note |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `ADM-000015` | `PAT-00795` | Orthopedics | `2026-01-01 06:15:00` | `2026-01-03 13:45:00` | Discharged | 2 | 2 | 55.50 | Standard multi-day stay |
| 2 | `ADM-000030` | `PAT-02294` | Emergency & Trauma | `2026-01-01 07:00:00` | `03/01/2026 13:00` | Discharged | 2 | 2 | 54.00 | Mixed `DD/MM/YYYY` format parsed |
| 3 | `ADM-000002` | `PAT-00062` | Cardiology | `2026-01-01 07:45:00` | `04-Jan-2026 14:15` | Discharged | 3 | 3 | 78.50 | Mixed `DD-Mon-YYYY` format parsed |
| 4 | `ADM-000010` | `PAT-00447` | General Medicine | `2026-01-01 08:00:00` | `2026-01-04 10:15:00` | Discharged | 3 | 3 | 74.25 | Standard multi-day stay |
| 5 | `ADM-000036` | `PAT-00582` | Emergency & Trauma | `2026-01-01 09:50:00` | `2026-01-04 16:30:00` | Discharged | 3 | 3 | 78.67 | Standard multi-day stay |
| 6 | `ADM-000007` | `PAT-00015` | General Medicine | `01/01/2026 10:20` | `2026-01-04 12:00:00` | Discharged | 3 | 3 | 73.67 | Mixed `DD/MM/YYYY` admission parsed |
| 7 | `ADM-000006` | `PAT-00733` | General Medicine | `2026-01-01 11:15:00` | `2026-01-02 08:45:00` | Discharged | 1 | 1 | 21.50 | Overnight 1-day stay |
| 8 | `ADM-000009` | `PAT-00758` | General Medicine | `01-Jan-2026 12:00` | `2026-01-07 18:30:00` | Discharged | 6 | 6 | 150.50 | Mixed `DD-Mon-YYYY` admission parsed |
| 9 | `ADM-000572` | `PAT-00814` | General Medicine | `14/01/2026 13:00` | `2026-02-04 13:15:00` | Discharged | 21 | 21 | 504.25 | Month-crossing: 18 days Jan + 3 days Feb |
| 10 | `ADM-000618` | `PAT-00025` | General Medicine | `15-Jan-2026 09:20` | `04/02/2026 17:00` | Discharged | 20 | 20 | 487.67 | Month-crossing: 17 days Jan + 3 days Feb |
| 11 | `ADM-000040` | `PAT-00338` | Emergency & Trauma | `2026-01-01 15:50:00` | `2026-01-01 19:13:03` | Discharged | 0 | 1 | 3.38 | **Same-day discharge** (0 cal / 1 bed-day) |
| 12 | `ADM-000027` | `PAT-00371` | Emergency & Trauma | `01/01/2026 21:00` | `01/01/2026 23:30` | Discharged | 0 | 1 | 2.50 | **Same-day discharge** (0 cal / 1 bed-day) |
| 13 | `ADM-000033` | `PAT-00557` | Emergency & Trauma | `01-Jan-2026 21:45` | `01/01/2026 23:30` | Discharged | 0 | 1 | 1.75 | **Same-day discharge** (0 cal / 1 bed-day) |
| 14 | `ADM-000055` | `PAT-00535` | General Medicine | `2026-01-02 07:20:00` | `2026-01-02 18:33:28` | Discharged | 0 | 1 | 11.22 | **Same-day discharge** (0 cal / 1 bed-day) |
| 15 | `ADM-006893` | `PAT-02252` | Cardiology | `17/06/2026 15:45` | *(blank)* | Active / Open | NULL | 14 | NULL | **Missing discharge (active)**: Jun 17–30 incl. |
| 16 | `ADM-006939` | `PAT-02001` | General Medicine | `2026-06-18 07:15:00` | *(blank)* | Active / Open | NULL | 13 | NULL | **Missing discharge (active)**: Jun 18–30 incl. |
| 17 | `ADM-000173` | `PAT-00502` | General Medicine | `2026-01-05 21:00:00` | *(blank)* | Missing Discharge (Imputed) | NULL | 4 | NULL | **Stale missing discharge**: imputed 4d median |
| 18 | `ADM-000614` | `PAT-00169` | General Medicine | `2026-01-15 10:50:00` | `2026/01/23 16:15` | Discharged | 8 | 8 | 197.42 | **Patient-level overlap** flagged (`YYYY/MM/DD`) |
| 19 | `ADM-007498` | `PAT-01886` | Cardiology | `05/01/2026 18:20` | `2026-01-07 18:20:00` | Discharged | 2 | 2 | 48.00 | **Bed double-booking** (`CARD-021 -> CARD-001`) |
| 20 | `ADM-000164` | `PAT-01657` | Cardiology | `2026-01-05 20:40:00` | `2026-01-07 12:00:00` | Discharged | 2 | 2 | 39.33 | **Bed double-booking** (`CARD-001 -> CARD-002`) |

All 20 manual calculations are automatically cross-checked against both Python (`fact_admissions.csv`) and SQL (`FACT_ADMISSIONS` via SQLite parity runner) in `tests/test_verification.py`.
