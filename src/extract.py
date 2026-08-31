"""
extract.py  —  equivalent of DataStage job EXT_TRANSACTIONS_DAILY
(see datastage/job_design/01_EXT_TRANSACTIONS_DAILY.md)

Reads the two raw source feeds, applies the same type conversion /
trim / null-handling rules as TFM_STAGE_TXN and TFM_STAGE_ACCT, and
"stages" them (writes cleaned intermediate files standing in for
DataStage Data Sets).
"""
import csv
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger("EXT_TRANSACTIONS_DAILY")


def _clean_str(v):
    return v.strip() if v is not None else v


def stage_accounts(src_path, out_path):
    with open(src_path, newline="") as f_in, open(out_path, "w", newline="") as f_out:
        reader = csv.DictReader(f_in)
        fieldnames = list(reader.fieldnames) + ["processing_date"]
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()
        n = 0
        for row in reader:
            row = {k: _clean_str(v) for k, v in row.items()}
            row["processing_date"] = datetime.now(timezone.utc).date().isoformat()
            writer.writerow(row)
            n += 1
    logger.info("DS_ACCT_STAGED: %d rows staged from %s", n, os.path.basename(src_path))
    return n


def stage_transactions(src_path, out_path):
    with open(src_path, newline="") as f_in, open(out_path, "w", newline="") as f_out:
        reader = csv.DictReader(f_in)
        fieldnames = list(reader.fieldnames) + ["processing_date"]
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()
        n = 0
        for row in reader:
            row["transaction_id"] = _clean_str(row["transaction_id"])
            row["account_id"] = _clean_str(row["account_id"])
            row["currency"] = _clean_str(row["currency"]).upper() if row["currency"] else row["currency"]
            # amount: pass nulls through as empty string (explicit null),
            # never default to 0 — mirrors TFM_STAGE_TXN's derivation
            row["amount"] = _clean_str(row["amount"])
            row["processing_date"] = datetime.now(timezone.utc).date().isoformat()
            writer.writerow(row)
            n += 1
    logger.info("DS_TXN_STAGED: %d rows staged from %s", n, os.path.basename(src_path))
    return n


def run(data_dir, staged_dir):
    os.makedirs(staged_dir, exist_ok=True)
    acct_rows = stage_accounts(
        os.path.join(data_dir, "accounts_reference.csv"),
        os.path.join(staged_dir, "acct_staged.csv"),
    )
    txn_rows = stage_transactions(
        os.path.join(data_dir, "transactions_raw.csv"),
        os.path.join(staged_dir, "txn_staged.csv"),
    )
    if txn_rows == 0 or acct_rows == 0:
        raise RuntimeError("EXT_TRANSACTIONS_DAILY: zero-row source feed — aborting per job design")
    return {"rows_in_txn": txn_rows, "rows_in_acct": acct_rows}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    here = os.path.dirname(os.path.abspath(__file__))
    stats = run(
        data_dir=os.path.join(here, "..", "data"),
        staged_dir=os.path.join(here, "..", "staged"),
    )
    print(stats)
