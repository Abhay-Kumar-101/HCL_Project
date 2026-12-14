# Problem Statement & KPI Definitions

## 1. Problem Statement
Hospital operations teams frequently struggle with fragmented admission logs, inconsistent date formatting, unrecorded discharge timestamps, same-day discharge edge cases, and overlapping patient or bed assignments. Without a standardized data pipeline and reliable capacity metrics, leadership cannot accurately track **Average Length of Stay (ALOS)**, **Bed Occupancy Percentage**, or identify **Peak-Load Days** that create emergency department boarding, elective surgery cancellations, and nurse-staffing bottlenecks.

This project builds an end-to-end **Hospital Admissions and Bed Occupancy Analytics** solution across:
- **Python** (`pandas`) for deterministic date parsing, anomaly detection (same-day discharges, missing discharge dates, overlapping stays, reversed dates, duplicates), and star-schema ETL.
- **Oracle SQL** (with a local runnable SQLite parity runner) for dimensional modeling, length-of-stay calculations, daily bed census expansion, and peak-load analytics views.
- **Power BI** (DAX measures, Power Query M transformations, `.pbip` project files) and a **Live Interactive Web Dashboard** (FastAPI + Plotly) with Department and Month slicers, drill-down views, and Peak-Load alert indicators.

---

## 2. Reporting Scope & Business Rules
- **Reporting Period:** `2026-01-01` to `2026-06-30` (181 calendar days, H1 2026)
- **Reporting Cutoff Date:** `2026-06-30`
- **Total Licensed Bed Capacity:** `180` beds across 6 departments:
  - `General Medicine`: 45 beds
  - `Cardiology`: 30 beds
  - `Orthopedics`: 30 beds
  - `Emergency & Trauma`: 30 beds
  - `Pediatrics`: 25 beds
  - `ICU / Critical Care`: 20 beds

### Edge-Case Handling Rules
| Edge Case | Detection Rule | Analytical Treatment |
|---|---|---|
| **Same-Day Discharge** | `TRUNC(admission_dt) = TRUNC(discharge_dt)` | `los_calendar_days = 0`, `same_day_discharge_flag = 1`, `effective_bed_days = 1` (occupies bed for 1 calendar day on the date of stay). Exact hours stored in `los_hours`. |
| **Missing Discharge Date** | `discharge_dt IS NULL` | Flagged `missing_discharge_flag = 1`, `stay_status = 'Active / Open'`. Imputed to reporting cutoff (`2026-06-30`) for interim census/occupancy (`census_end_date = 2026-07-01`), excluded from completed-discharge ALOS unless explicitly included as interim ALOS. |
| **Overlapping Stays (Patient-Level)** | Same `patient_id` with `adm_2 < eff_dis_1` | Flagged `patient_overlap_flag = 1` in Data Quality Report for clinical audit (possible unrecorded transfer/readmission error). |
| **Overlapping Stays (Bed-Level)** | Same `bed_id` occupied by two patients simultaneously | Flagged `bed_overlap_flag = 1`; reassigned during cleaning to an available bed/overflow slot in the same department (`bed_reassigned_flag = 1`) so bed-level census never exceeds 100% per physical bed, while preserving `raw_bed_id`. |
| **Reversed Dates / Duplicates** | `discharge_dt < admission_dt` or duplicate `admission_id` | Exact duplicates deduplicated; reversed-date records quarantined into `data/processed/quarantined_admissions.csv`. |

---

## 3. KPI Definitions

| KPI Name | Formula | Grain / Scope | Target / Threshold |
|---|---|---|---|
| **Total Admissions** | `COUNT(DISTINCT admission_id)` | Clean valid admissions in period | Volume tracking |
| **Completed Discharges** | `COUNT(admission_id)` where `missing_discharge_flag = 0` | Discharged patients | Throughput tracking |
| **Active / Open Stays** | `COUNT(admission_id)` where `missing_discharge_flag = 1` | Currently admitted at cutoff | WIP census |
| **Average Length of Stay (ALOS - Calendar Days)** | `AVG(discharge_date - admission_date)` for completed stays (`0` for same-day) | Completed stays | Benchmark: 3.5 – 5.0 days |
| **Average Length of Stay (ALOS - Effective Bed-Days)** | `AVG(effective_bed_days)` where same-day = `1`, multi-day = `discharge_date - admission_date` | Completed stays (or all stays w/ cutoff) | Capacity planning |
| **Total Occupied Bed-Days** | `SUM(daily_occupied_beds)` across all days in selected period/department | Daily census grain | Must equal clipped `effective_bed_days` |
| **Available Bed-Days** | `SUM(department_licensed_beds)` across all calendar days in selected period | Daily capacity grain | `180 * 181 = 32,580` bed-days (H1) |
| **Bed Occupancy Percentage (%)** | `(Total Occupied Bed-Days / Available Bed-Days) * 100` | Hospital / Department / Month / Day | Optimal: 75%–85%; High Stress: ≥85%; Critical: ≥90% |
| **Peak-Load Days Count** | `COUNT(date)` where `Daily Occupancy % >= 85.0%` | Daily hospital or department grain | Alert threshold ≥85% |
| **Same-Day Discharge Rate (%)** | `(Same-Day Discharges / Completed Discharges) * 100` | Department / Month | Short-stay efficiency |
| **Bed Turnover Rate** | `Total Discharges / Licensed Beds` | Period / Department | Patients per bed |
