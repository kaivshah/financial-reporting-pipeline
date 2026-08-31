# DataStage Parallel Job: VAL_TXN_QUALITY

**Project:** PROJECT_FIN_RPT
**Job type:** Parallel
**Purpose:** Referential and business-rule validation of staged
transactions against the account reference Data Set. Splits input into
a clean pass-through stream and a rejects stream with a reason code —
the data-quality gate before anything reaches the reporting aggregation.

## Stage flow

```
[Data Set: DS_TXN_STAGED] --\
                              [Lookup: LKP_ACCT] --> [Transformer: TFM_BUSINESS_RULES] --+--> [Data Set: DS_TXN_VALIDATED]
[Data Set: DS_ACCT_STAGED] -/                                                            \--> [Seq File: REJ_TXN_QUALITY]
```

### Lookup: LKP_ACCT
- Lookup key: `account_id`
- Lookup failure action: **Continue** (do not drop the row — tag it
  instead) so an orphan `account_id` becomes a *visible* reject with a
  reason, not a silent drop. This is the #1 real-world source of
  reconciliation breaks in a reporting pipeline, so it has to be
  traceable.
- Reference: `DS_ACCT_STAGED`, in-memory (fits comfortably at this
  volume; a production-scale version would use Sparse Lookup against
  the reference DB instead of a full Data Set load).

### Transformer: TFM_BUSINESS_RULES
Evaluates rules in order and stamps the first one that fires into
`reject_reason` (null = passes all rules):

| Order | Rule | reject_reason |
|---|---|---|
| 1 | `Lookup NOT FOUND` | `ORPHAN_ACCOUNT` |
| 2 | `IsNull(amount)` | `NULL_AMOUNT` |
| 3 | `currency <> "USD"` | `INVALID_CURRENCY` |
| 4 | `transaction_type in ["DEPOSIT","INTEREST"] AND amount < 0` | `NEGATIVE_CREDIT_AMOUNT` |
| 5 | `account_status = "CLOSED"` | `TXN_ON_CLOSED_ACCOUNT` |

Two output links off the same Transformer, driven by the constraint on
`reject_reason`:
- **Link 1 (constraint: `IsNull(reject_reason)`)** → `DS_TXN_VALIDATED`
- **Link 2 (constraint: `NOT IsNull(reject_reason)`)** → `REJ_TXN_QUALITY`

### Data Set: DS_TXN_VALIDATED
Clean, enriched (joined with `account_type`/`region`) transactions —
the only input the aggregation job is allowed to read from.

### Seq File: REJ_TXN_QUALITY
`transaction_id, account_id, reject_reason, amount, transaction_type,
transaction_date` — lands as a CSV for the reconciliation job and for
manual review/re-submission by the source system owner.

## Row-count contract
Job writes `rows_in`, `rows_validated`, `rows_rejected` to a control
table (`etl_control.job_run_stats`) via an Output stage at the end of
each branch — this is what `RECON_SRC_TGT` reads to confirm
`rows_validated + rows_rejected = rows_in` before it's willing to
certify the run.
