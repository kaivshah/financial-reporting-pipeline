"""
reconcile.py  —  equivalent of DataStage job RECON_SRC_TGT
(see datastage/job_design/04_RECON_SRC_TGT.md)

Confirms row counts balance end to end and writes a SUCCESS/FAIL flag
that the orchestrator (standing in for Autosys's exit-code check)
reacts to. Raises on failure so the pipeline runner can route to the
failure/alert path instead of continuing.
"""
import csv
import logging
import os

logger = logging.getLogger("RECON_SRC_TGT")

REJECT_RATE_TOLERANCE = 0.05


class ReconciliationError(Exception):
    pass


def run(validation_stats, report_stats, control_dir):
    os.makedirs(control_dir, exist_ok=True)
    rows_in = validation_stats["rows_in"]
    rows_validated = validation_stats["rows_validated"]
    rows_rejected = validation_stats["rows_rejected"]
    report_row_total = report_stats["report_row_count"]

    checks = {
        "rows_in == rows_validated + rows_rejected":
            rows_in == rows_validated + rows_rejected,
        "sum(report.txn_count) == rows_validated":
            report_row_total == rows_validated,
        f"reject_rate <= {REJECT_RATE_TOLERANCE:.0%}":
            (rows_rejected / rows_in if rows_in else 1.0) <= REJECT_RATE_TOLERANCE,
    }

    failed = [name for name, passed in checks.items() if not passed]
    status = "SUCCESS" if not failed else "FAIL"

    flag_path = os.path.join(control_dir, "recon_status.flag")
    log_path = os.path.join(control_dir, "reconciliation_log.csv")

    with open(flag_path, "w") as f:
        f.write(status + "\n")

    write_header = not os.path.exists(log_path)
    with open(log_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "status", "rows_in", "rows_validated", "rows_rejected",
            "reject_rate_pct", "report_row_total", "failed_checks",
        ])
        if write_header:
            writer.writeheader()
        writer.writerow({
            "status": status,
            "rows_in": rows_in,
            "rows_validated": rows_validated,
            "rows_rejected": rows_rejected,
            "reject_rate_pct": round(100 * rows_rejected / rows_in, 3) if rows_in else None,
            "report_row_total": report_row_total,
            "failed_checks": "; ".join(failed) if failed else "",
        })

    if failed:
        logger.error("RECONCILIATION FAILED: %s", "; ".join(failed))
        raise ReconciliationError("; ".join(failed))

    logger.info("RECONCILIATION PASSED — rows_in=%d rows_validated=%d rows_rejected=%d (%.2f%%)",
                rows_in, rows_validated, rows_rejected, 100 * rows_rejected / rows_in)
    return {"status": status, "failed_checks": failed}


if __name__ == "__main__":
    # standalone smoke-test path — normally called by run_pipeline.py with real stats
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    print("reconcile.py is invoked by run_pipeline.py with live job stats; no standalone mode.")
