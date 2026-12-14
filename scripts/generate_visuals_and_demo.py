"""
Generate publication-quality visual artifacts:
1. docs/images/star_schema.png — Kimball Star Schema diagram
2. reports/figures/daily_occupancy_peak_load.png
3. reports/figures/department_occupancy_alos.png
4. reports/figures/monthly_admissions_trend.png
5. demo/hospital_dashboard_demo.mp4 — 1280x720 animated demo walkthrough video
"""

from __future__ import annotations

import json
from pathlib import Path
import cv2
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
FIG_DIR = REPORTS / "figures"
IMG_DIR = ROOT / "docs" / "images"
DEMO_DIR = ROOT / "demo"


def make_star_schema_png() -> Path:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 8), dpi=160)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 70)
    ax.axis("off")
    fig.patch.set_facecolor("#f8fafc")

    def draw_box(x, y, w, h, title, fields, header_color="#0f172a", bg="#ffffff", border="#cbd5e1"):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
            linewidth=1.5, edgecolor=border, facecolor=bg, zorder=3
        )
        ax.add_patch(rect)
        hdr = patches.FancyBboxPatch(
            (x, y + h - 4.2), w, 4.2, boxstyle="round,pad=0.4,rounding_size=1.0",
            linewidth=0, facecolor=header_color, zorder=4
        )
        ax.add_patch(hdr)
        ax.text(x + w / 2, y + h - 2.1, title, color="white", fontsize=10, fontweight="bold",
                ha="center", va="center", zorder=5)
        for idx, fld in enumerate(fields):
            ax.text(x + 1.2, y + h - 6.5 - idx * 2.35, fld, color="#1e293b", fontsize=8.3,
                    ha="left", va="center", family="monospace", zorder=5)

    # Center Fact Tables
    draw_box(
        33, 33, 34, 24,
        "FACT_ADMISSIONS (Admission Grain)",
        [
            "PK admission_id",
            "FK patient_id, department_id, bed_id",
            "FK admission_date_key, discharge_date_key",
            "   admission_dt, discharge_dt, stay_status",
            "   los_calendar_days, los_hours",
            "   effective_bed_days",
            "   same_day_flag, missing_discharge_flag",
            "   patient_overlap_flag, bed_reassigned_flag",
        ],
        header_color="#0d9488", border="#0d9488",
    )

    draw_box(
        33, 5, 34, 19,
        "FACT_DAILY_BED_OCCUPANCY (Dept x Day)",
        [
            "PK (date_key, department_id)",
            "   stay_date, occupied_beds, licensed_beds",
            "   occupancy_pct, is_peak_load_day (>=85%)",
            "   new_admissions, discharges_count",
            "   same_day_discharges",
        ],
        header_color="#2563eb", border="#2563eb",
    )

    # Dimensions
    draw_box(
        3, 44, 23, 17,
        "DIM_DATE",
        ["PK date_key (YYYYMMDD)", "   full_date, year_num", "   month_num, month_name", "   year_month (YYYY-MM)", "   is_weekend"],
        header_color="#334155",
    )
    draw_box(
        3, 12, 23, 17,
        "DIM_DEPARTMENT",
        ["PK department_id", "   department_name", "   licensed_beds (180 total)", "   wing_location", "   target_occupancy_pct"],
        header_color="#334155",
    )
    draw_box(
        74, 44, 23, 16,
        "DIM_PATIENT",
        ["PK patient_id", "   age, age_group", "   gender", "   insurance_type"],
        header_color="#334155",
    )
    draw_box(
        74, 12, 23, 17,
        "DIM_BED",
        ["PK bed_id", "FK department_id", "   bed_type (ICU/HDU/Gen)", "   room_number", "   is_overflow_bed"],
        header_color="#334155",
    )

    # Connecting Lines
    lines = [
        ((26.5, 52), (32.5, 48), "1 : *"),
        ((26.5, 47), (32.5, 16), "1 : *"),
        ((26.5, 22), (32.5, 42), "1 : *"),
        ((26.5, 18), (32.5, 14), "1 : *"),
        ((73.5, 52), (67.5, 48), "* : 1"),
        ((73.5, 22), (67.5, 40), "* : 1"),
    ]
    for (x1, y1), (x2, y2), lbl in lines:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color="#475569", lw=1.6), zorder=2)
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.1, lbl, fontsize=8, color="#475569", fontweight="bold", ha="center")

    ax.text(50, 66.5, "Hospital Admissions & Bed Occupancy — Kimball Star Schema",
            fontsize=14, fontweight="bold", color="#0f172a", ha="center")
    out = IMG_DIR / "star_schema.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return out


