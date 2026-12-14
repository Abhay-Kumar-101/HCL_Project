# Demo Walkthrough Script (2–3 Minutes)

- **Video Artifact:** [hospital_dashboard_demo.mp4](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/demo/hospital_dashboard_demo.mp4) (animated 5-slide visual walkthrough rendered from project outputs)
- **Live Interactive Demo:** Start `python app/dashboard_server.py` and open `http://127.0.0.1:8050`

## Live Presentation Flow
1. **0:00 – 0:30 | Problem & Architecture:** Show the Star Schema ([star_schema.png](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/docs/images/star_schema.png)) and explain why a dual-fact model (`FACT_ADMISSIONS` + `FACT_DAILY_BED_OCCUPANCY`) accurately handles month-crossing stays.
2. **0:30 – 1:10 | Data Cleaning & 20-Patient Audit:** Open the **"20-Patient Audit & Data Quality"** tab in the live dashboard to walk through same-day discharges (`952`), missing discharge dates (`148`), overlapping stays (`22` patient / `215` bed collisions resolved), and the 20 manually verified records.
3. **1:10 – 2:00 | Executive KPIs & Peak-Load Days:** Switch back to **"Occupancy & Drill-Down"**, point out `80.2%` overall occupancy, `3.34d` ALOS, and the `54` peak-load days (`>=85%`), highlighting `2026-01-21` (`97.78%`).
4. **2:00 – 2:45 | Slicers & Drill-Down:** Use the **Department** slicer (e.g., `General Medicine` at `84.65%`) and **Month** slicer (`2026-06` at `83.24%`), click a Bed Type row (`HDU` / `General Ward`) to drill down to individual patient admissions.
5. **2:45 – 3:00 | SQL & Power BI Parity:** Show `python sql/sqlite_runner.py` and `powerbi/DAX_Measures.dax` confirming `26,130 == 26,130` bed-days across Python, SQL, and BI.
