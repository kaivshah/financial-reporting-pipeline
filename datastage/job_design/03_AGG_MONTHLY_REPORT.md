# DataStage Parallel Job: AGG_MONTHLY_REPORT

**Project:** PROJECT_FIN_RPT
**Job type:** Parallel
**Purpose:** Produce the month-end regional/transaction-type summary
report from validated transactions — the deliverable the box job exists
to produce.

## Stage flow

```
[Data Set: DS_TXN_VALIDATED] --> [Aggregator: AGG_REGION_TYPE] --> [Transformer: TFM_FORMAT_REPORT] --> [Seq File: monthly_summary_report.csv]
```

### Aggregator: AGG_REGION_TYPE
- Grouping keys: `region`, `account_type`, `transaction_type`,
  `Substring(transaction_date,1,7)` (year-month)
- Aggregations:
  - `txn_count` = Count of rows
  - `total_amount` = Sum(amount)
  - `avg_amount` = Mean(amount)
  - `min_amount` / `max_amount` = Min/Max(amount)
- Method: **Hash** (grouping cardinality here — 5 regions × 4 account
  types × 5 txn types × 1 month — is small enough that Hash is fine;
  a production version spanning many months would switch to **Sort**
  aggregation to avoid holding all groups in memory).

### Transformer: TFM_FORMAT_REPORT
- Rounds `total_amount`/`avg_amount` to 2 decimal places
- Derives `report_period` as `"YYYY-MM"` display string
- Derives `generated_timestamp` = `DSJobStartTimestamp`

### Seq File: monthly_summary_report.csv
Final output, one row per (region, account_type, transaction_type,
month). This is the artifact that would be handed to the reporting/
regulatory team or loaded into a BI layer.

## Note on scope
This report format (regional/type transaction summary) is illustrative
— a real regulatory report (e.g. call report schedules, CTR/SAR feeder
extracts) has a fixed, agency-defined layout. The pipeline mechanics
(validate → aggregate → format → reconcile, orchestrated by
date-driven Autosys dependencies) are what transfer directly; the
actual report schema would come from the business/compliance team's
spec in a real engagement.
