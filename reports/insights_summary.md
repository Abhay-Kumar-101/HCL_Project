# Executive Insights Summary — Hospital Admissions & Bed Occupancy (H1 2026)

## 1. Headline Operational KPIs (Jan 1 – Jun 30, 2026)
- **Total Clean Admissions:** `7,521` (`7,373` completed discharges, `143` active open stays at June 30 cutoff, `5` stale missing-discharge records imputed)
- **Overall Bed Occupancy:** **`80.20%`** (`26,130` occupied bed-days out of `32,580` licensed bed-days across `180` beds)
- **Average Length of Stay (ALOS):** **`3.34` calendar days** (`3.47` effective bed-days including same-day 1-bed-day utilization)
- **Same-Day Discharges:** `952` stays (`12.91%` of completed discharges)
- **Hospital Peak-Load Days (≥ 85% Capacity):** **`54` days** out of 181 (`29.8%` of all days), including **`18` Critical Days (≥ 90%)**
- **Peak Single-Day Occupancy:** **`97.78%`** (`176 / 180` beds occupied) on **`2026-01-21`**

![Daily Occupancy & Peak-Load Days](figures/daily_occupancy_peak_load.png)

---

## 2. Department Performance & Capacity Bottlenecks

| Department | Licensed Beds | Admissions | ALOS (Cal) | Bed Turnover | Occupancy % | Dept Peak Days (≥85%) |
|---|---:|---:|---:|---:|---:|---:|
| **General Medicine** | 45 | 1,460 | 4.68 d | 31.67x | **84.65%** | **98** |
| **Cardiology** | 30 | 1,048 | 4.16 d | 34.07x | **82.08%** | **90** |
| **Emergency & Trauma** | 30 | 2,301 | 1.66 d | **76.07x** | **81.47%** | 81 |
| **Pediatrics** | 25 | 1,140 | 3.03 d | 44.76x | 78.72% | 67 |
| **ICU / Critical Care** | 20 | 503 | **5.56 d** | 24.20x | 77.24% | 80 |
| **Orthopedics** | 30 | 1,069 | 3.66 d | 34.70x | 73.59% | 38 |

![Department Occupancy & ALOS](figures/department_occupancy_alos.png)

### Key Departmental Findings
1. **General Medicine is the primary structural bottleneck:** Running at `84.65%` average occupancy across H1 with `98` days exceeding `85%` capacity and a high ALOS (`4.68` days). Even minor respiratory surges push it into overflow.
2. **Cardiology & ICU experience frequent acute spikes:** Cardiology logged `90` peak-load days (`82.08%` average), while ICU averaged `77.24%` overall yet experienced `80` days ≥ `85%` due to long-stay critical patients (`5.56`-day ALOS).
3. **Emergency & Trauma is a high-velocity throughput engine:** Handles `30.6%` of all admissions (`2,301` stays) with a `76.07x` bed turnover rate and `1.66`-day ALOS, absorbing substantial same-day observation volume.

---

## 3. Monthly Trend & Seasonal Peak-Load Windows

| Month | Admissions | Same-Day Discharges | Occupied Bed-Days | Available Bed-Days | Occupancy % |
|---|---:|---:|---:|---:|---:|
| **2026-01** | 1,353 | 189 | 4,353 | 5,580 | 78.01% |
| **2026-02** | 1,200 | 146 | 4,041 | 5,040 | 80.18% |
| **2026-03** | 1,221 | 147 | 4,417 | 5,580 | 79.16% |
| **2026-04** | 1,210 | 151 | 4,324 | 5,400 | 80.07% |
| **2026-05** | 1,257 | 153 | 4,500 | 5,580 | 80.65% |
| **2026-06** | 1,280 | 166 | 4,495 | 5,400 | **83.24%** |

![Monthly Admissions & Occupancy Trend](figures/monthly_admissions_trend.png)

- **Highest Single-Day Surge:** Mid-January (`2026-01-17` to `2026-01-21`, peaking at `97.78%`) and `2026-03-19` (`97.22%`) produced the sharpest hospital-wide capacity crunches.
- **Highest Monthly Utilization:** **June 2026 (`83.24%`)** had the highest sustained monthly occupancy, driven by concurrent high admissions (`1,280`) and active end-of-quarter inpatient census.

---

## 4. Operational Recommendations
1. **Flex-Bed Buffer for General Medicine & Cardiology:** Designate `4–6` cross-trained step-down swing beds from lower-utilization Orthopedics (`73.59%`) during January, March, and June surge weeks.
2. **Proactive Discharge Lounge for Same-Day / Morning Discharges:** Shifting multi-day discharges in General Medicine earlier by 4 hours frees beds ahead of afternoon Emergency admissions, reducing double-bookings (`215` raw bed collisions observed).
3. **Automated EHR Discharge-Timestamp Validation:** Add hard UI validation in the admission system to prevent `discharge_dt < admission_dt` (`8` quarantined cases) and flag open stays exceeding `14` days (`5` stale missing-discharge records caught).
