# Star-Schema & ER Data Model

This analytics model follows a Kimball **Star Schema** optimized for Oracle SQL analytics and Power BI DirectQuery/Import mode, supported by a daily census bridge/fact table (`fact_daily_bed_occupancy`) so occupancy percentage slices cleanly by **Department**, **Month**, and **Day** without double-counting multi-day stays.

## Star Schema Diagram (Mermaid)

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ADMISSIONS : "admission_date_key"
    DIM_DATE ||--o{ FACT_DAILY_BED_OCCUPANCY : "date_key"
    DIM_DEPARTMENT ||--o{ FACT_ADMISSIONS : "department_id"
    DIM_DEPARTMENT ||--o{ DIM_BED : "department_id"
    DIM_DEPARTMENT ||--o{ FACT_DAILY_BED_OCCUPANCY : "department_id"
    DIM_PATIENT ||--o{ FACT_ADMISSIONS : "patient_id"
    DIM_BED ||--o{ FACT_ADMISSIONS : "bed_id"

    DIM_DATE {
        NUMBER date_key PK "YYYYMMDD"
        DATE full_date
        NUMBER year_num
        NUMBER month_num
        VARCHAR2 month_name
        VARCHAR2 year_month "YYYY-MM"
        VARCHAR2 day_name
        NUMBER is_weekend
    }

    DIM_DEPARTMENT {
        VARCHAR2 department_id PK
        VARCHAR2 department_name
        NUMBER licensed_beds
        VARCHAR2 wing_location
        NUMBER target_occupancy_pct
    }

    DIM_BED {
        VARCHAR2 bed_id PK
        VARCHAR2 department_id FK
        VARCHAR2 bed_type "ICU, HDU, General, Short-Stay, Overflow"
        VARCHAR2 room_number
        NUMBER is_overflow_bed
    }

    DIM_PATIENT {
        VARCHAR2 patient_id PK
        NUMBER age
        VARCHAR2 age_group
        VARCHAR2 gender
        VARCHAR2 insurance_type
    }

    FACT_ADMISSIONS {
        VARCHAR2 admission_id PK
        VARCHAR2 patient_id FK
        VARCHAR2 department_id FK
        VARCHAR2 bed_id FK
        NUMBER admission_date_key FK
        NUMBER discharge_date_key FK
        TIMESTAMP admission_dt
        TIMESTAMP discharge_dt
        VARCHAR2 admission_type "Emergency, Elective, Transfer"
        VARCHAR2 primary_diagnosis
        VARCHAR2 stay_status "Discharged, Active / Open"
        NUMBER los_calendar_days
        NUMBER los_hours
        NUMBER effective_bed_days
        NUMBER same_day_discharge_flag
        NUMBER missing_discharge_flag
        NUMBER patient_overlap_flag
        NUMBER bed_reassigned_flag
    }

    FACT_DAILY_BED_OCCUPANCY {
        NUMBER date_key FK
        VARCHAR2 department_id FK
        DATE stay_date
        NUMBER occupied_beds
        NUMBER licensed_beds
        NUMBER occupancy_pct
        NUMBER new_admissions
        NUMBER discharges_count
        NUMBER same_day_discharges
        NUMBER is_peak_load_day ">= 85% occupancy"
    }
```

## Why Two Fact Tables (`FACT_ADMISSIONS` + `FACT_DAILY_BED_OCCUPANCY`)?
1. **`FACT_ADMISSIONS`** (Admission grain): Answers patient-level questions — *Total Admissions, ALOS, Same-Day Discharge Rate, Diagnosis mix, Patient & Bed overlap audit, and 20-patient LOS verification*.
2. **`FACT_DAILY_BED_OCCUPANCY`** (Department × Day grain): Expands each stay across every calendar day `[admission_date, census_end_date - 1]`. This guarantees that slicing by **Month** or **Department** in SQL or Power BI accurately attributes bed-days to the exact calendar month in which the bed was occupied (even when a stay spans across month-end, e.g., Jan 29 to Feb 03!).
