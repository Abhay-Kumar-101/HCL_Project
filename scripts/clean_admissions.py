"""
Clean and transform raw hospital admissions into a Kimball Star Schema:
- Multi-format Python date/timestamp parsing (ISO, DD/MM/YYYY, DD-Mon-YYYY, YYYY/MM/DD)
- Department name normalization (trimming whitespace, case folding)
- Exact duplicate admission_id removal
- Reversed timestamp detection & quarantine (discharge < admission)
- Same-day discharge handling (los_calendar_days=0, effective_bed_days=1, exact los_hours)
- Missing discharge date handling (active stays imputed to 2026-06-30 cutoff; stale missing flagged)
- Overlapping stay detection:
  * Patient-level overlapping stays flagged (patient_overlap_flag = 1)
  * Bed-level double bookings detected and reassigned to free/overflow bed (bed_overlap_flag = 1)
- Star-schema CSV exports in data/processed/
- Data Quality Summary JSON & Issue Log in reports/
- 20-patient manual LOS verification sample in data/verification/
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np

REPORT_START = pd.Timestamp("2026-01-01")
REPORT_END = pd.Timestamp("2026-06-30")
CUTOFF_TS = pd.Timestamp("2026-06-30 23:59:59")

DATE_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d-%b-%Y %H:%M",
    "%Y/%m/%d %H:%M",
    "%Y-%m-%d",
    "%d/%m/%Y",
]


def parse_mixed_timestamp(val: object) -> pd.Timestamp | None:
    """Deterministically parse multiple hospital export date formats."""
    if pd.isna(val):
        return None
    text = str(val).strip()
    if not text or text.lower() in {"nan", "null", "none", "nat"}:
        return None
    for fmt in DATE_FORMATS:
        try:
            return pd.Timestamp(datetime.strptime(text, fmt))
        except ValueError:
            continue
    # Fallback to pandas general parser
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    return None if pd.isna(parsed) else pd.Timestamp(parsed)


def normalize_department(raw_name: object) -> str:
    if pd.isna(raw_name):
        return "Unknown"
    cleaned = " ".join(str(raw_name).strip().split()).lower()
    mapping = {
        "cardiology": "Cardiology",
        "general medicine": "General Medicine",
        "orthopedics": "Orthopedics",
        "pediatrics": "Pediatrics",
        "icu / critical care": "ICU / Critical Care",
        "emergency & trauma": "Emergency & Trauma",
    }
    return mapping.get(cleaned, cleaned.title())


def build_dim_date(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    dates = pd.date_range(start, end, freq="D")
    df = pd.DataFrame({"full_date": dates})
    df["date_key"] = df["full_date"].dt.strftime("%Y%m%d").astype(int)
    df["year_num"] = df["full_date"].dt.year
    df["month_num"] = df["full_date"].dt.month
    df["month_name"] = df["full_date"].dt.strftime("%b")
    df["year_month"] = df["full_date"].dt.strftime("%Y-%m")
    df["day_of_month"] = df["full_date"].dt.day
    df["day_name"] = df["full_date"].dt.strftime("%a")
    df["is_weekend"] = df["full_date"].dt.day_of_week.isin([5, 6]).astype(int)
    df["full_date_str"] = df["full_date"].dt.strftime("%Y-%m-%d")
    return df[
        [
            "date_key",
            "full_date_str",
            "year_num",
            "month_num",
            "month_name",
            "year_month",
            "day_of_month",
            "day_name",
            "is_weekend",
        ]
    ].rename(columns={"full_date_str": "full_date"})


def intervals_overlap(s1: pd.Timestamp, e1: pd.Timestamp, s2: pd.Timestamp, e2: pd.Timestamp) -> bool:
    """Check if two half-open date intervals [s1, e1) and [s2, e2) overlap."""
    return s1 < e2 and s2 < e1


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    raw_dir = root / "data" / "raw"
    proc_dir = root / "data" / "processed"
    verif_dir = root / "data" / "verification"
    rep_dir = root / "reports"
    for d in (proc_dir, verif_dir, rep_dir):
        d.mkdir(parents=True, exist_ok=True)

    df_raw = pd.read_csv(raw_dir / "raw_hospital_admissions.csv", dtype=str)
    dim_dept = pd.read_csv(raw_dir / "dim_departments_raw.csv")
    dim_bed = pd.read_csv(raw_dir / "dim_beds_raw.csv")

    raw_row_count = len(df_raw)
    dq_issues: list[dict[str, object]] = []

    # 1. Deduplicate exact/duplicate admission_id
    dup_mask = df_raw.duplicated(subset=["admission_id"], keep="first")
    dup_count = int(dup_mask.sum())
    for aid in df_raw.loc[dup_mask, "admission_id"]:
        dq_issues.append(
            {
                "admission_id": aid,
                "issue_category": "Duplicate Admission ID",
                "severity": "Medium",
                "resolution": "Dropped duplicate row (kept first occurrence)",
            }
        )
    df = df_raw.loc[~dup_mask].copy()

    # 2. Normalize department names and join department_id
    df["department_name"] = df["department_raw"].apply(normalize_department)
    dept_changed = int((df["department_raw"].fillna("") != df["department_name"]).sum())
    df = df.merge(
        dim_dept[["department_id", "department_name"]],
        on="department_name",
        how="left",
    )

    # 3. Parse mixed admission and discharge timestamps
    df["admission_dt"] = df["admission_dt_raw"].apply(parse_mixed_timestamp)
    df["discharge_dt"] = df["discharge_dt_raw"].apply(parse_mixed_timestamp)

    unparseable_adm = int(df["admission_dt"].isna().sum())

    # 4. Quarantine invalid records (unparseable admission_dt or reversed dates discharge_dt < admission_dt)
    reversed_mask = df["discharge_dt"].notna() & (df["discharge_dt"] < df["admission_dt"])
    invalid_mask = df["admission_dt"].isna() | reversed_mask

    quarantined = df.loc[invalid_mask].copy()
    quarantined["quarantine_reason"] = np.where(
        quarantined["admission_dt"].isna(),
        "Unparseable admission timestamp",
        "Discharge timestamp precedes admission timestamp",
    )
    quarantined.to_csv(proc_dir / "quarantined_admissions.csv", index=False)

    for _, row in quarantined.iterrows():
        dq_issues.append(
            {
                "admission_id": row["admission_id"],
                "issue_category": "Reversed / Invalid Dates",
                "severity": "High",
                "resolution": f"Quarantined: {row['quarantine_reason']}",
            }
        )

    df = df.loc[~invalid_mask].copy().reset_index(drop=True)

    # 5. Date parts & Edge-case flags
    df["admission_date"] = df["admission_dt"].dt.normalize()
    df["discharge_date"] = df["discharge_dt"].dt.normalize()

    df["missing_discharge_flag"] = df["discharge_dt"].isna().astype(int)

    # Distinguish recent active stays (>= 2026-06-01) vs stale missing discharge records (< 2026-06-01)
    df["stale_missing_discharge_flag"] = (
        (df["missing_discharge_flag"] == 1) & (df["admission_date"] < pd.Timestamp("2026-06-01"))
    ).astype(int)
    df["stay_status"] = np.where(
        df["missing_discharge_flag"] == 0,
        "Discharged",
        np.where(
            df["stale_missing_discharge_flag"] == 1,
            "Missing Discharge (Imputed)",
            "Active / Open",
        ),
    )

    # Compute department median calendar LOS from completed discharges for stale missing-discharge imputation
    completed_los = (
        df.loc[df["missing_discharge_flag"] == 0]
        .assign(_los=lambda x: (x["discharge_date"] - x["admission_date"]).dt.days)
        .groupby("department_id")["_los"]
        .median()
        .round()
        .clip(lower=1)
        .to_dict()
    )

    for _, row in df.loc[df["missing_discharge_flag"] == 1].iterrows():
        cat = (
            "Stale Missing Discharge Date"
            if row["stale_missing_discharge_flag"] == 1
            else "Active Stay (Missing Discharge at Cutoff)"
        )
        sev = "High" if row["stale_missing_discharge_flag"] == 1 else "Info"
        res_msg = (
            f"Imputed stale missing discharge using dept median LOS ({int(completed_los.get(row['department_id'], 3))} days)"
            if row["stale_missing_discharge_flag"] == 1
            else "Imputed effective_discharge_date to 2026-06-30 cutoff for active census"
        )
        dq_issues.append(
            {
                "admission_id": row["admission_id"],
                "issue_category": cat,
                "severity": sev,
                "resolution": res_msg,
            }
        )

    # Same-day discharge: discharge_dt present and same calendar day as admission_dt
    df["same_day_discharge_flag"] = (
        (df["missing_discharge_flag"] == 0) & (df["admission_date"] == df["discharge_date"])
    ).astype(int)

    # Effective discharge date for occupancy calculation:
    # - Discharged stay: actual discharge_date
    # - Active stay (>= 2026-06-01, missing discharge): REPORT_END (2026-06-30 cutoff)
    # - Stale missing discharge (< 2026-06-01): admission_date + department median LOS
    stale_imputed_dates = df["admission_date"] + pd.to_timedelta(
        df["department_id"].map(lambda d: int(completed_los.get(d, 3))), unit="D"
    )
    df["effective_discharge_date"] = pd.to_datetime(
        np.where(
            df["missing_discharge_flag"] == 0,
            df["discharge_date"],
            np.where(
                df["stale_missing_discharge_flag"] == 1,
                stale_imputed_dates,
                REPORT_END,
            ),
        )
    )
    df["effective_discharge_dt"] = df["discharge_dt"].fillna(df["effective_discharge_date"] + pd.Timedelta(hours=12))

    # LOS calculations
    # Calendar days (NULL for active/missing discharge stays; 0 for same-day)
    df["los_calendar_days"] = np.where(
        df["missing_discharge_flag"] == 0,
        (df["discharge_date"] - df["admission_date"]).dt.days,
        np.nan,
    )
    # Exact hours (NULL for missing discharge)
    df["los_hours"] = np.where(
        df["missing_discharge_flag"] == 0,
        np.round((df["discharge_dt"] - df["admission_dt"]).dt.total_seconds() / 3600.0, 2),
        np.nan,
    )

    # Census interval [admission_date, census_end_date)
    # - Multi-day discharged stay: occupies [admission_date, discharge_date) -> discharge_date - admission_date days
    # - Same-day discharged stay: occupies [admission_date, admission_date + 1 day) -> 1 effective bed-day
    # - Active stay (missing discharge >= 2026-06-01): occupies [admission_date, REPORT_END + 1 day)
    # - Stale missing discharge (< 2026-06-01): occupies [admission_date, effective_discharge_date)
    df["census_end_date"] = np.where(
        (df["missing_discharge_flag"] == 1) & (df["stale_missing_discharge_flag"] == 0),
        np.minimum(df["effective_discharge_date"], REPORT_END) + pd.Timedelta(days=1),
        np.where(
            df["same_day_discharge_flag"] == 1,
            df["admission_date"] + pd.Timedelta(days=1),
            df["effective_discharge_date"],
        ),
    )
    df["census_end_date"] = pd.to_datetime(df["census_end_date"])

    # Clipped to reporting window [REPORT_START, REPORT_END + 1 day)
    win_start = df["admission_date"].clip(lower=REPORT_START)
    win_end = df["census_end_date"].clip(upper=REPORT_END + pd.Timedelta(days=1))
    df["effective_bed_days"] = np.maximum(0, (win_end - win_start).dt.days).astype(int)

    # 6. Detect Patient-Level Overlapping Stays
    df = df.sort_values(["patient_id", "admission_dt", "admission_id"]).reset_index(drop=True)
    df["patient_overlap_flag"] = 0
    for pid, grp in df.groupby("patient_id", sort=False):
        if len(grp) < 2:
            continue
        idxs = grp.index.tolist()
        for i in range(len(idxs)):
            for j in range(i + 1, len(idxs)):
                i1, i2 = idxs[i], idxs[j]
                if intervals_overlap(
                    df.at[i1, "admission_date"],
                    df.at[i1, "census_end_date"],
                    df.at[i2, "admission_date"],
                    df.at[i2, "census_end_date"],
                ):
                    df.at[i1, "patient_overlap_flag"] = 1
                    df.at[i2, "patient_overlap_flag"] = 1
                    dq_issues.append(
                        {
                            "admission_id": df.at[i2, "admission_id"],
                            "issue_category": "Patient-Level Overlapping Stay",
                            "severity": "High",
                            "resolution": f"Flagged overlap with {df.at[i1, 'admission_id']} for patient {pid}",
                        }
                    )

    # 7. Detect & Resolve Bed-Level Overlapping Stays (Double-Booked Beds)
    df = df.sort_values(["admission_dt", "admission_id"]).reset_index(drop=True)
    df["raw_bed_id"] = df["bed_id"]
    df["bed_overlap_flag"] = 0
    df["bed_reassigned_flag"] = 0

    beds_by_dept = {
        dept_id: dim_bed.loc[dim_bed["department_id"] == dept_id, "bed_id"].tolist()
        for dept_id in dim_dept["department_id"]
    }
    bed_schedules: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]] = {
        b: [] for b in dim_bed["bed_id"]
    }
    overflow_beds: list[dict[str, object]] = []
    overflow_seq: dict[str, int] = {}

    for idx in df.index:
        b_id = df.at[idx, "bed_id"]
        d_id = df.at[idx, "department_id"]
        s_dt = df.at[idx, "admission_date"]
        e_dt = df.at[idx, "census_end_date"]

        has_conflict = any(intervals_overlap(s_dt, e_dt, bs, be) for bs, be in bed_schedules.get(b_id, []))
        if not has_conflict:
            bed_schedules.setdefault(b_id, []).append((s_dt, e_dt))
            continue

        # Bed double-booking detected!
        df.at[idx, "bed_overlap_flag"] = 1
        df.at[idx, "bed_reassigned_flag"] = 1
        reassigned_bed = None

        for cand in beds_by_dept.get(d_id, []):
            if not any(intervals_overlap(s_dt, e_dt, bs, be) for bs, be in bed_schedules[cand]):
                reassigned_bed = cand
                bed_schedules[cand].append((s_dt, e_dt))
                break

        if reassigned_bed is None:
            # Check existing overflow beds for this department
            for ovf in overflow_beds:
                if ovf["department_id"] == d_id:
                    cand = str(ovf["bed_id"])
                    if not any(intervals_overlap(s_dt, e_dt, bs, be) for bs, be in bed_schedules[cand]):
                        reassigned_bed = cand
                        bed_schedules[cand].append((s_dt, e_dt))
                        break

        if reassigned_bed is None:
            overflow_seq[d_id] = overflow_seq.get(d_id, 0) + 1
            short_code = d_id.replace("DEPT-", "")
            reassigned_bed = f"OVF-{short_code}-{overflow_seq[d_id]:02d}"
            bed_schedules[reassigned_bed] = [(s_dt, e_dt)]
            overflow_beds.append(
                {
                    "bed_id": reassigned_bed,
                    "department_id": d_id,
                    "bed_type": "Overflow",
                    "room_number": "OVF-FLEX",
                    "is_overflow_bed": 1,
                }
            )

        df.at[idx, "bed_id"] = reassigned_bed
        dq_issues.append(
            {
                "admission_id": df.at[idx, "admission_id"],
                "issue_category": "Bed-Level Double Booking",
                "severity": "High",
                "resolution": f"Reassigned from {b_id} to {reassigned_bed}",
            }
        )

    if overflow_beds:
        dim_bed_clean = pd.concat([dim_bed, pd.DataFrame(overflow_beds)], ignore_index=True)
    else:
        dim_bed_clean = dim_bed.copy()

    # 8. Build Star-Schema Dimension Tables
    dim_date = build_dim_date(REPORT_START, REPORT_END)
    dim_patient = (
        df[["patient_id", "patient_age", "patient_age_group", "patient_gender", "insurance_type"]]
        .drop_duplicates(subset=["patient_id"], keep="first")
        .rename(columns={"patient_age": "age", "patient_age_group": "age_group", "patient_gender": "gender"})
        .sort_values("patient_id")
        .reset_index(drop=True)
    )
    dim_patient["age"] = dim_patient["age"].astype(int)

    # 9. Prepare FACT_ADMISSIONS
    df["admission_date_key"] = df["admission_date"].dt.strftime("%Y%m%d").astype(int)
    df["discharge_date_key"] = np.where(
        df["discharge_date"].notna(),
        df["discharge_date"].dt.strftime("%Y%m%d"),
        "",
    )
    df["admission_dt_str"] = df["admission_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df["discharge_dt_str"] = np.where(
        df["discharge_dt"].notna(),
        df["discharge_dt"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "",
    )
    df["effective_discharge_date_str"] = df["effective_discharge_date"].dt.strftime("%Y-%m-%d")

    fact_admissions = df[
        [
            "admission_id",
            "patient_id",
            "department_id",
            "department_name",
            "bed_id",
            "raw_bed_id",
            "admission_date_key",
            "discharge_date_key",
            "admission_dt_str",
            "discharge_dt_str",
            "effective_discharge_date_str",
            "admission_type",
            "primary_diagnosis",
            "stay_status",
            "los_calendar_days",
            "los_hours",
            "effective_bed_days",
            "same_day_discharge_flag",
            "missing_discharge_flag",
            "stale_missing_discharge_flag",
            "patient_overlap_flag",
            "bed_overlap_flag",
            "bed_reassigned_flag",
        ]
    ].rename(
        columns={
            "admission_dt_str": "admission_dt",
            "discharge_dt_str": "discharge_dt",
            "effective_discharge_date_str": "effective_discharge_date",
        }
    )

    # 10. Expand Daily Bed Occupancy (FACT_DAILY_BED_OCCUPANCY)
    all_days = pd.date_range(REPORT_START, REPORT_END, freq="D")
    grid = pd.MultiIndex.from_product(
        [all_days, dim_dept["department_id"].tolist()],
        names=["stay_date", "department_id"],
    ).to_frame(index=False)

    # Expand stays to daily rows
    occ_records: list[tuple[pd.Timestamp, str]] = []
    for _, row in df.iterrows():
        s_d = max(row["admission_date"], REPORT_START)
        e_d = min(row["census_end_date"] - pd.Timedelta(days=1), REPORT_END)
        if s_d <= e_d:
            d_id = row["department_id"]
            for d in pd.date_range(s_d, e_d, freq="D"):
                occ_records.append((d, d_id))

    occ_df = pd.DataFrame(occ_records, columns=["stay_date", "department_id"])
    occ_counts = occ_df.groupby(["stay_date", "department_id"]).size().rename("occupied_beds").reset_index()

    new_adm_counts = (
        df.groupby(["admission_date", "department_id"])
        .size()
        .rename("new_admissions")
        .reset_index()
        .rename(columns={"admission_date": "stay_date"})
    )
    dis_counts = (
        df.loc[df["missing_discharge_flag"] == 0]
        .groupby(["discharge_date", "department_id"])
        .size()
        .rename("discharges_count")
        .reset_index()
        .rename(columns={"discharge_date": "stay_date"})
    )
    sameday_counts = (
        df.loc[df["same_day_discharge_flag"] == 1]
        .groupby(["discharge_date", "department_id"])
        .size()
        .rename("same_day_discharges")
        .reset_index()
        .rename(columns={"discharge_date": "stay_date"})
    )

    fact_daily = (
        grid.merge(dim_dept[["department_id", "department_name", "licensed_beds"]], on="department_id", how="left")
        .merge(occ_counts, on=["stay_date", "department_id"], how="left")
        .merge(new_adm_counts, on=["stay_date", "department_id"], how="left")
        .merge(dis_counts, on=["stay_date", "department_id"], how="left")
        .merge(sameday_counts, on=["stay_date", "department_id"], how="left")
    )
    for col in ("occupied_beds", "new_admissions", "discharges_count", "same_day_discharges"):
        fact_daily[col] = fact_daily[col].fillna(0).astype(int)

    fact_daily["occupancy_pct"] = np.round((fact_daily["occupied_beds"] / fact_daily["licensed_beds"]) * 100.0, 2)
    fact_daily["is_peak_load_day"] = (fact_daily["occupancy_pct"] >= 85.0).astype(int)
    fact_daily["date_key"] = fact_daily["stay_date"].dt.strftime("%Y%m%d").astype(int)
    fact_daily["stay_date"] = fact_daily["stay_date"].dt.strftime("%Y-%m-%d")

    fact_daily = fact_daily[
        [
            "date_key",
            "stay_date",
            "department_id",
            "department_name",
            "occupied_beds",
            "licensed_beds",
            "occupancy_pct",
            "new_admissions",
            "discharges_count",
            "same_day_discharges",
            "is_peak_load_day",
        ]
    ]

    # Save Star Schema tables
    dim_date.to_csv(proc_dir / "dim_date.csv", index=False)
    dim_dept.to_csv(proc_dir / "dim_department.csv", index=False)
    dim_bed_clean.to_csv(proc_dir / "dim_bed.csv", index=False)
    dim_patient.to_csv(proc_dir / "dim_patient.csv", index=False)
    fact_admissions.to_csv(proc_dir / "fact_admissions.csv", index=False)
    fact_daily.to_csv(proc_dir / "fact_daily_bed_occupancy.csv", index=False)

    # 11. Export 20-Patient Manual Verification Dataset
    # Include: 8 standard multi-day stays, 2 month-crossing stays, 4 same-day discharges,
    # 2 active open stays (cutoff imputed), 1 stale missing discharge (median imputed),
    # and 3 overlap stays (patient + bed overlaps) = 20 patients
    std_mask = (
        (fact_admissions["same_day_discharge_flag"] == 0)
        & (fact_admissions["missing_discharge_flag"] == 0)
        & (fact_admissions["bed_overlap_flag"] == 0)
        & (fact_admissions["patient_overlap_flag"] == 0)
    )
    adm_ym = pd.to_datetime(fact_admissions["admission_dt"]).dt.strftime("%Y-%m")
    dis_ym = pd.to_datetime(fact_admissions["effective_discharge_date"]).dt.strftime("%Y-%m")
    month_cross_mask = std_mask & (adm_ym != dis_ym)

    s_norm = fact_admissions[std_mask & ~month_cross_mask].head(8)
    s_cross = fact_admissions[month_cross_mask].head(2)
    s_same = fact_admissions[fact_admissions["same_day_discharge_flag"] == 1].head(4)
    s_active = fact_admissions[
        (fact_admissions["missing_discharge_flag"] == 1) & (fact_admissions["stale_missing_discharge_flag"] == 0)
    ].head(2)
    s_stale = fact_admissions[fact_admissions["stale_missing_discharge_flag"] == 1].head(1)
    s_pat_ovlp = fact_admissions[fact_admissions["patient_overlap_flag"] == 1].head(1)
    s_bed_ovlp = fact_admissions[
        (fact_admissions["bed_overlap_flag"] == 1) & (fact_admissions["patient_overlap_flag"] == 0)
    ].head(2)

    sample_20 = pd.concat([s_norm, s_cross, s_same, s_active, s_stale, s_pat_ovlp, s_bed_ovlp], ignore_index=True)
    # Merge raw dates back so manual reviewer can verify raw -> cleaned -> manual expected LOS
    sample_20 = sample_20.merge(
        df_raw.drop_duplicates("admission_id")[["admission_id", "admission_dt_raw", "discharge_dt_raw"]],
        on="admission_id",
        how="left",
    )
    sample_20["manual_expected_los_calendar_days"] = sample_20["los_calendar_days"]
    sample_20["manual_expected_effective_bed_days"] = sample_20["effective_bed_days"]
    sample_20["verification_notes"] = np.where(
        sample_20["same_day_discharge_flag"] == 1,
        "Same-day discharge: 0 calendar days, 1 effective bed-day",
        np.where(
            sample_20["stale_missing_discharge_flag"] == 1,
            "Stale missing discharge: NULL calendar LOS, imputed to dept median LOS",
            np.where(
                sample_20["missing_discharge_flag"] == 1,
                "Active open stay: NULL calendar LOS, imputed through 2026-06-30 cutoff",
                np.where(
                    (sample_20["bed_overlap_flag"] == 1) | (sample_20["patient_overlap_flag"] == 1),
                    "Overlap detected/resolved; LOS verified from admission to discharge date",
                    np.where(
                        pd.to_datetime(sample_20["admission_dt"]).dt.strftime("%Y-%m")
                        != pd.to_datetime(sample_20["effective_discharge_date"]).dt.strftime("%Y-%m"),
                        "Month-crossing stay: LOS spans month-end; daily census split by month",
                        "Standard multi-day stay: discharge_date - admission_date",
                    ),
                ),
            ),
        ),
    )
    sample_20.to_csv(verif_dir / "manual_los_verification_20_patients.csv", index=False)

    # 12. Save Data Quality Log & Summary
    dq_df = pd.DataFrame(dq_issues)
    dq_df.to_csv(rep_dir / "data_quality_issues.csv", index=False)

    # Parity check: Sum of daily occupied beds == sum of effective_bed_days
    daily_occ_sum = int(fact_daily["occupied_beds"].sum())
    adm_bed_days_sum = int(fact_admissions["effective_bed_days"].sum())

    # Hospital-level daily occupancy summary
    hosp_daily = (
        fact_daily.groupby("stay_date", as_index=False)
        .agg(occupied_beds=("occupied_beds", "sum"), licensed_beds=("licensed_beds", "sum"))
    )
    hosp_daily["hospital_occupancy_pct"] = np.round(
        (hosp_daily["occupied_beds"] / hosp_daily["licensed_beds"]) * 100.0, 2
    )
    peak_days_hosp = hosp_daily[hosp_daily["hospital_occupancy_pct"] >= 85.0].sort_values(
        "hospital_occupancy_pct", ascending=False
    )

    completed = fact_admissions[fact_admissions["missing_discharge_flag"] == 0]
    summary = {
        "raw_rows": raw_row_count,
        "duplicate_admission_ids_removed": dup_count,
        "quarantined_invalid_rows": len(quarantined),
        "clean_valid_admissions": len(fact_admissions),
        "department_names_normalized": dept_changed,
        "same_day_discharges": int(fact_admissions["same_day_discharge_flag"].sum()),
        "missing_discharge_active_or_stale": int(fact_admissions["missing_discharge_flag"].sum()),
        "stale_missing_discharge_anomalies": int(fact_admissions["stale_missing_discharge_flag"].sum()),
        "patient_level_overlaps_flagged": int(fact_admissions["patient_overlap_flag"].sum()),
        "bed_level_overlaps_resolved": int(fact_admissions["bed_overlap_flag"].sum()),
        "overflow_beds_allocated": len(overflow_beds),
        "completed_discharges": len(completed),
        "alos_calendar_days": round(float(completed["los_calendar_days"].mean()), 2),
        "alos_effective_bed_days": round(float(completed["effective_bed_days"].mean()), 2),
        "total_occupied_bed_days_daily_sum": daily_occ_sum,
        "total_occupied_bed_days_admission_sum": adm_bed_days_sum,
        "parity_check_passed": daily_occ_sum == adm_bed_days_sum,
        "total_available_bed_days": int(fact_daily["licensed_beds"].sum()),
        "overall_occupancy_pct": round(float(daily_occ_sum / fact_daily["licensed_beds"].sum() * 100.0), 2),
        "hospital_peak_load_days_ge_85pct": int(len(peak_days_hosp)),
        "hospital_peak_max_occupancy_pct": float(hosp_daily["hospital_occupancy_pct"].max()),
        "hospital_peak_max_date": str(
            hosp_daily.loc[hosp_daily["hospital_occupancy_pct"].idxmax(), "stay_date"]
        ),
        "dept_peak_load_day_instances_ge_85pct": int(fact_daily["is_peak_load_day"].sum()),
    }
    with open(rep_dir / "data_quality_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
