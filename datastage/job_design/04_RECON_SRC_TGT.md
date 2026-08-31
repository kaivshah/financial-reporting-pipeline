# DataStage Parallel Job: RECON_SRC_TGT

**Project:** PROJECT_FIN_RPT
**Job type:** Parallel
**Purpose:** Source-to-target reconciliation gate. Confirms the pipeline
didn't silently lose or duplicate rows between raw extract and final
report before Autosys is allowed to mark the box job successful and
release the report to downstream consumers.

## Stage flow

```
[Table: etl_control.job_run_stats] --> [Transformer: TFM_RECON_CHECK] --+--> [Table: etl_control.reconciliation_log]
                                                                          \--> [Seq File: recon_status.flag]  (SUCCESS / FAIL)
```

### Transformer: TFM_RECON_CHECK
Reads the row counts written by `VAL_TXN_QUALITY` and the report row
count from `AGG_MONTHLY_REPORT`, and evaluates:

```
rows_in == rows_validated + rows_rejected          -- no rows silently dropped
sum(monthly_summary_report.txn_count) == rows_validated   -- aggregation didn't drop/duplicate rows
reject_rate = rows_rejected / rows_in
reject_rate <= 0.05                                -- tolerance threshold
```

If all checks pass → writes `SUCCESS` to `recon_status.flag` and a row
to `reconciliation_log`. If any check fails → writes `FAIL` with the
specific check(s) that broke, and the job's exit code is set non-zero.

### Why this job exists as its own step
Autosys can only react to a job's **exit code** — it has no visibility
into row counts by itself. This job's entire purpose is translating a
row-count discrepancy into an exit code Autosys can alarm on
(`condition: success(JOB_RECON_SRC_TGT)` gates the "report ready"
notification job downstream).

## Failure routing
`RECON_SRC_TGT` failure does **not** re-trigger the earlier jobs
automatically — it lands in `JOB_ALERT_ON_FAILURE`, which pages the
on-call data engineer rather than silently retrying (retrying a
reconciliation failure without a human looking at *why* rows didn't
balance would risk publishing a wrong report on the second attempt).
