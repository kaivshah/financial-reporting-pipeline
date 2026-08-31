"""
generate_synthetic_data.py

Generates synthetic banking data to stand in for a real core-banking
extract feed. Produces two files that mirror what a real DataStage
EXT_TRANSACTIONS_DAILY job would receive from an upstream mainframe/
core-banking system:

    accounts_reference.csv   - dimension/reference feed (Lookup source)
    transactions_raw.csv     - daily transaction feed (main source)

Deliberately injects a small percentage of "dirty" records (nulls,
orphan account_ids, negative amounts on deposit-type transactions,
bad currency codes) so the downstream DataStage-equivalent validation
job (VAL_TXN_QUALITY) has real rejects to catch and report on.
"""
import csv
import random
import uuid
from datetime import date, timedelta

random.seed(42)

REGIONS = ["NE", "SE", "MW", "SW", "WEST"]
ACCOUNT_TYPES = ["CHECKING", "SAVINGS", "MONEY_MARKET", "CD"]
TXN_TYPES = ["DEPOSIT", "WITHDRAWAL", "TRANSFER", "FEE", "INTEREST"]
CHANNELS = ["BRANCH", "ONLINE", "ATM", "WIRE", "ACH"]
VALID_CURRENCIES = ["USD"]
BAD_CURRENCIES = ["US", "usd", ""]
STATUSES = ["COMPLETED", "PENDING", "REVERSED"]

N_ACCOUNTS = 400
N_TRANSACTIONS = 12000
REPORT_MONTH = date(2026, 7, 1)  # July 2026 reporting period
DAYS_IN_MONTH = 31


def gen_accounts_reference(path):
    rows = []
    for i in range(N_ACCOUNTS):
        account_id = f"ACC{100000 + i}"
        rows.append({
            "account_id": account_id,
            "customer_id": f"CUST{20000 + (i % 350)}",
            "account_type": random.choice(ACCOUNT_TYPES),
            "region": random.choice(REGIONS),
            "open_date": (date(2018, 1, 1) + timedelta(days=random.randint(0, 2800))).isoformat(),
            "account_status": random.choices(["ACTIVE", "CLOSED", "DORMANT"], weights=[0.9, 0.05, 0.05])[0],
        })
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return [r["account_id"] for r in rows]


def gen_transactions_raw(path, valid_account_ids):
    rows = []
    for _ in range(N_TRANSACTIONS):
        txn_id = str(uuid.uuid4())
        day_offset = random.randint(0, DAYS_IN_MONTH - 1)
        txn_date = (REPORT_MONTH + timedelta(days=day_offset)).isoformat()
        txn_type = random.choice(TXN_TYPES)

        # ~2% orphan account_id (fails the Lookup stage / referential check)
        if random.random() < 0.02:
            account_id = f"ACC{900000 + random.randint(0, 50)}"
        else:
            account_id = random.choice(valid_account_ids)

        amount = round(random.uniform(5, 15000), 2)
        if txn_type == "WITHDRAWAL":
            amount = -amount

        # ~1.5% negative amount on a DEPOSIT/INTEREST (business-rule violation)
        if txn_type in ("DEPOSIT", "INTEREST") and random.random() < 0.015:
            amount = -abs(amount)

        # ~1% null amount
        amount_val = "" if random.random() < 0.01 else amount

        # ~1% bad currency code
        currency = random.choice(BAD_CURRENCIES) if random.random() < 0.01 else "USD"

        rows.append({
            "transaction_id": txn_id,
            "account_id": account_id,
            "transaction_date": txn_date,
            "amount": amount_val,
            "currency": currency,
            "transaction_type": txn_type,
            "channel": random.choice(CHANNELS),
            "status": random.choices(STATUSES, weights=[0.93, 0.04, 0.03])[0],
        })

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    acct_ids = gen_accounts_reference(os.path.join(here, "accounts_reference.csv"))
    n = gen_transactions_raw(os.path.join(here, "transactions_raw.csv"), acct_ids)
    print(f"Generated {N_ACCOUNTS} reference accounts and {n} raw transactions for {REPORT_MONTH.isoformat()[:7]}")
