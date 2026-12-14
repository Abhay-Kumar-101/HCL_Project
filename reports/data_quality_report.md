# Data Quality Report — Hospital Admissions & Bed Occupancy (H1 2026)

**Audit Source:** [raw_hospital_admissions.csv](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/data/raw/raw_hospital_admissions.csv) -> [clean_admissions.py](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/scripts/clean_admissions.py)  
**Machine-Readable Summary:** [data_quality_summary.json](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/reports/data_quality_summary.json)  
**Detailed Issue Log:** [data_quality_issues.csv](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/reports/data_quality_issues.csv)

---

## 1. Ingestion & Cleansing Funnel

| Stage | Record Count | Notes |
|---|---:|---|
| **Raw Export Rows** | **7,543** | Multi-format timestamps (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-Mon-YYYY`, `YYYY/MM/DD`) |
| Duplicate `admission_id` Removed | -14 | Kept first occurrence; logged in `data_quality_issues.csv` |
| Invalid / Reversed Timestamps Quarantined | -8 | `discharge_dt < admission_dt` (`ADM-007522` through `ADM-007529`) -> [quarantined_admissions.csv](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/data/processed/quarantined_admissions.csv) |
| **Clean Valid Admissions (`FACT_ADMISSIONS`)** | **7,521** | 100% loaded into Star Schema & SQLite/Oracle parity views |

---

## 2. Specific Edge-Case & Anomaly Audit

| Anomaly Category | Count | Detection Rule | Applied Resolution |
|---|---:|---|---|
| **Department Casing / Whitespace** | 1,287 | Leading/trailing spaces, double spaces, uppercase/lowercase | Normalized to canonical 6-department master list (`dim_department.csv`) |
| **Same-Day Discharges** | 952 | `admission_date == discharge_date` | Set `los_calendar_days = 0`, `effective_bed_days = 1`, exact duration preserved in `los_hours`, `same_day_discharge_flag = 1` |
| **Active Open Stays (Missing Discharge ≥ 2026-06-01)** | 143 | `discharge_dt IS NULL` & `admission_date >= 2026-06-01` | Status set to `Active / Open`; `los_calendar_days = NULL`; imputed through `2026-06-30` cutoff for daily census |
| **Stale Missing Discharge Anomalies (< 2026-06-01)** | 5 | `discharge_dt IS NULL` & `admission_date < 2026-06-01` | Status set to `Missing Discharge (Imputed)`; imputed using department median completed LOS to prevent multi-month phantom occupancy |
| **Patient-Level Overlapping Stays** | 22 | Same `patient_id` with overlapping stay dates | Flagged `patient_overlap_flag = 1` for clinical/transfer audit |
| **Bed-Level Double Bookings** | 215 | Same `bed_id` assigned to overlapping patients | Preserved `raw_bed_id`, reassigned to free licensed bed or overflow slot (`4` overflow beds created), set `bed_reassigned_flag = 1` |

---

## 3. Mathematical Parity & Integrity Checks
- **Zero Remaining Bed Collisions:** Verified via SQL `LAG()` window check (`REMAINING_BED_OVERLAPS = 0`).
- **Daily Census vs. Admission Bed-Days Parity:**
  - `SUM(FACT_DAILY_BED_OCCUPANCY.occupied_beds)` = **26,130 bed-days**
  - `SUM(FACT_ADMISSIONS.effective_bed_days)` = **26,130 bed-days**
  - **Parity Check:** **PASSED** (`26,130 == 26,130`)
- **20-Patient Manual Audit:** All 20 manually verified admissions in [manual_los_verification_20_patients.csv](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/data/verification/manual_los_verification_20_patients.csv) match both Python ETL and SQLite/Oracle SQL views (`tests/test_verification.py`).