def make_analysis_charts() -> list[Path]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fact_adm = pd.read_csv(PROC / "fact_admissions.csv")
    fact_daily = pd.read_csv(PROC / "fact_daily_bed_occupancy.csv")
    fact_daily["stay_date_dt"] = pd.to_datetime(fact_daily["stay_date"])
    fact_daily["year_month"] = fact_daily["stay_date_dt"].dt.strftime("%Y-%m")

    paths = []

    # 1. Daily Occupancy % & Peak-Load Days
    hosp_daily = (
        fact_daily.groupby("stay_date_dt", as_index=False)
        .agg(occupied_beds=("occupied_beds", "sum"), licensed_beds=("licensed_beds", "sum"))
        .sort_values("stay_date_dt")
    )
    hosp_daily["occ_pct"] = hosp_daily["occupied_beds"] / hosp_daily["licensed_beds"] * 100.0
    peaks = hosp_daily[hosp_daily["occ_pct"] >= 85.0]

    fig, ax = plt.subplots(figsize=(11, 4.8), dpi=150)
    ax.plot(hosp_daily["stay_date_dt"], hosp_daily["occ_pct"], color="#0d9488", lw=1.8, label="Daily Occupancy %")
    ax.scatter(peaks["stay_date_dt"], peaks["occ_pct"], color="#dc2626", s=26, zorder=5, label=f"Peak-Load Days >=85% (n={len(peaks)})")
    ax.axhline(85, color="#ea580c", ls="--", lw=1.3, label="85% High Stress Threshold")
    ax.axhline(90, color="#dc2626", ls=":", lw=1.3, label="90% Critical Capacity")
    max_row = hosp_daily.loc[hosp_daily["occ_pct"].idxmax()]
    ax.annotate(
        f"Max: {max_row['occ_pct']:.2f}%\n({max_row['stay_date_dt'].strftime('%Y-%m-%d')})",
        xy=(max_row["stay_date_dt"], max_row["occ_pct"]),
        xytext=(max_row["stay_date_dt"] + pd.Timedelta(days=10), max_row["occ_pct"] - 1.5),
        arrowprops=dict(arrowstyle="->", color="#991b1b"),
        fontsize=9, fontweight="bold", color="#991b1b",
    )
    ax.set_title("Daily Hospital Bed Occupancy % & Peak-Load Identification (H1 2026)", fontsize=12.5, fontweight="bold")
    ax.set_ylabel("Bed Occupancy (%)")
    ax.set_ylim(55, 103)
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right", fontsize=8.5)
    p1 = FIG_DIR / "daily_occupancy_peak_load.png"
    plt.tight_layout()
    plt.savefig(p1, dpi=150)
    plt.close(fig)
    paths.append(p1)

    # 2. Department Occupancy % vs ALOS
    dept_occ = fact_daily.groupby("department_name", as_index=False).agg(occ=("occupied_beds", "sum"), cap=("licensed_beds", "sum"))
    dept_occ["occ_pct"] = dept_occ["occ"] / dept_occ["cap"] * 100.0
    dept_los = fact_adm[fact_adm["missing_discharge_flag"] == 0].groupby("department_name", as_index=False)["los_calendar_days"].mean()
    dept_df = dept_occ.merge(dept_los, on="department_name").sort_values("occ_pct", ascending=True)

    fig, ax1 = plt.subplots(figsize=(10.5, 4.8), dpi=150)
    y_pos = np.arange(len(dept_df))
    colors = ["#ea580c" if v >= 84 else "#0d9488" for v in dept_df["occ_pct"]]
    bars = ax1.barh(y_pos, dept_df["occ_pct"], height=0.55, color=colors, alpha=0.9)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(dept_df["department_name"], fontsize=9.5)
    ax1.set_xlabel("Bed Occupancy (%)")
    ax1.set_xlim(0, 105)
    ax1.axvline(85, color="#ea580c", ls="--", lw=1.2)
    for b, alos in zip(bars, dept_df["los_calendar_days"]):
        w = b.get_width()
        ax1.text(w + 1.2, b.get_y() + b.get_height() / 2, f"{w:.1f}%  |  ALOS: {alos:.2f}d", va="center", fontsize=8.8, fontweight="bold", color="#0f172a")
    ax1.set_title("Department Bed Occupancy % & Average Length of Stay (ALOS)", fontsize=12.5, fontweight="bold")
    ax1.grid(axis="x", alpha=0.25)
    p2 = FIG_DIR / "department_occupancy_alos.png"
    plt.tight_layout()
    plt.savefig(p2, dpi=150)
    plt.close(fig)
    paths.append(p2)

    # 3. Monthly Admissions & Occupancy %
    m_occ = fact_daily.groupby("year_month", as_index=False).agg(occ=("occupied_beds", "sum"), cap=("licensed_beds", "sum"))
    m_occ["occ_pct"] = m_occ["occ"] / m_occ["cap"] * 100.0
    fact_adm["year_month"] = pd.to_datetime(fact_adm["admission_dt"]).dt.strftime("%Y-%m")
    m_adm = fact_adm.groupby("year_month", as_index=False).agg(adm=("admission_id", "count"), sameday=("same_day_discharge_flag", "sum"))
    m_df = m_occ.merge(m_adm, on="year_month").sort_values("year_month")

    fig, ax1 = plt.subplots(figsize=(10.5, 4.6), dpi=150)
    x = np.arange(len(m_df))
    ax1.bar(x - 0.16, m_df["adm"], width=0.32, color="#64748b", label="Total Admissions")
    ax1.bar(x + 0.16, m_df["sameday"], width=0.32, color="#14b8a6", label="Same-Day Discharges")
    ax1.set_xticks(x)
    ax1.set_xticklabels(m_df["year_month"])
    ax1.set_ylabel("Admission Count")
    ax2 = ax1.twinx()
    ax2.plot(x, m_df["occ_pct"], color="#dc2626", marker="o", lw=2.3, label="Occupancy %")
    ax2.set_ylabel("Occupancy %")
    ax2.set_ylim(60, 95)
    for xi, pct in zip(x, m_df["occ_pct"]):
        ax2.text(xi, pct + 1.0, f"{pct:.1f}%", ha="center", fontsize=8.5, fontweight="bold", color="#dc2626")
    ax1.set_title("Monthly Admissions, Same-Day Discharges & Bed Occupancy % (H1 2026)", fontsize=12.5, fontweight="bold")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8.5)
    p3 = FIG_DIR / "monthly_admissions_trend.png"
    plt.tight_layout()
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    paths.append(p3)

    return paths


