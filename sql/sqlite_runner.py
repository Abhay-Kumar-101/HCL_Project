"""
Runnable SQLite Parity Runner for the Hospital Admissions & Bed Occupancy Star Schema.
Loads the processed star-schema CSVs into data/processed/hospital_analytics.db,
creates analytical SQL views mirroring the Oracle SQL scripts, executes KPI &
peak-load queries, and verifies 100% numeric parity with Python ETL outputs.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import pandas as pd


SQLITE_VIEWS_DDL = """
DROP VIEW IF EXISTS VW_PEAK_LOAD_DAYS;
DROP VIEW IF EXISTS VW_DEPARTMENT_MONTHLY_KPIS;
DROP VIEW IF EXISTS VW_DAILY_BED_CENSUS;
DROP VIEW IF EXISTS VW_ADMISSION_LOS_CLEAN;

CREATE VIEW VW_ADMISSION_LOS_CLEAN AS
SELECT
    a.admission_id,
    a.patient_id,
    d.department_id,
    d.department_name,
    a.bed_id,
    a.raw_bed_id,
    DATE(a.admission_dt) AS admission_date,
    DATE(a.discharge_dt) AS discharge_date,
    a.effective_discharge_date,
    a.stay_status,
    a.admission_type,
    a.primary_diagnosis,
    CASE
        WHEN a.discharge_dt IS NULL OR a.discharge_dt = '' THEN NULL
        ELSE CAST(JULIANDAY(DATE(a.discharge_dt)) - JULIANDAY(DATE(a.admission_dt)) AS INTEGER)
    END AS sql_los_calendar_days,
    CASE
        WHEN a.missing_discharge_flag = 1 AND a.stale_missing_discharge_flag = 0
            THEN CAST(JULIANDAY(MIN(a.effective_discharge_date, '2026-06-30')) - JULIANDAY(MAX(DATE(a.admission_dt), '2026-01-01')) AS INTEGER) + 1
        WHEN DATE(a.discharge_dt) = DATE(a.admission_dt)
            THEN 1
        ELSE CAST(JULIANDAY(MIN(a.effective_discharge_date, '2026-07-01')) - JULIANDAY(MAX(DATE(a.admission_dt), '2026-01-01')) AS INTEGER)
    END AS sql_effective_bed_days,
    a.los_hours,
    a.same_day_discharge_flag,
    a.missing_discharge_flag,
    a.stale_missing_discharge_flag,
    a.patient_overlap_flag,
    a.bed_overlap_flag,
    a.bed_reassigned_flag
FROM fact_admissions a
JOIN dim_department d ON a.department_id = d.department_id;

CREATE VIEW VW_DAILY_BED_CENSUS AS
WITH stay_intervals AS (
    SELECT
        a.admission_id,
        a.department_id,
        DATE(a.admission_dt) AS stay_start,
        CASE
            WHEN a.missing_discharge_flag = 1 AND a.stale_missing_discharge_flag = 0
                THEN DATE(MIN(a.effective_discharge_date, '2026-06-30'), '+1 day')
            WHEN a.same_day_discharge_flag = 1
                THEN DATE(a.admission_dt, '+1 day')
            ELSE DATE(a.effective_discharge_date)
        END AS census_end_excl
    FROM fact_admissions a
)
SELECT
    dt.date_key,
    dt.full_date AS stay_date,
    dt.year_month,
    dept.department_id,
    dept.department_name,
    COUNT(si.admission_id) AS occupied_beds,
    dept.licensed_beds,
    ROUND(CAST(COUNT(si.admission_id) AS REAL) / dept.licensed_beds * 100.0, 2) AS occupancy_pct,
    CASE WHEN (CAST(COUNT(si.admission_id) AS REAL) / dept.licensed_beds * 100.0) >= 85.0 THEN 1 ELSE 0 END AS is_peak_load_day
FROM dim_date dt
CROSS JOIN dim_department dept
LEFT JOIN stay_intervals si
    ON si.department_id = dept.department_id
   AND dt.full_date >= si.stay_start
   AND dt.full_date <  si.census_end_excl
GROUP BY
    dt.date_key, dt.full_date, dt.year_month,
    dept.department_id, dept.department_name, dept.licensed_beds;

