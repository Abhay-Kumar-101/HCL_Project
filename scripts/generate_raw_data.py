"""
Generate a realistic, intentionally messy Hospital Admissions & Bed Occupancy raw dataset
for H1 2026 (2026-01-01 to 2026-06-30), including:
- Same-day discharges
- Missing discharge dates (active stays at cutoff + stale missing records)
- Overlapping stays (both bed-level double bookings and patient-level overlaps)
- Mixed date formats (ISO, DD/MM/YYYY, DD-Mon-YYYY)
- Duplicate admission_id rows
- Reversed admission/discharge timestamps
- Inconsistent department name casing/whitespace

Outputs:
- data/raw/raw_hospital_admissions.csv
- data/raw/dim_departments_raw.csv
- data/raw/dim_beds_raw.csv
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
import random
import numpy as np
import pandas as pd

SEED = 42
REPORT_START = datetime(2026, 1, 1)
REPORT_END = datetime(2026, 6, 30)

DEPARTMENTS = [
    {
        "department_id": "DEPT-CARD",
        "department_name": "Cardiology",
        "licensed_beds": 30,
        "wing_location": "East Wing - Floor 3",
        "target_occupancy_pct": 80.0,
        "avg_los": 4.2,
        "same_day_prob": 0.07,
        "bed_prefix": "CARD",
        "diagnoses": [
            "Acute Coronary Syndrome",
            "Atrial Fibrillation",
            "Heart Failure Exacerbation",
            "Hypertensive Crisis",
            "Chest Pain Observation",
        ],
    },
    {
        "department_id": "DEPT-GMED",
        "department_name": "General Medicine",
        "licensed_beds": 45,
        "wing_location": "Central Tower - Floor 2",
        "target_occupancy_pct": 82.0,
        "avg_los": 4.5,
        "same_day_prob": 0.06,
        "bed_prefix": "GMED",
        "diagnoses": [
            "Community-Acquired Pneumonia",
            "Diabetic Ketoacidosis",
            "Sepsis Evaluation",
            "COPD Exacerbation",
            "Acute Gastroenteritis",
        ],
    },
    {
        "department_id": "DEPT-ORTH",
        "department_name": "Orthopedics",
        "licensed_beds": 30,
        "wing_location": "West Wing - Floor 4",
        "target_occupancy_pct": 75.0,
        "avg_los": 3.8,
        "same_day_prob": 0.08,
        "bed_prefix": "ORTH",
        "diagnoses": [
            "Hip Fracture Repair",
            "Total Knee Arthroplasty",
            "Lumbar Spine Fusion",
            "ACL Reconstruction",
            "Compound Radius Fracture",
        ],
    },
    {
        "department_id": "DEPT-PEDI",
        "department_name": "Pediatrics",
        "licensed_beds": 25,
        "wing_location": "South Pavilion - Floor 2",
        "target_occupancy_pct": 72.0,
        "avg_los": 2.9,
        "same_day_prob": 0.12,
        "bed_prefix": "PEDI",
        "diagnoses": [
            "Acute Bronchiolitis",
            "Pediatric Asthma",
            "Febrile Seizure",
            "Viral Dehydration",
            "Appendicitis Post-Op",
        ],
    },
    {
        "department_id": "DEPT-ICU",
        "department_name": "ICU / Critical Care",
        "licensed_beds": 20,
        "wing_location": "Central Tower - Floor 5",
        "target_occupancy_pct": 85.0,
        "avg_los": 5.6,
        "same_day_prob": 0.02,
        "bed_prefix": "ICU",
        "diagnoses": [
            "Septic Shock",
            "Acute Respiratory Failure",
            "Post-Cardiac Arrest Care",
            "Multi-Organ Dysfunction",
            "Severe Trauma Stabilization",
        ],
    },
    {
        "department_id": "DEPT-EMER",
        "department_name": "Emergency & Trauma",
        "licensed_beds": 30,
        "wing_location": "Ground Floor - Acute Bay",
        "target_occupancy_pct": 78.0,
        "avg_los": 1.8,
        "same_day_prob": 0.24,
        "bed_prefix": "EMER",
        "diagnoses": [
            "Acute Trauma Observation",
            "Syncope Workup",
            "Renal Colic",
            "Minor Head Injury",
            "Allergic Anaphylaxis",
        ],
    },
]


def format_messy_date(dt: datetime | None, rng: random.Random) -> str:
    if dt is None:
        return ""
    roll = rng.random()
    if roll < 0.65:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    if roll < 0.82:
        return dt.strftime("%d/%m/%Y %H:%M")
    if roll < 0.93:
        return dt.strftime("%d-%b-%Y %H:%M")
    return dt.strftime("%Y/%m/%d %H:%M")


def messy_dept_name(name: str, rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.80:
        return name
    if roll < 0.87:
        return f" {name.lower()} "
    if roll < 0.94:
        return name.upper()
    return name.replace(" ", "  ")


def build_dimensions(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    dept_rows = []
    bed_rows = []
    for d in DEPARTMENTS:
        dept_rows.append(
            {
                "department_id": d["department_id"],
                "department_name": d["department_name"],
                "licensed_beds": d["licensed_beds"],
                "wing_location": d["wing_location"],
                "target_occupancy_pct": d["target_occupancy_pct"],
            }
        )
        for i in range(1, d["licensed_beds"] + 1):
            if d["department_id"] == "DEPT-ICU":
                btype = "ICU"
            elif d["department_id"] == "DEPT-EMER":
                btype = "Acute Bay" if i <= 10 else "Short-Stay"
            elif d["department_id"] == "DEPT-CARD":
                btype = "CCU / Step-Down" if i <= 10 else "General Ward"
            elif d["department_id"] == "DEPT-GMED":
                btype = "HDU" if i <= 5 else "General Ward"
            elif d["department_id"] == "DEPT-PEDI":
                btype = "PICU" if i <= 5 else "Pediatric Ward"
            else:
                btype = "Surgical Ward"

            bed_rows.append(
                {
                    "bed_id": f"{d['bed_prefix']}-{i:03d}",
                    "department_id": d["department_id"],
                    "bed_type": btype,
                    "room_number": f"R-{(i - 1) // 2 + 101}",
                    "is_overflow_bed": 0,
                }
            )
    dept_df = pd.DataFrame(dept_rows)
    bed_df = pd.DataFrame(bed_rows)
    dept_df.to_csv(out_dir / "dim_departments_raw.csv", index=False)
    bed_df.to_csv(out_dir / "dim_beds_raw.csv", index=False)
    return dept_df, bed_df


def daily_surge_multiplier(day: datetime) -> float:
    """Seasonal & peak-load surge pattern to produce realistic hospital peaks (>=85%-95%)."""
    m = day.month
    d = day.day
    mult = 1.0
    # Winter respiratory surge in mid-Jan and mid-Feb
    if m == 1 and 12 <= d <= 24:
        mult = 1.24
    elif m == 2 and 9 <= d <= 18:
        mult = 1.26
    # March elective surge
    elif m == 3 and 16 <= d <= 22:
        mult = 1.20
    # May trauma / heatwave spike
    elif m == 5 and 18 <= d <= 25:
        mult = 1.25
    # June late-month ICU / Medicine peak
    elif m == 6 and 14 <= d <= 21:
        mult = 1.22
    # Mild weekend dip for elective departments handled at admission type level
    if day.weekday() in (5, 6):
        mult *= 0.93
    return mult


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)
    np_rng = np.random.default_rng(SEED)

    dept_df, bed_df = build_dimensions(raw_dir)
    beds_by_dept = {
        dept_id: bed_df.loc[bed_df["department_id"] == dept_id, "bed_id"].tolist()
        for dept_id in dept_df["department_id"]
    }

    # Pre-create patient pool (~2,400 unique patients so some return legitimately or overlap)
    num_patients = 2400
    patient_pool = []
    age_groups = ["0-17", "18-34", "35-54", "55-74", "75+"]
    genders = ["Female", "Male", "Other"]
    insurances = ["Public / Medicare", "Private PPO", "HMO", "Self-Pay"]
    for p in range(1, num_patients + 1):
        age = int(np_rng.integers(1, 93))
        if age < 18:
            ag = "0-17"
        elif age < 35:
            ag = "18-34"
        elif age < 55:
            ag = "35-54"
        elif age < 75:
            ag = "55-74"
        else:
            ag = "75+"
        patient_pool.append(
            {
                "patient_id": f"PAT-{p:05d}",
                "age": age,
                "age_group": ag,
                "gender": rng.choices(genders, weights=[0.51, 0.48, 0.01])[0],
                "insurance_type": rng.choices(insurances, weights=[0.42, 0.32, 0.18, 0.08])[0],
            }
        )

    # Track bed and patient availability to schedule realistic non-overlapping base stays,
    # then intentionally inject controlled overlaps for data-quality testing.
    bed_free_at: dict[str, datetime] = {b: REPORT_START for b in bed_df["bed_id"]}
    patient_free_at: dict[str, datetime] = {p["patient_id"]: REPORT_START for p in patient_pool}
    admissions = []
    adm_counter = 1

    total_days = (REPORT_END - REPORT_START).days + 1
    for day_offset in range(total_days):
        curr_day = REPORT_START + timedelta(days=day_offset)
        surge = daily_surge_multiplier(curr_day)

        for dept in DEPARTMENTS:
            d_id = dept["department_id"]
            # Target daily new admissions roughly = (beds * target_occ / avg_los) * surge
            lam = (dept["licensed_beds"] * (dept["target_occupancy_pct"] / 100.0) / max(dept["avg_los"], 1.2)) * surge
            n_new = int(np_rng.poisson(lam))

            available_beds = [b for b in beds_by_dept[d_id] if bed_free_at[b] <= curr_day]
            rng.shuffle(available_beds)

            for _ in range(min(n_new, len(available_beds))):
                bed_id = available_beds.pop()
                adm_hour = int(rng.randint(6, 22))
                adm_min = int(rng.choice([0, 10, 15, 20, 30, 40, 45, 50]))
                adm_dt = curr_day + timedelta(hours=adm_hour, minutes=adm_min)

                # Choose an available patient appropriate for Pediatrics vs Adult departments
                pat = None
                for _attempt in range(30):
                    cand = rng.choice(patient_pool)
                    if patient_free_at[cand["patient_id"]] > curr_day:
                        continue
                    if d_id == "DEPT-PEDI" and cand["age"] < 18:
                        pat = cand
                        break
                    if d_id != "DEPT-PEDI" and cand["age"] >= 18:
                        pat = cand
                        break
                if pat is None:
                    continue

                # Same-day discharge or multi-day stay
                is_same_day = rng.random() < dept["same_day_prob"]
                if is_same_day:
                    stay_hours = rng.uniform(3.0, max(3.5, 23.0 - adm_hour))
                    dis_dt = adm_dt + timedelta(hours=stay_hours)
                    # Guarantee exact same calendar day
                    if dis_dt.date() != adm_dt.date():
                        dis_dt = datetime(adm_dt.year, adm_dt.month, adm_dt.day, 23, 30)
                    bed_free_at[bed_id] = curr_day + timedelta(days=1)
                    patient_free_at[pat["patient_id"]] = curr_day + timedelta(days=2)
                else:
                    los_days = max(1, int(round(np_rng.exponential(dept["avg_los"] - 0.5))) + 1)
                    los_days = min(los_days, 21)
                    dis_hour = int(rng.randint(8, 19))
                    dis_min = int(rng.choice([0, 15, 30, 45]))
                    dis_dt = (curr_day + timedelta(days=los_days)).replace(hour=dis_hour, minute=dis_min)
                    bed_free_at[bed_id] = curr_day + timedelta(days=los_days)
                    patient_free_at[pat["patient_id"]] = curr_day + timedelta(days=los_days + 1)

                adm_type = (
                    "Emergency"
                    if d_id in ("DEPT-EMER", "DEPT-ICU")
                    else rng.choices(["Emergency", "Elective", "Transfer"], weights=[0.52, 0.38, 0.10])[0]
                )

                # Missing discharge date: active stays near end of June (dis_dt > REPORT_END)
                raw_dis_dt: datetime | None = dis_dt
                if dis_dt.date() > REPORT_END.date():
                    raw_dis_dt = None  # Active / open inpatient at 2026-06-30 cutoff

                admissions.append(
                    {
                        "admission_id": f"ADM-{adm_counter:06d}",
                        "patient_id": pat["patient_id"],
                        "patient_age": pat["age"],
                        "patient_age_group": pat["age_group"],
                        "patient_gender": pat["gender"],
                        "insurance_type": pat["insurance_type"],
                        "department_raw": messy_dept_name(dept["department_name"], rng),
                        "bed_id": bed_id,
                        "admission_type": adm_type,
                        "primary_diagnosis": rng.choice(dept["diagnoses"]),
                        "admission_dt_raw": format_messy_date(adm_dt, rng),
                        "discharge_dt_raw": format_messy_date(raw_dis_dt, rng),
                        "_adm_dt_true": adm_dt,
                        "_dis_dt_true": raw_dis_dt,
                        "_dept_id": d_id,
                    }
                )
                adm_counter += 1

    # --- Inject explicit messy anomalies for Data Quality & Edge-Case Verification ---

    # 1. Inject 5 stale missing discharge dates from Feb-Apr (true missing discharge anomaly)
    stale_candidates = [i for i, r in enumerate(admissions) if r["_adm_dt_true"] < datetime(2026, 4, 25) and r["_dis_dt_true"] is not None]
    for idx in rng.sample(stale_candidates, 5):
        admissions[idx]["discharge_dt_raw"] = ""

    # 2. Inject 15 bed-level overlapping stays (double-booked bed_id)
    multi_day_idxs = [i for i, r in enumerate(admissions) if r["_dis_dt_true"] is not None and (r["_dis_dt_true"].date() - r["_adm_dt_true"].date()).days >= 3]
    chosen_bed_overlap = rng.sample(multi_day_idxs, 15)
    for idx in chosen_bed_overlap:
        target = admissions[idx]
        # Find another admission in same department starting during target's stay, or create a colliding record
        same_dept_beds = beds_by_dept[target["_dept_id"]]
        alt_pat = rng.choice(patient_pool)
        overlap_start = target["_adm_dt_true"] + timedelta(days=1)
        overlap_end = overlap_start + timedelta(days=2)
        admissions.append(
            {
                "admission_id": f"ADM-{adm_counter:06d}",
                "patient_id": alt_pat["patient_id"],
                "patient_age": alt_pat["age"],
                "patient_age_group": alt_pat["age_group"],
                "patient_gender": alt_pat["gender"],
                "insurance_type": alt_pat["insurance_type"],
                "department_raw": messy_dept_name(
                    next(d["department_name"] for d in DEPARTMENTS if d["department_id"] == target["_dept_id"]),
                    rng,
                ),
                "bed_id": target["bed_id"],  # Intentional bed collision!
                "admission_type": "Emergency",
                "primary_diagnosis": "Acute Observation",
                "admission_dt_raw": format_messy_date(overlap_start, rng),
                "discharge_dt_raw": format_messy_date(overlap_end, rng),
                "_adm_dt_true": overlap_start,
                "_dis_dt_true": overlap_end,
                "_dept_id": target["_dept_id"],
            }
        )
        adm_counter += 1

    # 3. Inject 10 patient-level overlapping stays (same patient admitted to another bed before prior discharge)
    pat_overlap_candidates = rng.sample(multi_day_idxs, 10)
    for idx in pat_overlap_candidates:
        target = admissions[idx]
        other_dept = rng.choice(DEPARTMENTS)
        alt_bed = rng.choice(beds_by_dept[other_dept["department_id"]])
        overlap_start = target["_adm_dt_true"] + timedelta(days=1)
        overlap_end = overlap_start + timedelta(days=2)
        admissions.append(
            {
                "admission_id": f"ADM-{adm_counter:06d}",
                "patient_id": target["patient_id"],  # Same patient overlapping!
                "patient_age": target["patient_age"],
                "patient_age_group": target["patient_age_group"],
                "patient_gender": target["patient_gender"],
                "insurance_type": target["insurance_type"],
                "department_raw": other_dept["department_name"],
                "bed_id": alt_bed,
                "admission_type": "Transfer",
                "primary_diagnosis": rng.choice(other_dept["diagnoses"]),
                "admission_dt_raw": format_messy_date(overlap_start, rng),
                "discharge_dt_raw": format_messy_date(overlap_end, rng),
                "_adm_dt_true": overlap_start,
                "_dis_dt_true": overlap_end,
                "_dept_id": other_dept["department_id"],
            }
        )
        adm_counter += 1

    # 4. Inject 8 reversed-date corrupted records (discharge < admission)
    for _ in range(8):
        dept = rng.choice(DEPARTMENTS)
        pat = rng.choice(patient_pool)
        bad_adm = datetime(2026, rng.randint(1, 5), rng.randint(5, 25), 14, 0)
        bad_dis = bad_adm - timedelta(days=rng.randint(1, 3))
        admissions.append(
            {
                "admission_id": f"ADM-{adm_counter:06d}",
                "patient_id": pat["patient_id"],
                "patient_age": pat["age"],
                "patient_age_group": pat["age_group"],
                "patient_gender": pat["gender"],
                "insurance_type": pat["insurance_type"],
                "department_raw": dept["department_name"],
                "bed_id": rng.choice(beds_by_dept[dept["department_id"]]),
                "admission_type": "Emergency",
                "primary_diagnosis": rng.choice(dept["diagnoses"]),
                "admission_dt_raw": format_messy_date(bad_adm, rng),
                "discharge_dt_raw": format_messy_date(bad_dis, rng),
                "_adm_dt_true": bad_adm,
                "_dis_dt_true": bad_dis,
                "_dept_id": dept["department_id"],
            }
        )
        adm_counter += 1

    # 5. Inject 14 duplicate admission_id rows
    dup_rows = [dict(admissions[i]) for i in rng.sample(range(len(admissions) - 40), 14)]
    admissions.extend(dup_rows)

    # Shuffle rows to simulate raw unindexed hospital export
    rng.shuffle(admissions)

    df_raw = pd.DataFrame(admissions).drop(columns=["_adm_dt_true", "_dis_dt_true", "_dept_id"])
    raw_csv_path = raw_dir / "raw_hospital_admissions.csv"
    df_raw.to_csv(raw_csv_path, index=False)

    print(f"Generated {len(df_raw):,} raw admission rows -> {raw_csv_path}")
    print(f"Generated {len(dept_df)} departments & {len(bed_df)} licensed beds in {raw_dir}")


if __name__ == "__main__":
    main()