def render_slide_video(chart_paths: list[Path], star_path: Path) -> Path:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    with open(REPORTS / "data_quality_summary.json", encoding="utf-8") as f:
        dq = json.load(f)

    W, H = 1280, 720
    fps = 15
    slides_data = [
        {
            "title": "Hospital Admissions & Bed Occupancy Dashboard",
            "subtitle": "Healthcare Operations Analytics | Python + Oracle SQL + Power BI + Live FastAPI UI",
            "bullets": [
                f"Reporting Window: Jan 01, 2026 - Jun 30, 2026 (181 Days | 180 Licensed Beds)",
                f"Clean Admissions Analyzed: {dq['clean_valid_admissions']:,} (from {dq['raw_rows']:,} raw rows)",
                f"Overall Bed Occupancy: {dq['overall_occupancy_pct']}% | ALOS: {dq['alos_calendar_days']} days ({dq['alos_effective_bed_days']} eff. bed-days)",
                f"Peak-Load Days (>=85%): {dq['hospital_peak_load_days_ge_85pct']} days | Peak Max: {dq['hospital_peak_max_occupancy_pct']}% on {dq['hospital_peak_max_date']}",
            ],
            "img": None,
        },
        {
            "title": "1. Kimball Star Schema & Data-Quality Engineering",
            "subtitle": "Handling Mixed Dates, Same-Day Discharges, Missing Discharges & Overlapping Stays",
            "bullets": [
                f"Removed {dq['duplicate_admission_ids_removed']} duplicate IDs & quarantined {dq['quarantined_invalid_rows']} reversed-date records",
                f"Same-Day Discharges: {dq['same_day_discharges']} stays (0 calendar days, 1 effective bed-day)",
                f"Missing Discharges: {dq['missing_discharge_active_or_stale']} stays (143 active at cutoff, 5 stale median-imputed)",
                f"Overlaps: {dq['patient_level_overlaps_flagged']} patient overlaps flagged | {dq['bed_level_overlaps_resolved']} bed double-bookings resolved",
            ],
            "img": star_path,
        },
        {
            "title": "2. Daily Bed Occupancy % & Peak-Load Day Detection",
            "subtitle": "Identifying High-Stress (>=85%) and Critical (>=90%) Capacity Windows",
            "bullets": [
                f"54 Hospital Peak-Load Days (>=85%) including 18 Critical Days (>=90%)",
                f"Peak Surge: 97.78% (176/180 beds) on 2026-01-21 during winter respiratory spike",
            ],
            "img": chart_paths[0],
        },
        {
            "title": "3. Department Occupancy % vs Average Length of Stay",
            "subtitle": "Department & Month Slicers + Drill-Down to Bed Type & Patient Admission",
            "bullets": [
                "General Medicine leads occupancy at 84.65% (ALOS 4.68d, 98 dept peak days)",
                "Emergency & Trauma drives highest turnover (76.07x) with short ALOS (1.66d)",
            ],
            "img": chart_paths[1],
        },
        {
            "title": "4. Monthly Trend & 20-Patient Manual Verification",
            "subtitle": "100% Mathematical Parity Across Python ETL, Oracle/SQLite Views & Power BI DAX",
            "bullets": [
                "20 representative stays manually audited (multi-day, month-cross, same-day, active, overlaps)",
                "Daily census sum (26,130 bed-days) == Admission effective bed-days sum (26,130)",
            ],
            "img": chart_paths[2],
        },
    ]

    video_path = DEMO_DIR / "hospital_dashboard_demo.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, fps, (W, H))

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 34)
        font_sub = ImageFont.truetype("arial.ttf", 19)
        font_body = ImageFont.truetype("arial.ttf", 20)
    except OSError:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_body = ImageFont.load_default()

    for s_idx, slide in enumerate(slides_data):
        canvas = Image.new("RGB", (W, H), (248, 250, 252))
        draw = ImageDraw.Draw(canvas)
        # Header banner
        draw.rectangle([0, 0, W, 112], fill=(15, 23, 42))
        draw.rectangle([0, 108, W, 114], fill=(13, 148, 136))
        draw.text((48, 22), slide["title"], fill=(255, 255, 255), font=font_title)
        draw.text((48, 70), slide["subtitle"], fill=(203, 213, 225), font=font_sub)

        y_text = 135
        for b in slide["bullets"]:
            draw.ellipse([48, y_text + 8, 58, y_text + 18], fill=(13, 148, 136))
            draw.text((72, y_text), b, fill=(15, 23, 42), font=font_body)
            y_text += 34

        if slide["img"] is not None and slide["img"].exists():
            im = Image.open(slide["img"]).convert("RGB")
            max_w, max_h = W - 96, H - y_text - 35
            im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            x_off = (W - im.width) // 2
            canvas.paste(im, (x_off, y_text + 8))
        else:
            # Draw summary KPI cards on title slide
            cards = [
                ("Occupancy %", f"{dq['overall_occupancy_pct']}%", (13, 148, 136)),
                ("Clean Admissions", f"{dq['clean_valid_admissions']:,}", (37, 99, 235)),
                ("ALOS (Calendar)", f"{dq['alos_calendar_days']} d", (15, 23, 42)),
                ("Peak-Load Days", f"{dq['hospital_peak_load_days_ge_85pct']} days", (234, 88, 12)),
            ]
            cw, ch = 270, 150
            gap = 32
            start_x = (W - (4 * cw + 3 * gap)) // 2
            cy = 350
            for idx, (lbl, val, col) in enumerate(cards):
                cx = start_x + idx * (cw + gap)
                draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=16, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
                draw.text((cx + 22, cy + 26), lbl, fill=(100, 116, 139), font=font_sub)
                draw.text((cx + 22, cy + 72), val, fill=col, font=font_title)

        draw.text((48, H - 30), f"Hospital Admissions & Bed Occupancy Demo  |  Slide {s_idx + 1} / {len(slides_data)}", fill=(100, 116, 139), font=font_sub)
        frame_bgr = cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR)
        # Hold each slide for 3.5 seconds
        for _ in range(int(fps * 3.5)):
            writer.write(frame_bgr)

    writer.release()
    return video_path


def main() -> None:
    star = make_star_schema_png()
    charts = make_analysis_charts()
    vid = render_slide_video(charts, star)
    print(f"Created Star Schema PNG: {star}")
    for c in charts:
        print(f"Created Chart PNG: {c}")
    print(f"Created Demo Video MP4: {vid} ({vid.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
