"""
Live Interactive Web Dashboard for Hospital Admissions & Bed Occupancy Analytics.
Mirrors the exact Power BI KPIs, Department & Month slicers, Peak-Load Day alerts,
and Department -> Bed Type -> Patient Admission drill-downs.

Run with:
    python app/dashboard_server.py
Then open http://127.0.0.1:8050
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
VERIF = ROOT / "data" / "verification"
REPORTS = ROOT / "reports"
APP_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = APP_DIR / "templates" / "dashboard.html"

app = FastAPI(title="Hospital Admissions & Bed Occupancy Dashboard", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

# Load Star Schema tables once on startup
DIM_DEPT = pd.read_csv(PROC / "dim_department.csv")
DIM_BED = pd.read_csv(PROC / "dim_bed.csv")
DIM_DATE = pd.read_csv(PROC / "dim_date.csv")
DIM_PATIENT = pd.read_csv(PROC / "dim_patient.csv")
FACT_ADM = pd.read_csv(PROC / "fact_admissions.csv")
FACT_DAILY = pd.read_csv(PROC / "fact_daily_bed_occupancy.csv")
VERIF_20 = pd.read_csv(VERIF / "manual_los_verification_20_patients.csv")
with open(REPORTS / "data_quality_summary.json", encoding="utf-8") as f:
    DQ_SUMMARY = json.load(f)

# Pre-enrich FACT_ADM for fast slicing
FACT_ADM["year_month"] = pd.to_datetime(FACT_ADM["admission_dt"]).dt.strftime("%Y-%m")
FACT_ADM = FACT_ADM.merge(DIM_BED[["bed_id", "bed_type"]], on="bed_id", how="left")
FACT_ADM = FACT_ADM.merge(
    DIM_PATIENT[["patient_id", "age", "age_group", "gender", "insurance_type"]],
    on="patient_id",
    how="left",
)
FACT_DAILY["year_month"] = pd.to_datetime(FACT_DAILY["stay_date"]).dt.strftime("%Y-%m")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


@app.get("/api/dashboard")
def get_dashboard_data(
    department: str = Query("All"),
    month: str = Query("All"),
    admission_type: str = Query("All"),
    bed_type: str = Query("All"),
) -> dict[str, object]:
    adm = FACT_ADM.copy()
    if department != "All":
        adm = adm[adm["department_name"] == department]
    if month != "All":
        adm = adm[adm["year_month"] == month]
    if admission_type != "All":
        adm = adm[adm["admission_type"] == admission_type]
    if bed_type != "All":
        adm = adm[adm["bed_type"] == bed_type]

    daily = FACT_DAILY.copy()
    if department != "All":
        daily = daily[daily["department_name"] == department]
    if month != "All":
        daily = daily[daily["year_month"] == month]

    total_admissions = int(adm["admission_id"].nunique())
    completed = adm[adm["missing_discharge_flag"] == 0]
    completed_discharges = int(len(completed))
    active_open = int((adm["stay_status"] == "Active / Open").sum())
    same_day_count = int(adm["same_day_discharge_flag"].sum())
    same_day_rate = round((same_day_count / completed_discharges * 100.0), 2) if completed_discharges else 0.0

    alos_cal = round(float(completed["los_calendar_days"].mean()), 2) if completed_discharges else 0.0
    alos_eff = round(float(completed["effective_bed_days"].mean()), 2) if completed_discharges else 0.0

    occ_bed_days = int(daily["occupied_beds"].sum())
    avail_bed_days = int(daily["licensed_beds"].sum())
    occupancy_pct = round((occ_bed_days / avail_bed_days * 100.0), 2) if avail_bed_days else 0.0

    if department != "All":
        sel_licensed_beds = int(DIM_DEPT.loc[DIM_DEPT["department_name"] == department, "licensed_beds"].sum())
    else:
        sel_licensed_beds = int(DIM_DEPT["licensed_beds"].sum())
    bed_turnover = round(completed_discharges / sel_licensed_beds, 2) if sel_licensed_beds else 0.0

    daily_ts = (
        daily.groupby(["stay_date", "year_month"], as_index=False)
        .agg(
            occupied_beds=("occupied_beds", "sum"),
            licensed_beds=("licensed_beds", "sum"),
            new_admissions=("new_admissions", "sum"),
            discharges_count=("discharges_count", "sum"),
        )
        .sort_values("stay_date")
    )
    daily_ts["occupancy_pct"] = np.round(
        (daily_ts["occupied_beds"] / daily_ts["licensed_beds"]) * 100.0, 2
    )
    daily_ts["is_peak"] = (daily_ts["occupancy_pct"] >= 85.0).astype(int)
    daily_ts["is_critical"] = (daily_ts["occupancy_pct"] >= 90.0).astype(int)

    peak_days_count = int(daily_ts["is_peak"].sum())
    critical_days_count = int(daily_ts["is_critical"].sum())
    max_occ = float(daily_ts["occupancy_pct"].max()) if len(daily_ts) else 0.0
    max_occ_date = (
        str(daily_ts.loc[daily_ts["occupancy_pct"].idxmax(), "stay_date"]) if len(daily_ts) else "-"
    )

    daily_m = FACT_DAILY if month == "All" else FACT_DAILY[FACT_DAILY["year_month"] == month]
    adm_m = FACT_ADM if month == "All" else FACT_ADM[FACT_ADM["year_month"] == month]
    if admission_type != "All":
        adm_m = adm_m[adm_m["admission_type"] == admission_type]

    dept_occ = (
        daily_m.groupby("department_name", as_index=False)
        .agg(
            occupied_bed_days=("occupied_beds", "sum"),
            available_bed_days=("licensed_beds", "sum"),
            peak_load_days=("is_peak_load_day", "sum"),
        )
    )
    dept_occ["occupancy_pct"] = np.round(
        (dept_occ["occupied_bed_days"] / dept_occ["available_bed_days"]) * 100.0, 2
    )
    dept_los = (
        adm_m[adm_m["missing_discharge_flag"] == 0]
        .groupby("department_name", as_index=False)
        .agg(
            admissions=("admission_id", "count"),
            alos_calendar_days=("los_calendar_days", "mean"),
            alos_effective_bed_days=("effective_bed_days", "mean"),
        )
    )
    dept_comp = dept_occ.merge(dept_los, on="department_name", how="left").fillna(0)
    dept_comp["alos_calendar_days"] = dept_comp["alos_calendar_days"].round(2)
    dept_comp["alos_effective_bed_days"] = dept_comp["alos_effective_bed_days"].round(2)
    dept_comp = dept_comp.sort_values("occupancy_pct", ascending=False)

    daily_d = FACT_DAILY if department == "All" else FACT_DAILY[FACT_DAILY["department_name"] == department]
    adm_d = FACT_ADM if department == "All" else FACT_ADM[FACT_ADM["department_name"] == department]
    if admission_type != "All":
        adm_d = adm_d[adm_d["admission_type"] == admission_type]

    monthly_occ = (
        daily_d.groupby("year_month", as_index=False)
        .agg(occupied_bed_days=("occupied_beds", "sum"), available_bed_days=("licensed_beds", "sum"))
    )
    monthly_occ["occupancy_pct"] = np.round(
        (monthly_occ["occupied_bed_days"] / monthly_occ["available_bed_days"]) * 100.0, 2
    )
    monthly_adm = (
        adm_d.groupby("year_month", as_index=False)
        .agg(
            admissions=("admission_id", "count"),
            same_day=("same_day_discharge_flag", "sum"),
            alos=("los_calendar_days", "mean"),
        )
    )
    monthly_trend = monthly_occ.merge(monthly_adm, on="year_month", how="left").sort_values("year_month")
    monthly_trend["alos"] = monthly_trend["alos"].round(2)

    bed_breakdown = (
        adm.groupby("bed_type", as_index=False)
        .agg(
            admissions=("admission_id", "count"),
            completed=("missing_discharge_flag", lambda s: int((s == 0).sum())),
            eff_bed_days=("effective_bed_days", "sum"),
            alos_calendar=("los_calendar_days", "mean"),
            same_day=("same_day_discharge_flag", "sum"),
        )
        .sort_values("admissions", ascending=False)
    )
    bed_breakdown["alos_calendar"] = bed_breakdown["alos_calendar"].fillna(0).round(2)

    top_peaks = (
        daily_ts[daily_ts["occupancy_pct"] >= 85.0]
        .sort_values(["occupancy_pct", "stay_date"], ascending=[False, True])
        .head(20)
    )

    detail_cols = [
        "admission_id",
        "patient_id",
        "department_name",
        "bed_id",
        "bed_type",
        "admission_type",
        "primary_diagnosis",
        "admission_dt",
        "discharge_dt",
        "stay_status",
        "los_calendar_days",
        "los_hours",
        "effective_bed_days",
        "same_day_discharge_flag",
        "missing_discharge_flag",
        "patient_overlap_flag",
        "bed_reassigned_flag",
    ]
    patient_rows = adm.sort_values("admission_dt", ascending=False).head(80)[detail_cols].fillna("")

    return {
        "filters": {
            "departments": sorted(DIM_DEPT["department_name"].tolist()),
            "months": sorted(DIM_DATE["year_month"].unique().tolist()),
            "admission_types": sorted(FACT_ADM["admission_type"].unique().tolist()),
            "bed_types": sorted(adm["bed_type"].dropna().unique().tolist()),
        },
        "kpis": {
            "total_admissions": total_admissions,
            "completed_discharges": completed_discharges,
            "active_open_stays": active_open,
            "same_day_discharges": same_day_count,
            "same_day_rate_pct": same_day_rate,
            "alos_calendar_days": alos_cal,
            "alos_effective_bed_days": alos_eff,
            "occupied_bed_days": occ_bed_days,
            "available_bed_days": avail_bed_days,
            "occupancy_pct": occupancy_pct,
            "licensed_beds": sel_licensed_beds,
            "bed_turnover_rate": bed_turnover,
            "peak_load_days": peak_days_count,
            "critical_load_days": critical_days_count,
            "max_occupancy_pct": max_occ,
            "max_occupancy_date": max_occ_date,
        },
        "daily_series": daily_ts.to_dict(orient="records"),
        "department_comparison": dept_comp.to_dict(orient="records"),
        "monthly_trend": monthly_trend.to_dict(orient="records"),
        "bed_type_drilldown": bed_breakdown.to_dict(orient="records"),
        "peak_load_table": top_peaks.to_dict(orient="records"),
        "patient_detail": patient_rows.to_dict(orient="records"),
        "dq_summary": DQ_SUMMARY,
        "verif_20": VERIF_20[
            [
                "admission_id",
                "patient_id",
                "department_name",
                "admission_dt_raw",
                "discharge_dt_raw",
                "stay_status",
                "los_calendar_days",
                "effective_bed_days",
                "los_hours",
                "verification_notes",
            ]
        ]
        .fillna("")
        .to_dict(orient="records"),
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8050, log_level="info")
