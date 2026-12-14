// ============================================================================
// Power Query (M) Load & Type-Safe Transform Script for Power BI Desktop
// Update `DataFolderPath` parameter to point to your local `data/processed/` folder
// (or swap Csv.Document for Oracle.Database("<host>:<port>/<service>") to connect live).
// ============================================================================

let
    DataFolderPath = "C:\Users\rosha\OneDrive\Desktop\Abhay\data\processed\",

    LoadCsv = (fileName as text) as table =>
        let
            Source = Csv.Document(
                File.Contents(DataFolderPath & fileName),
                [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]
            ),
            Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true])
        in
            Promoted,

    FactAdmissions_Raw = LoadCsv("fact_admissions.csv"),
    FactAdmissions_Typed = Table.TransformColumnTypes(
        FactAdmissions_Raw,
        {
            {"admission_id", type text},
            {"patient_id", type text},
            {"department_id", type text},
            {"department_name", type text},
            {"bed_id", type text},
            {"raw_bed_id", type text},
            {"admission_date_key", Int64.Type},
            {"discharge_date_key", Int64.Type},
            {"admission_dt", type datetime},
            {"discharge_dt", type datetime},
            {"effective_discharge_date", type date},
            {"admission_type", type text},
            {"primary_diagnosis", type text},
            {"stay_status", type text},
            {"los_calendar_days", Int64.Type},
            {"los_hours", type number},
            {"effective_bed_days", Int64.Type},
            {"same_day_discharge_flag", Int64.Type},
            {"missing_discharge_flag", Int64.Type},
            {"stale_missing_discharge_flag", Int64.Type},
            {"patient_overlap_flag", Int64.Type},
            {"bed_overlap_flag", Int64.Type},
            {"bed_reassigned_flag", Int64.Type}
        }
    ),

    FactDailyOccupancy_Raw = LoadCsv("fact_daily_bed_occupancy.csv"),
    FactDailyOccupancy_Typed = Table.TransformColumnTypes(
        FactDailyOccupancy_Raw,
        {
            {"date_key", Int64.Type},
            {"stay_date", type date},
            {"department_id", type text},
            {"department_name", type text},
            {"occupied_beds", Int64.Type},
            {"licensed_beds", Int64.Type},
            {"occupancy_pct", type number},
            {"new_admissions", Int64.Type},
            {"discharges_count", Int64.Type},
            {"same_day_discharges", Int64.Type},
            {"is_peak_load_day", Int64.Type}
        }
    )
in
    [
        FACT_ADMISSIONS = FactAdmissions_Typed,
        FACT_DAILY_BED_OCCUPANCY = FactDailyOccupancy_Typed
    ]
