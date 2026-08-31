# DataStage Parallel Job: EXT_TRANSACTIONS_DAILY

**Project:** PROJECT_FIN_RPT
**Job type:** Parallel
**Purpose:** Land the daily raw transaction feed and the account reference
feed into staged Data Sets, with basic type conversion and a processing
timestamp — the entry point of the monthly reporting pipeline.

## Stage flow

```
[Seq File: RAW_TXN_SRC] ---> [Transformer: TFM_STAGE_TXN] ---> [Data Set: DS_TXN_STAGED]
[Seq File: ACCT_REF_SRC] --> [Transformer: TFM_STAGE_ACCT] --> [Data Set: DS_ACCT_STAGED]
```

Two independent extract/stage lanes in one job so both feeds land with a
consistent `processing_date` for the run — the Aggregator job downstream
reads only from the staged Data Sets, never from the raw source files.

## Stage detail

### Seq File: RAW_TXN_SRC
- File: `transactions_raw.csv`
- First Line is Column Names: Yes
- Read Method: Specific File(s)
- Reject mode: Continue (malformed rows routed to `REJ_TXN_PARSE`, not fatal)

### Transformer: TFM_STAGE_TXN
| Output column | Derivation |
|---|---|
| transaction_id | `Trim(RAW_TXN_SRC.transaction_id)` |
| account_id | `Trim(RAW_TXN_SRC.account_id)` |
| transaction_date | `StringToDate(RAW_TXN_SRC.transaction_date,"%yyyy-%mm-%dd")` |
| amount | `IsNull(RAW_TXN_SRC.amount) ? DecimalToDecimal(0,18,2) SetNull : DecimalToDecimal(RAW_TXN_SRC.amount,18,2)` — nulls are *passed through as null*, not defaulted to 0, so VAL_TXN_QUALITY can flag them explicitly |
| currency | `Upcase(Trim(RAW_TXN_SRC.currency))` |
| transaction_type | `RAW_TXN_SRC.transaction_type` |
| channel | `RAW_TXN_SRC.channel` |
| status | `RAW_TXN_SRC.status` |
| processing_date | `DSJobStartTimestamp` (system variable — Autosys run date propagates here) |

Partitioning: **Hash on account_id** — keeps all of one account's
transactions on the same partition/node so later account-level joins and
aggregations don't require a repartition.

### Data Set: DS_TXN_STAGED
Persistent parallel Data Set (`.ds`), partitioned/sorted on `account_id`.
This is what VAL_TXN_QUALITY reads — DataStage Data Sets preserve
partitioning between jobs, which is why the box job downstream doesn't
need to re-hash on account_id.

### Seq File: ACCT_REF_SRC → Transformer: TFM_STAGE_ACCT → Data Set: DS_ACCT_STAGED
Same pattern for `accounts_reference.csv`: trim/type-convert, partition
Hash on `account_id` (matching the transaction lane so the Lookup in the
next job is co-located and needs no repartition).

## Job parameters
| Parameter | Example value | Set by |
|---|---|---|
| `#SRC_DIR#` | `/data/inbound/fin_rpt/` | Autosys job (`-param`) |
| `#RUN_DATE#` | `2026-07-31` | Autosys job (`-param`), drives the file-watcher pattern upstream |

## Failure behavior
Job aborts if `RAW_TXN_SRC` or `ACCT_REF_SRC` is missing or has 0 rows
(warning-count threshold set to abort at row count 0). This is what
Autosys's `alarm_if_fail: 1` on `JOB_EXT_TRANSACTIONS_DAILY` catches.
