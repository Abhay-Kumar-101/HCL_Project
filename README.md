Deployment Link : https://hcl-hospital-dashboard.onrender.com
# Hospital Admissions & Bed Occupancy Dashboard (Healthcare Analytics)

An end-to-end **Healthcare Operations & Capacity Analytics** project integrating **Python date handling & ETL**, **Oracle SQL dimensional modeling & views** (with a runnable SQLite parity verifier), **Power BI DAX & Power Query M assets**, and a **Live Interactive Web Dashboard** (FastAPI + Plotly) with **Department & Month slicers**, **Peak-Load Day detection**, **Bed-Type / Patient Drill-Down**, and a **20-Patient Manual Verification Audit**.

---

## Key Results (H1 2026: Jan 1 – Jun 30, 2026)
- **Clean Valid Admissions:** `7,521` (from `7,543` raw rows; `14` duplicates removed, `8` reversed-date anomalies quarantined)
- **Bed Occupancy %:** **`80.20%`** (`26,130` occupied bed-days / `32,580` available bed-days across `180` licensed beds)
- **Average Length of Stay (ALOS):** **`3.34` calendar days** (`3.47` effective bed-days)
- **Edge Cases Resolved:**
  - `952` **Same-Day Discharges** (`los_calendar_days = 0`, `effective_bed_days = 1`)
  - `148` **Missing Discharge Dates** (`143` active open stays imputed to `2026-06-30` cutoff; `5` stale anomalies median-imputed)
  - `22` **Patient-Level Overlapping Stays** flagged & `215` **Bed-Level Double Bookings** resolved (`4` overflow beds allocated)
- **Peak-Load Days (≥ 85% Occupancy):** **`54` days** (`18` Critical ≥ 90%), peaking at **`97.78%`** (`176/180` beds) on **`2026-01-21`**
- **Python ↔ SQL Parity:** **100% Verified** (`26,130 == 26,130` bed-days, `0` remaining bed overlaps)

---

## Project Structure

```text
├── app/
│   ├── dashboard_server.py               # FastAPI server mirroring Power BI KPIs, slicers & drill-down
│   └── templates/dashboard.html          # Interactive Plotly dashboard UI + 20-patient audit tab
├── data/
│   ├── raw/                              # Messy raw admissions CSV & dimension seeds
│   ├── processed/                        # Star-schema CSVs + quarantined_admissions.csv
│   └── verification/
│       └── manual_los_verification_20_patients.csv
├── demo/
│   ├── hospital_dashboard_demo.mp4       # Animated 5-slide walkthrough video (1280x720)
│   └── DEMO_SCRIPT.md                    # Live presentation script
├── docs/
│   ├── problem_statement_and_kpis.md     # Problem statement, edge-case rules & KPI formulas
│   ├── star_schema_diagram.md            # Mermaid ERD & dual-fact design rationale
│   ├── manual_los_verification.md        # Manual 20-patient LOS audit table
│   └── images/star_schema.png            # Star-schema visual diagram
├── notebooks/
│   └── admissions_cleaning_and_eda.ipynb # Jupyter notebook for cleaning & EDA
├── powerbi/
│   ├── DAX_Measures.dax                  # Complete DAX measure library
│   ├── PowerQuery_M_Transform.pq         # Power Query M import & typing script
│   └── README_PowerBI_Setup.md           # Step-by-step .pbix build guide
├── reports/
│   ├── data_quality_report.md            # Full data-quality audit
│   ├── data_quality_summary.json         # Machine-readable audit metrics
│   ├── data_quality_issues.csv           # Row-level issue & resolution log
│   ├── insights_summary.md               # Executive findings & capacity recommendations
│   └── figures/                          # PNG analytical charts
├── scripts/
│   ├── generate_raw_data.py              # Synthetic messy hospital admissions generator
│   ├── clean_admissions.py               # Python date-parsing, overlap resolution & Star Schema ETL
│   └── generate_visuals_and_demo.py      # Generates PNG diagrams, charts & MP4 demo video
├── sql/
│   ├── oracle/
│   │   ├── 01_ddl_star_schema.sql        # Oracle 19c+ Star Schema DDL & indexes
│   │   ├── 02_load_data.sql              # Oracle External Table & MERGE loader
│   │   ├── 03_views_occupancy_los.sql    # Oracle LOS, Daily Census, Dept KPI & Peak-Load views
│   │   ├── 04_kpi_and_peak_load_queries.sql
│   │   └── sqlldr_fact_admissions.ctl    # SQL*Loader control file
│   └── sqlite_runner.py                  # Runnable SQLite parity verifier
└── tests/
    └── test_verification.py              # Automated tests (20-patient audit, edge cases, parity)
```

---

## Quick Start (Run Everything Locally)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Generate raw data & run Python cleaning pipeline:**
   ```bash
   python scripts/generate_raw_data.py
   python scripts/clean_admissions.py
   ```
3. **Run SQL verification & automated test suite:**
   ```bash
   python sql/sqlite_runner.py
   python tests/test_verification.py
   ```
4. **Launch the Live Interactive Dashboard:**
   ```bash
   python app/dashboard_server.py
   ```
   Open **`http://127.0.0.1:8050`** in your browser to use the Department & Month slicers, inspect Peak-Load Days, drill down into Bed Types & Patient Admissions, and review the 20-Patient Manual Verification tab.

5. **Power BI Setup:**
   Follow [powerbi/README_PowerBI_Setup.md](powerbi/README_PowerBI_Setup.md) with [DAX_Measures.dax](powerbi/DAX_Measures.dax) and [PowerQuery_M_Transform.pq](powerbi/PowerQuery_M_Transform.pq) in Power BI Desktop to save as `.pbix`.

6. **Push to GitHub (Optional):**
   ```bash
   git remote add origin https://github.com/<your-username>/hospital-admissions-bed-occupancy.git
   git branch -M main
   git push -u origin main
   ```