CREATE VIEW VW_DEPARTMENT_MONTHLY_KPIS AS
WITH monthly_occ AS (
    SELECT
        year_month,
        department_id,
        department_name,
        SUM(occupied_beds) AS occupied_bed_days,
        SUM(licensed_beds) AS available_bed_days,
        ROUND(CAST(SUM(occupied_beds) AS REAL) / NULLIF(SUM(licensed_beds), 0) * 100.0, 2) AS occupancy_pct,
        SUM(is_peak_load_day) AS peak_load_days_ge_85,
        MAX(occupancy_pct) AS max_daily_occupancy_pct
    FROM VW_DAILY_BED_CENSUS
    GROUP BY year_month, department_id, department_name
),
monthly_adm AS (
    SELECT
        STRFTIME('%Y-%m', admission_dt) AS year_month,
        department_id,
        COUNT(admission_id) AS total_admissions,
        SUM(CASE WHEN missing_discharge_flag = 0 THEN 1 ELSE 0 END) AS completed_discharges,
        SUM(same_day_discharge_flag) AS same_day_discharges,
        ROUND(AVG(CASE WHEN missing_discharge_flag = 0 THEN los_calendar_days END), 2) AS alos_calendar_days,
        ROUND(AVG(CASE WHEN missing_discharge_flag = 0 THEN effective_bed_days END), 2) AS alos_effective_bed_days
    FROM fact_admissions
    GROUP BY STRFTIME('%Y-%m', admission_dt), department_id
)
SELECT
    o.year_month,
    o.department_id,
    o.department_name,
    COALESCE(m.total_admissions, 0) AS total_admissions,
    COALESCE(m.completed_discharges, 0) AS completed_discharges,
    COALESCE(m.same_day_discharges, 0) AS same_day_discharges,
    m.alos_calendar_days,
    m.alos_effective_bed_days,
    o.occupied_bed_days,
    o.available_bed_days,
    o.occupancy_pct,
    o.peak_load_days_ge_85,
    o.max_daily_occupancy_pct
FROM monthly_occ o
LEFT JOIN monthly_adm m
    ON o.year_month = m.year_month
   AND o.department_id = m.department_id;

CREATE VIEW VW_PEAK_LOAD_DAYS AS
SELECT
    stay_date,
    year_month,
    SUM(occupied_beds) AS total_occupied_beds,
    SUM(licensed_beds) AS total_licensed_beds,
    ROUND(CAST(SUM(occupied_beds) AS REAL) / SUM(licensed_beds) * 100.0, 2) AS hospital_occupancy_pct,
    CASE
        WHEN (CAST(SUM(occupied_beds) AS REAL) / SUM(licensed_beds) * 100.0) >= 90.0 THEN 'Critical (>=90%)'
        WHEN (CAST(SUM(occupied_beds) AS REAL) / SUM(licensed_beds) * 100.0) >= 85.0 THEN 'High Stress (85-89.9%)'
        ELSE 'Normal (<85%)'
    END AS capacity_band
