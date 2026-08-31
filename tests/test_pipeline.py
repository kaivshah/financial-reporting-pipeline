"""
test_pipeline.py

Runs the pipeline against a temp copy of the generated data and
asserts the invariants each DataStage-equivalent job is responsible
for. Run with: pytest tests/test_pipeline.py -v
"""
import csv
import os
import shutil
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import extract           # noqa: E402
import validate_transform  # noqa: E402
import aggregate_report    # noqa: E402
import reconcile            # noqa: E402


@pytest.fixture(scope="module")
def pipeline_run():
    """Runs the full chain once against the repo's generated data
    into an isolated temp directory, and hands back every stage's
    stats plus output paths for assertions."""
    tmp = tempfile.mkdtemp()
    data_dir = os.path.join(ROOT, "data")
    staged_dir = os.path.join(tmp, "staged")
    validated_dir = os.path.join(tmp, "validated")
    report_dir = os.path.join(tmp, "reports")
    control_dir = os.path.join(tmp, "control")

    extract_stats = extract.run(data_dir, staged_dir)
    validation_stats = validate_transform.run(staged_dir, validated_dir)
    report_stats = aggregate_report.run(validated_dir, report_dir)

    yield {
        "extract_stats": extract_stats,
        "validation_stats": validation_stats,
        "report_stats": report_stats,
        "validated_dir": validated_dir,
        "report_dir": report_dir,
        "control_dir": control_dir,
    }
    shutil.rmtree(tmp, ignore_errors=True)


def test_extract_lands_all_source_rows(pipeline_run):
    stats = pipeline_run["extract_stats"]
    assert stats["rows_in_txn"] == 12000
    assert stats["rows_in_acct"] == 400


def test_row_count_conservation(pipeline_run):
    """EXT_TRANSACTIONS_DAILY output rows must equal VAL_TXN_QUALITY's
    validated + rejected — nothing silently dropped in the Lookup/
    Transformer stage, mirroring RECON_SRC_TGT's first check."""
    v = pipeline_run["validation_stats"]
    assert v["rows_in"] == v["rows_validated"] + v["rows_rejected"]


def test_report_row_total_matches_validated_count(pipeline_run):
    """AGG_MONTHLY_REPORT's grouped txn_count must sum back to
    rows_validated — mirrors RECON_SRC_TGT's second check."""
    r = pipeline_run["report_stats"]
    v = pipeline_run["validation_stats"]
    assert r["report_row_count"] == v["rows_validated"]


def test_no_negative_amounts_on_credit_types_in_validated_output(pipeline_run):
    """Business rule NEGATIVE_CREDIT_AMOUNT must have fully filtered
    the validated stream — spot-checks TFM_BUSINESS_RULES actually
    enforced the rule, not just tagged it."""
    with open(os.path.join(pipeline_run["validated_dir"], "txn_validated.csv"), newline="") as f:
        for row in csv.DictReader(f):
            if row["transaction_type"] in ("DEPOSIT", "INTEREST"):
                assert float(row["amount"]) >= 0, f"credit txn with negative amount leaked: {row}"


def test_no_orphan_accounts_in_validated_output(pipeline_run):
    acct_ids = set()
    with open(os.path.join(ROOT, "data", "accounts_reference.csv"), newline="") as f:
        for row in csv.DictReader(f):
            acct_ids.add(row["account_id"])
    with open(os.path.join(pipeline_run["validated_dir"], "txn_validated.csv"), newline="") as f:
        for row in csv.DictReader(f):
            assert row["account_id"] in acct_ids, f"orphan account leaked into validated output: {row}"


def test_reconciliation_flags_out_of_tolerance_reject_rate(pipeline_run):
    """This dataset is seeded with a ~6.4% reject rate against a 5%
    tolerance — the gate is EXPECTED to raise here. A silently
    passing reconciliation on this data would mean the gate is
    broken, not that the pipeline is 'more successful'."""
    with pytest.raises(reconcile.ReconciliationError):
        reconcile.run(
            pipeline_run["validation_stats"],
            pipeline_run["report_stats"],
            pipeline_run["control_dir"],
        )
    flag_path = os.path.join(pipeline_run["control_dir"], "recon_status.flag")
    assert open(flag_path).read().strip() == "FAIL"


def test_reconciliation_passes_when_within_tolerance():
    """Sanity check the gate isn't just always-fail: feed it stats
    that are within tolerance and confirm it reports SUCCESS."""
    tmp = tempfile.mkdtemp()
    try:
        result = reconcile.run(
            {"rows_in": 1000, "rows_validated": 980, "rows_rejected": 20},
            {"report_row_count": 980},
            tmp,
        )
        assert result["status"] == "SUCCESS"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
