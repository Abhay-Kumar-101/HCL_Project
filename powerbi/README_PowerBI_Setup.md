# Power BI Dashboard Setup & `.pbix` Build Guide

> **Note:** Compiled `.pbix` files are proprietary binary ZIP archives generated exclusively by Microsoft Power BI Desktop (which is not installed in this headless environment). All model definitions, Power Query M scripts, DAX measures, and visual layout specifications are provided here so you can open/save `Hospital_Admissions_Occupancy.pbix` in under 3 minutes, while our **Live Interactive Web Dashboard** (`python app/dashboard_server.py`) runs the exact same KPIs, slicers, peak-load charts, and drill-downs immediately.

## 1. Data Model Relationships (Star Schema)
Load the 6 CSV files from `data/processed/` (or connect to Oracle views in `sql/oracle/03_views_occupancy_los.sql`):
- `DIM_DATE[date_key]` `1 -> *` `FACT_ADMISSIONS[admission_date_key]` (Single direction)
- `DIM_DATE[date_key]` `1 -> *` `FACT_DAILY_BED_OCCUPANCY[date_key]` (Single direction)
- `DIM_DEPARTMENT[department_id]` `1 -> *` `FACT_ADMISSIONS[department_id]` (Single direction)
- `DIM_DEPARTMENT[department_id]` `1 -> *` `FACT_DAILY_BED_OCCUPANCY[department_id]` (Single direction)
- `DIM_DEPARTMENT[department_id]` `1 -> *` `DIM_BED[department_id]` (Single direction)
- `DIM_BED[bed_id]` `1 -> *` `FACT_ADMISSIONS[bed_id]` (Single direction)
- `DIM_PATIENT[patient_id]` `1 -> *` `FACT_ADMISSIONS[patient_id]` (Single direction)

## 2. Import DAX Measures
Create a dedicated `_Measures` table and paste every measure from [DAX_Measures.dax](file:///C:/Users/rosha/OneDrive/Desktop/Abhay/powerbi/DAX_Measures.dax). Format:
- `Bed Occupancy %`, `Same-Day Discharge Rate %`, `Max Daily Occupancy %` -> Percentage (`0.00%`)
- `ALOS (Calendar Days)`, `ALOS (Effective Bed-Days)`, `Bed Turnover Rate` -> Decimal (`0.00`)
- `Total Admissions`, `Occupied Bed-Days`, `Peak-Load Days (>=85%)` -> Whole Number (`#,##0`)

## 3. Recommended Report Pages & Visuals
### Page 1: Executive Bed Occupancy & Admissions Overview
- **Top Slicers:** `DIM_DEPARTMENT[department_name]`, `DIM_DATE[year_month]`, `FACT_ADMISSIONS[admission_type]`
- **KPI Cards (Top Row):** `Total Admissions`, `ALOS (Calendar Days)`, `Bed Occupancy %` (conditional color using `[Occupancy Color Hex]`), `Peak-Load Days (>=85%)`, `Same-Day Discharge Rate %`
- **Main Line Chart:** `DIM_DATE[full_date]` vs `[Hospital Daily Occupancy %]` with constant reference lines at `0.85` (High Stress) and `0.90` (Critical)
- **Clustered Bar Chart:** `DIM_DEPARTMENT[department_name]` vs `[Bed Occupancy %]` and `[ALOS (Calendar Days)]` (enable Drill-Down to `DIM_BED[bed_type]`)

### Page 2: Peak-Load & Capacity Drill-Down
- **Matrix Visual (Drill-Down Hierarchy):** `Department -> Bed Type -> Stay Status -> Admission ID`
- **Peak-Load Days Table:** Filtered to `[Hospital Daily Occupancy %] >= 0.85`, sorted descending
- **Data Quality Audit Card Strip:** `[Active Open Stays]`, `[Same-Day Discharges]`, `[Patient Overlaps Flagged]`, `[Bed Overlaps Resolved]`
