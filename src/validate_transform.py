"""
validate_transform.py  —  equivalent of DataStage job VAL_TXN_QUALITY
(see datastage/job_design/02_VAL_TXN_QUALITY.md)

Joins staged transactions against the staged account reference
(the Lookup stage) and applies the ordered business-rule checks from
TFM_BUSINESS_RULES, splitting output into a validated stream and a
rejects stream with a reason code — same two-output-link pattern as
the real job's constrained Transformer links.
"""
import csv
import logging
import os

logger = logging.getLogger("VAL_TXN_QUALITY")

VALID_CURRENCIES = {"USD"}
CREDIT_TYPES = {"DEPOSIT", "INTEREST"}


def _load_accounts(path):
    accounts = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            accounts[row["account_id"]] = row
    return accounts


def _evaluate(row, accounts):
    """Mirrors TFM_BUSINESS_RULES' ordered rule evaluation. Returns reject_reason or None."""
    acct = accounts.get(row["account_id"])
    if acct is None:
        return "ORPHAN_ACCOUNT", None
    if row["amount"] in (None, ""):
        return "NULL_AMOUNT", acct
    if row["currency"] not in VALID_CURRENCIES:
        return "INVALID_CURRENCY", acct
    try:
        amount = float(row["amount"])
    except ValueError:
        return "NULL_AMOUNT", acct
    if row["transaction_type"] in CREDIT_TYPES and amount < 0:
        return "NEGATIVE_CREDIT_AMOUNT", acct
    if acct.get("account_status") == "CLOSED":
        return "TXN_ON_CLOSED_ACCOUNT", acct
    return None, acct


def run(staged_dir, validated_dir):
    os.makedirs(validated_dir, exist_ok=True)
    accounts = _load_accounts(os.path.join(staged_dir, "acct_staged.csv"))
    logger.info("LKP_ACCT: loaded %d reference accounts", len(accounts))

    validated_path = os.path.join(validated_dir, "txn_validated.csv")
    rejects_path = os.path.join(validated_dir, "txn_rejects.csv")

    rows_in = rows_validated = rows_rejected = 0

    with open(os.path.join(staged_dir, "txn_staged.csv"), newline="") as f_in, \
         open(validated_path, "w", newline="") as f_valid, \
         open(rejects_path, "w", newline="") as f_rej:

        reader = csv.DictReader(f_in)
        valid_writer = csv.DictWriter(
            f_valid,
            fieldnames=list(reader.fieldnames) + ["account_type", "region"],
        )
        valid_writer.writeheader()
        rej_writer = csv.DictWriter(
            f_rej,
            fieldnames=["transaction_id", "account_id", "reject_reason", "amount",
                        "transaction_type", "transaction_date"],
        )
        rej_writer.writeheader()

        for row in reader:
            rows_in += 1
            reason, acct = _evaluate(row, accounts)
            if reason is None:
                out = dict(row)
                out["account_type"] = acct["account_type"]
                out["region"] = acct["region"]
                valid_writer.writerow(out)
                rows_validated += 1
            else:
                rej_writer.writerow({
                    "transaction_id": row["transaction_id"],
                    "account_id": row["account_id"],
                    "reject_reason": reason,
                    "amount": row["amount"],
                    "transaction_type": row["transaction_type"],
                    "transaction_date": row["transaction_date"],
                })
                rows_rejected += 1

    logger.info(
        "rows_in=%d rows_validated=%d rows_rejected=%d (%.2f%% reject rate)",
        rows_in, rows_validated, rows_rejected,
        100 * rows_rejected / rows_in if rows_in else 0,
    )
    return {"rows_in": rows_in, "rows_validated": rows_validated, "rows_rejected": rows_rejected}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    here = os.path.dirname(os.path.abspath(__file__))
    stats = run(
        staged_dir=os.path.join(here, "..", "staged"),
        validated_dir=os.path.join(here, "..", "validated"),
    )
    print(stats)
