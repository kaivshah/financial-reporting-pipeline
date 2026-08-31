"""
aggregate_report.py  —  equivalent of DataStage job AGG_MONTHLY_REPORT
(see datastage/job_design/03_AGG_MONTHLY_REPORT.md)

Groups validated transactions by region / account_type / transaction_type
/ report month (matching AGG_REGION_TYPE's grouping keys) and writes the
final monthly summary report.
"""
import csv
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone

logger = logging.getLogger("AGG_MONTHLY_REPORT")


def run(validated_dir, report_dir):
    os.makedirs(report_dir, exist_ok=True)
    groups = defaultdict(lambda: {"count": 0, "total": 0.0, "min": None, "max": None})

    with open(os.path.join(validated_dir, "txn_validated.csv"), newline="") as f:
        for row in csv.DictReader(f):
            year_month = row["transaction_date"][:7]
            key = (row["region"], row["account_type"], row["transaction_type"], year_month)
            amount = float(row["amount"])
            g = groups[key]
            g["count"] += 1
            g["total"] += amount
            g["min"] = amount if g["min"] is None else min(g["min"], amount)
            g["max"] = amount if g["max"] is None else max(g["max"], amount)

    report_path = os.path.join(report_dir, "monthly_summary_report.csv")
    with open(report_path, "w", newline="") as f_out:
        fieldnames = ["report_period", "region", "account_type", "transaction_type",
                      "txn_count", "total_amount", "avg_amount", "min_amount",
                      "max_amount", "generated_timestamp"]
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()
        total_report_count = 0
        gen_ts = datetime.now(timezone.utc).isoformat()
        for (region, acct_type, txn_type, year_month), g in sorted(groups.items()):
            writer.writerow({
                "report_period": year_month,
                "region": region,
                "account_type": acct_type,
                "transaction_type": txn_type,
                "txn_count": g["count"],
                "total_amount": round(g["total"], 2),
                "avg_amount": round(g["total"] / g["count"], 2),
                "min_amount": round(g["min"], 2),
                "max_amount": round(g["max"], 2),
                "generated_timestamp": gen_ts,
            })
            total_report_count += g["count"]

    logger.info("monthly_summary_report.csv: %d rows across %d groups", total_report_count, len(groups))
    return {"report_row_count": total_report_count, "group_count": len(groups)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    here = os.path.dirname(os.path.abspath(__file__))
    stats = run(
        validated_dir=os.path.join(here, "..", "validated"),
        report_dir=os.path.join(here, "..", "reports"),
    )
    print(stats)
