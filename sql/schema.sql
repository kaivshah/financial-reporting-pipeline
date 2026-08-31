-- ============================================================
-- schema.sql
-- Control-table and reporting-warehouse schema referenced by
-- the DataStage job designs (VAL_TXN_QUALITY writes to
-- etl_control.job_run_stats; RECON_SRC_TGT writes to
-- etl_control.reconciliation_log).
--
-- In this repo the Python equivalents write CSV instead of
-- these tables (see src/reconcile.py) so the pipeline can run
-- without a database dependency; this schema is what a real
-- DataStage deployment would target via ODBC/DB2 Connector
-- stages.
-- ============================================================

CREATE SCHEMA IF NOT EXISTS etl_control;
CREATE SCHEMA IF NOT EXISTS fin_rpt;

-- -------------------------------------------------------------
-- Control tables
-- -------------------------------------------------------------

CREATE TABLE etl_control.job_run_stats (
    run_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_name          VARCHAR(64)   NOT NULL,
    run_date          DATE          NOT NULL,
    rows_in           INTEGER       NOT NULL,
    rows_validated    INTEGER,
    rows_rejected     INTEGER,
    started_at        TIMESTAMP     NOT NULL,
    completed_at      TIMESTAMP,
    UNIQUE (job_name, run_date)
);

CREATE TABLE etl_control.reconciliation_log (
    recon_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_date          DATE          NOT NULL,
    status            VARCHAR(10)   NOT NULL CHECK (status IN ('SUCCESS', 'FAIL')),
    rows_in           INTEGER       NOT NULL,
    rows_validated    INTEGER       NOT NULL,
    rows_rejected     INTEGER       NOT NULL,
    reject_rate_pct   NUMERIC(6,3),
    report_row_total  INTEGER,
    failed_checks     VARCHAR(500),
    logged_at         TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- Reporting warehouse tables
-- -------------------------------------------------------------

CREATE TABLE fin_rpt.dim_account (
    account_id        VARCHAR(20)   PRIMARY KEY,
    customer_id       VARCHAR(20)   NOT NULL,
    account_type      VARCHAR(20)   NOT NULL,
    region            VARCHAR(10)   NOT NULL,
    open_date         DATE          NOT NULL,
    account_status    VARCHAR(10)   NOT NULL
);

CREATE TABLE fin_rpt.fact_transaction (
    transaction_id    VARCHAR(40)   PRIMARY KEY,
    account_id        VARCHAR(20)   NOT NULL REFERENCES fin_rpt.dim_account(account_id),
    transaction_date  DATE          NOT NULL,
    amount            NUMERIC(18,2) NOT NULL,
    currency          VARCHAR(3)    NOT NULL,
    transaction_type  VARCHAR(20)   NOT NULL,
    channel           VARCHAR(10)   NOT NULL,
    status             VARCHAR(15)  NOT NULL,
    processing_date    DATE         NOT NULL
);

CREATE TABLE fin_rpt.monthly_summary_report (
    report_period     CHAR(7)       NOT NULL,  -- 'YYYY-MM'
    region            VARCHAR(10)   NOT NULL,
    account_type      VARCHAR(20)   NOT NULL,
    transaction_type  VARCHAR(20)   NOT NULL,
    txn_count         INTEGER       NOT NULL,
    total_amount      NUMERIC(18,2) NOT NULL,
    avg_amount        NUMERIC(18,2) NOT NULL,
    min_amount        NUMERIC(18,2) NOT NULL,
    max_amount        NUMERIC(18,2) NOT NULL,
    generated_at      TIMESTAMP     NOT NULL,
    PRIMARY KEY (report_period, region, account_type, transaction_type)
);

CREATE INDEX idx_fact_txn_account ON fin_rpt.fact_transaction (account_id);
CREATE INDEX idx_fact_txn_date ON fin_rpt.fact_transaction (transaction_date);
