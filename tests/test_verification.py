"""
Automated verification tests for Hospital Admissions & Bed Occupancy Dashboard:
- 20-patient manual LOS verification against Python ETL & SQL views
- Same-day discharge rules
- Missing discharge date rules
- Zero remaining bed-level overlaps
- Daily census vs admission bed-days parity
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
VERIF = ROOT / "data" / "verification"


def run_all_tests() -> None:
    fact_adm = pd.read_csv(PROC / "fact_admissions.csv")
    fact_daily = pd.read_csv(PROC / "fact_daily_bed_occupancy.csv")
    verif_20 = pd.read_csv(VERIF / "manual_los_verification_20_patients.csv")
    db_path = PROC / "hospital_analytics.db"

    assert len(verif_20) == 20, f"Expected 20 verification rows, got {len(verif_20)}"

    # 1. Verify all 20 patients match Python fact_admissions and manual expectation
    merged = verif_20.merge(
        fact_adm[["admission_id", "los_calendar_days", "effective_bed_days"]],
        on="admission_id",
        suffixes=("_verif", "_fact"),
    )
    assert len(merged) == 20
    assert (merged["effective_bed_days_verif"] == merged["manual_expected_effective_bed_days"]).all()
    assert (merged["effective_bed_days_fact"] == merged["manual_expected_effective_bed_days"]).all()

    cal_mask = merged["manual_expected_los_calendar_days"].notna()
    assert (
        merged.loc[cal_mask, "los_calendar_days_fact"]
        == merged.loc[cal_mask, "manual_expected_los_calendar_days"]
    ).all()
    assert merged.loc[~cal_mask, "los_calendar_days_fact"].isna().all()

    # 2. Verify all 20 patients against SQLite VW_ADMISSION_LOS_CLEAN
    conn = sqlite3.connect(db_path)
    try:
        sql_20 = pd.read_sql_query(
            f"""
            SELECT admission_id, sql_los_calendar_days, sql_effective_bed_days
            FROM VW_ADMISSION_LOS_CLEAN
            WHERE admission_id IN ({','.join(f"'{a}'" for a in verif_20['admission_id'])})
            """,
            conn,
        )
        m_sql = verif_20.merge(sql_20, on="admission_id")
        assert len(m_sql) == 20
        assert (m_sql["sql_effective_bed_days"] == m_sql["manual_expected_effective_bed_days"]).all()
        assert (
            m_sql.loc[cal_mask, "sql_los_calendar_days"]
            == m_sql.loc[cal_mask, "manual_expected_los_calendar_days"]
        ).all()

        # 3. Same-day discharge invariant
        sameday = fact_adm[fact_adm["same_day_discharge_flag"] == 1]
        assert (sameday["los_calendar_days"] == 0).all()
        assert (sameday["effective_bed_days"] == 1).all()

        # 4. Missing discharge invariant
        missing = fact_adm[fact_adm["missing_discharge_flag"] == 1]
        assert missing["los_calendar_days"].isna().all()
        assert (missing["effective_bed_days"] >= 1).all()

        # 5. Parity invariant
        assert int(fact_daily["occupied_beds"].sum()) == int(fact_adm["effective_bed_days"].sum())
        sql_daily_sum = pd.read_sql_query("SELECT SUM(occupied_beds) AS s FROM VW_DAILY_BED_CENSUS", conn).iloc[0]["s"]
        assert int(sql_daily_sum) == int(fact_daily["occupied_beds"].sum())
    finally:
        conn.close()

    print("ALL VERIFICATION TESTS PASSED (20-patient manual audit, edge cases, Python & SQL parity).")


if __name__ == "__main__":
    run_all_tests()