FROM VW_DAILY_BED_CENSUS
GROUP BY stay_date, year_month;
"""


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    proc_dir = root / "data" / "processed"
    rep_dir = root / "reports"
    db_path = proc_dir / "hospital_analytics.db"

    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        tables = [
            "dim_date",
            "dim_department",
            "dim_bed",
            "dim_patient",
            "fact_admissions",
            "fact_daily_bed_occupancy",
        ]
        for t in tables:
            df = pd.read_csv(proc_dir / f"{t}.csv")
            df.to_sql(t, conn, if_exists="replace", index=False)

        conn.executescript(SQLITE_VIEWS_DDL)

        # Verify SQL-derived census matches Python fact_daily_bed_occupancy
        sql_exec_summary = pd.read_sql_query(
            """
            SELECT
                COUNT(DISTINCT admission_id) AS total_admissions,
                SUM(CASE WHEN missing_discharge_flag = 0 THEN 1 ELSE 0 END) AS completed_discharges,
                SUM(same_day_discharge_flag) AS same_day_discharges,
                ROUND(AVG(CASE WHEN missing_discharge_flag = 0 THEN sql_los_calendar_days END), 2) AS sql_alos_calendar_days,
                ROUND(AVG(CASE WHEN missing_discharge_flag = 0 THEN sql_effective_bed_days END), 2) AS sql_alos_effective_bed_days,
                (SELECT SUM(occupied_beds) FROM VW_DAILY_BED_CENSUS) AS sql_occupied_bed_days,
                (SELECT SUM(licensed_beds) FROM VW_DAILY_BED_CENSUS) AS sql_available_bed_days,
                ROUND(
                    CAST((SELECT SUM(occupied_beds) FROM VW_DAILY_BED_CENSUS) AS REAL) /
                    (SELECT SUM(licensed_beds) FROM VW_DAILY_BED_CENSUS) * 100.0, 2
                ) AS sql_overall_occupancy_pct
            FROM VW_ADMISSION_LOS_CLEAN
            """,
            conn,
        )

        sql_dept_kpis = pd.read_sql_query(
            """
            SELECT
                d.department_name,
                d.licensed_beds,
                COUNT(a.admission_id) AS total_admissions,
                ROUND(AVG(CASE WHEN a.missing_discharge_flag = 0 THEN a.sql_los_calendar_days END), 2) AS alos_calendar_days,
                ROUND(AVG(CASE WHEN a.missing_discharge_flag = 0 THEN a.sql_effective_bed_days END), 2) AS alos_effective_bed_days,
                ROUND(CAST(SUM(CASE WHEN a.missing_discharge_flag = 0 THEN 1 ELSE 0 END) AS REAL) / d.licensed_beds, 2) AS bed_turnover_rate,
                o.occupied_bed_days,
                o.available_bed_days,
                o.occupancy_pct,
                o.peak_load_days_ge_85
            FROM dim_department d
            JOIN VW_ADMISSION_LOS_CLEAN a ON d.department_id = a.department_id
            JOIN (
                SELECT
                    department_id,
                    SUM(occupied_beds) AS occupied_bed_days,
                    SUM(licensed_beds) AS available_bed_days,
                    ROUND(CAST(SUM(occupied_beds) AS REAL) / SUM(licensed_beds) * 100.0, 2) AS occupancy_pct,
                    SUM(is_peak_load_day) AS peak_load_days_ge_85
                FROM VW_DAILY_BED_CENSUS
                GROUP BY department_id
            ) o ON d.department_id = o.department_id
            GROUP BY d.department_name, d.licensed_beds, o.occupied_bed_days, o.available_bed_days, o.occupancy_pct, o.peak_load_days_ge_85
            ORDER BY o.occupancy_pct DESC
            """,
            conn,
        )

        sql_top_peaks = pd.read_sql_query(
            """
            SELECT * FROM VW_PEAK_LOAD_DAYS
            WHERE hospital_occupancy_pct >= 85.0
            ORDER BY hospital_occupancy_pct DESC, stay_date
            LIMIT 10
            """,
            conn,
        )

        # Check remaining bed-level overlaps in SQL using window LAG
        remaining_overlaps = pd.read_sql_query(
            """
            WITH ordered AS (
                SELECT
                    admission_id,
                    bed_id,
                    DATE(admission_dt) AS stay_start,
                    LAG(
                        CASE
                            WHEN same_day_discharge_flag = 1 THEN DATE(admission_dt, '+1 day')
                            WHEN missing_discharge_flag = 1 AND stale_missing_discharge_flag = 0 THEN DATE(effective_discharge_date, '+1 day')
                            ELSE DATE(effective_discharge_date)
                        END
                    ) OVER (PARTITION BY bed_id ORDER BY admission_dt, admission_id) AS prev_end_excl
                FROM fact_admissions
            )
            SELECT COUNT(*) AS remaining_bed_overlaps
            FROM ordered
            WHERE prev_end_excl IS NOT NULL AND stay_start < prev_end_excl
            """,
            conn,
        )

        with open(rep_dir / "data_quality_summary.json", encoding="utf-8") as f:
            py_summary = json.load(f)

        row = sql_exec_summary.iloc[0]
        assert int(row["sql_occupied_bed_days"]) == py_summary["total_occupied_bed_days_daily_sum"]
        assert float(row["sql_overall_occupancy_pct"]) == py_summary["overall_occupancy_pct"]
        assert float(row["sql_alos_calendar_days"]) == py_summary["alos_calendar_days"]
        assert float(row["sql_alos_effective_bed_days"]) == py_summary["alos_effective_bed_days"]
        assert int(remaining_overlaps.iloc[0]["remaining_bed_overlaps"]) == 0

        print("=== SQLite SQL Parity Verification PASSED ===")
        print("\n[Executive KPI Summary (SQL Views)]")
        print(sql_exec_summary.to_string(index=False))
        print("\n[Department KPIs (SQL)]")
        print(sql_dept_kpis.to_string(index=False))
        print("\n[Top 10 Hospital Peak-Load Days (>=85%)]")
        print(sql_top_peaks.to_string(index=False))
        print(f"\n[Remaining Bed Overlaps After Cleaning]: {int(remaining_overlaps.iloc[0]['remaining_bed_overlaps'])}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
