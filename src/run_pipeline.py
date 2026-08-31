"""
run_pipeline.py

Local orchestrator that chains the four stages in exactly the order and
dependency structure that BOX_FIN_MONTHLY_REPORTING enforces in Autosys
(see autosys/jil/*.jil):

    JOB_EXT_TRANSACTIONS_DAILY
        -> success -> JOB_VAL_TXN_QUALITY
            -> success -> JOB_AGG_MONTHLY_REPORT
                -> success -> JOB_RECON_SRC_TGT
                    -> failure -> JOB_ALERT_ON_FAILURE

Each stage's exit behavior mirrors an Autosys job's exit code: a
non-zero exit (a raised exception here) stops the chain and would
trigger JOB_ALERT_ON_FAILURE in the real box job instead of the
next dependent job.

Usage:
    python src/run_pipeline.py
"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract
import validate_transform
import aggregate_report
import reconcile

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("BOX_FIN_MONTHLY_REPORTING")

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA_DIR = os.path.join(ROOT, "data")
STAGED_DIR = os.path.join(ROOT, "staged")
VALIDATED_DIR = os.path.join(ROOT, "validated")
REPORT_DIR = os.path.join(ROOT, "reports")
CONTROL_DIR = os.path.join(ROOT, "control")


def main():
    logger.info("=== BOX_FIN_MONTHLY_REPORTING run starting ===")

    logger.info("--> JOB_EXT_TRANSACTIONS_DAILY")
    extract_stats = extract.run(DATA_DIR, STAGED_DIR)

    logger.info("--> JOB_VAL_TXN_QUALITY  (condition: success(JOB_EXT_TRANSACTIONS_DAILY))")
    validation_stats = validate_transform.run(STAGED_DIR, VALIDATED_DIR)

    logger.info("--> JOB_AGG_MONTHLY_REPORT  (condition: success(JOB_VAL_TXN_QUALITY))")
    report_stats = aggregate_report.run(VALIDATED_DIR, REPORT_DIR)

    logger.info("--> JOB_RECON_SRC_TGT  (condition: success(JOB_AGG_MONTHLY_REPORT))")
    try:
        recon_result = reconcile.run(validation_stats, report_stats, CONTROL_DIR)
    except reconcile.ReconciliationError as e:
        logger.error("--> JOB_ALERT_ON_FAILURE  (condition: failure(JOB_RECON_SRC_TGT))")
        logger.error("ALERT: reconciliation failed — %s", e)
        logger.error("=== BOX_FIN_MONTHLY_REPORTING run FAILED ===")
        sys.exit(1)

    logger.info(
        "=== BOX_FIN_MONTHLY_REPORTING run SUCCESS === "
        "(extract: txn=%d acct=%d | validated: %d | rejected: %d | report rows: %d | recon: %s)",
        extract_stats["rows_in_txn"], extract_stats["rows_in_acct"],
        validation_stats["rows_validated"], validation_stats["rows_rejected"],
        report_stats["report_row_count"], recon_result["status"],
    )


if __name__ == "__main__":
    main()
