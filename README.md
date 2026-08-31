# Finance Monthly Reporting Pipeline

A month-end financial reporting pipeline modeled on real banking ETL
architecture: **IBM InfoSphere DataStage 11.x** for transformation and
data quality, **Autosys** for batch orchestration and scheduling.

## Why this project exists

DataStage and Autosys are commercial, license-gated enterprise tools —
not something you can `pip install` for a portfolio project. This repo
takes the approach of **designing the pipeline the way you would in a
real DataStage/Autosys shop**, and backing that design with a runnable
Python implementation that enforces the exact same stage logic, so the
pipeline's behavior — including its failure modes — can actually be
demonstrated and tested, not just described.

| Layer | What it is | Where |
|---|---|---|
| **Job design** | DataStage parallel job specs: stages, links, partitioning, derivations, error handling — written the way you'd design a job before building it in the Designer canvas | [`datastage/job_design/`](datastage/job_design/) |
| **Orchestration** | Real Autosys JIL: box job, child jobs, `condition:` dependency chains, a holiday-aware `run_calendar`, failure alerting | [`autosys/`](autosys/) |
| **Runnable pipeline** | Python that implements the DataStage stage logic 1:1, so it actually executes against real (synthetic) data | [`src/`](src/) |
| **Target schema** | The warehouse/control tables a real deployment would write to via DB2/ODBC Connector stages | [`sql/schema.sql`](sql/schema.sql) |
| **Tests** | Validates the pipeline's row-count invariants and business rules, including that the reconciliation gate correctly *fails* on bad data | [`tests/`](tests/) |

## Architecture

```
                     BOX_FIN_MONTHLY_REPORTING  (Autosys box job, run_calendar: bank_business_days)

  JOB_EXT_TRANSACTIONS_DAILY  ──success──▶  JOB_VAL_TXN_QUALITY  ──success──▶  JOB_AGG_MONTHLY_REPORT  ──success──▶  JOB_RECON_SRC_TGT
  (DataStage: EXT_..._DAILY)                (DataStage: VAL_TXN_QUALITY)      (DataStage: AGG_..._REPORT,          (DataStage: RECON_SRC_TGT)
                                                                                run_calendar: bank_month_end)
        │                                          │                                                                      │
        ▼                                          ▼                                                                      ▼ failure
  DS_TXN_STAGED, DS_ACCT_STAGED            DS_TXN_VALIDATED,                                                    JOB_ALERT_ON_FAILURE
                                            REJ_TXN_QUALITY                                                     (pages on-call, no auto-retry)
```

Each Autosys job maps to one DataStage job. Full stage-by-stage design
for each is documented in `datastage/job_design/`:

1. **[EXT_TRANSACTIONS_DAILY](datastage/job_design/01_EXT_TRANSACTIONS_DAILY.md)** — lands raw transaction + account reference feeds into staged Data Sets, hash-partitioned on `account_id`.
2. **[VAL_TXN_QUALITY](datastage/job_design/02_VAL_TXN_QUALITY.md)** — Lookup against the account reference + 5 ordered business rules, split into validated / rejected streams with reason codes.
3. **[AGG_MONTHLY_REPORT](datastage/job_design/03_AGG_MONTHLY_REPORT.md)** — Aggregator groups by region/account type/transaction type/month, produces the summary report.
4. **[RECON_SRC_TGT](datastage/job_design/04_RECON_SRC_TGT.md)** — the gate: confirms no rows were silently dropped or duplicated end-to-end, and that the reject rate is within tolerance, before the box job is allowed to succeed.

## Running it

```bash
pip install -r requirements.txt

# 1. Generate synthetic source data (raw transaction feed + account reference)
python data/generate_synthetic_data.py

# 2. Run the full pipeline (mirrors the Autosys box job's dependency chain)
python src/run_pipeline.py

# 3. Run the test suite
pytest tests/test_pipeline.py -v
```

## What a real run looks like — including the failure path

The seeded dataset (`data/generate_synthetic_data.py`) deliberately
injects ~6% dirty data: orphan account IDs, transactions posted to
closed accounts, null amounts, negative amounts on credit-type
transactions, and invalid currency codes. Running the pipeline against
it produces:

```
rows_in=12000  rows_validated=11232  rows_rejected=768  (6.40% reject rate)
monthly_summary_report.csv: 11232 rows across 100 groups
RECONCILIATION FAILED: reject_rate <= 5%
ALERT: reconciliation failed — reject_rate <= 5%
=== BOX_FIN_MONTHLY_REPORTING run FAILED ===
```

**This is the intended outcome, not a bug.** Every row is accounted
for (12000 = 11232 validated + 768 rejected, and the report sums back
to exactly 11232 — no rows silently lost or duplicated), but the
reject *rate* breached the 5% tolerance, driven mostly by transactions
posted to closed accounts and a batch of orphaned account IDs. A
reconciliation gate that always passes isn't worth building — this one
correctly routes to `JOB_ALERT_ON_FAILURE` instead of publishing a
report built on a meaningful chunk of bad data. `tests/test_pipeline.py`
asserts this failure explicitly (`test_reconciliation_flags_out_of_tolerance_reject_rate`),
alongside a separate test confirming the gate reports `SUCCESS` when
fed stats that are within tolerance.

## Design notes / what transfers to a real DataStage + Autosys environment

- **Partitioning strategy** (Hash on `account_id`, consistent across
  the extract and validation jobs) avoids an unnecessary repartition
  between jobs — this is real DataStage performance practice, not
  incidental.
- **The Lookup stage's failure action is `Continue`, not `Drop`** —
  an orphan account is a data-quality event that needs to be visible
  and counted, not silently discarded. This is what makes the
  row-count reconciliation in `RECON_SRC_TGT` possible at all.
- **Autosys only reacts to exit codes**, not row counts — which is
  exactly why `RECON_SRC_TGT` exists as its own DataStage job: it
  translates a row-count discrepancy into a process exit code Autosys
  can alarm on.
- **`JOB_AGG_MONTHLY_REPORT` and `JOB_RECON_SRC_TGT` run on a separate
  `bank_month_end` calendar** from the daily extract/validate jobs —
  a common real-world pattern where staging happens daily but the
  report itself only needs to run once the month closes.
- **The report schema itself (region × account type × transaction
  type) is illustrative.** A real regulatory report has a fixed,
  agency-defined layout supplied by the compliance team — what
  transfers directly here is the pipeline mechanics: validate →
  aggregate → format → reconcile, orchestrated by date-driven Autosys
  dependencies with a calendar-aware, alertable failure path.

## Repo layout

```
finance-reporting-pipeline/
├── data/                      synthetic data generator + generated CSVs
├── datastage/job_design/      DataStage parallel job specs (4 jobs)
├── autosys/
│   ├── jil/                   Autosys JIL: box job + 5 child jobs
│   └── calendar/               run_calendar definitions
├── src/                       Python equivalent of each DataStage job + orchestrator
├── sql/schema.sql             target warehouse + control table DDL
└── tests/                     pytest suite over the pipeline's invariants
```
