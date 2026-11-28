# 08 · Schema drift and data contracts

> **Goal:** detect when the source changes its layout, instead of letting the pipeline absorb the change silently.
>
> **Tests:** `tests/test_10_schema_drift.py` · **Contract:** `contracts/claims_feed_v1.json` · **Defect:** D07

## What schema drift is

The source changes the structure of its data without telling you: a column is added, removed, renamed, re-ordered, or changes type or format (`MM/DD/YYYY` becomes `YYYY-MM-DD`). Pipelines that are not checking can:

- **crash** (the lucky case: someone notices),
- **load NULLs** into a column that no longer exists in the file,
- **shift values** into the wrong columns, when the reader uses column *positions*,
- **ignore** a new column that the business needed.

The guide lists it under Transformation: *schema change in the source detected, not silently ignored*.

## A data contract

A **data contract** is the agreed description of a feed: columns, order, types, rules. This repo keeps it in `contracts/claims_feed_v1.json`:

```json
{"name": "claim_id",    "type": "string", "required": true, "rule": "unique within a file; C + 9 digits"},
{"name": "service_date", "type": "date",  "required": true, "rule": "MM/DD/YYYY; not after the load date"},
{"name": "paid_amount", "type": "decimal(12,2)", "required": true, "rule": "0 or more, at most 2 decimals"}
```

The clean pipeline checks every file's header against it before loading (`warehouse.check_contract()`):

| Result | Meaning | What the pipeline does |
|---|---|---|
| `OK` | header = contract exactly | load |
| `DRIFT` | all required columns present, but re-ordered or extra columns | load by column **name**, record `DRIFT` in `load_audit` so a test or alarm flags it |
| `QUARANTINED` | a required column is missing | load nothing, record it; completeness tests then fail loudly |

## What D07 does

On night 4 the client swaps `place_of_service` and `paid_amount` and adds `claim_status` at the end. With D07 on, the contract check is switched off **and** the ETL reads columns by position:

```python
# pipeline/etl.py (D07): assume the columns are always in contract order
yield n, dict(zip(expected_columns, row))
```

So `paid_amount` receives the place-of-service code (`11`, `23`...) and `place_of_service` receives the amount. Real result for night 4 on the ETL path with only D07 on: **received 2,106, loaded 0, rejected 2,106**, almost all as `UNKNOWN_POS`. No error, no alert: the job "succeeded" and loaded nothing.

The ELT path reads the CSV header **by name** (`read_csv(..., header=true)`), so the same file loads correctly. In our matrix, D07 broke 12 tests on ETL but only the 2 schema tests on ELT. Both paths still *should* flag it: a new column might carry meaning the business needs (here, `claim_status = FINAL`).

## The tests

| Test | Rule | Fails with D07 on |
|---|---|---|
| `test_every_source_file_matches_the_feed_contract` | each file header = contract columns, in order | both paths |
| `test_the_pipeline_checked_and_accepted_every_file_schema` | every row in `load_audit` has `schema_status = 'OK'` | both paths |
| `test_warehouse_columns_and_types_match_the_model` | `information_schema.columns` for `fact_claims`, `dim_member`, `stg_claims` = the expected model | no (the warehouse did not change) |

Real failure message:

```text
contract columns ['claim_id', 'member_id', 'provider_id', 'service_date', 'place_of_service', 'paid_amount',
'received_at', 'updated_at'], but these files differ: {'2026-11-04': ['claim_id', 'member_id', 'provider_id',
'service_date', 'paid_amount', 'place_of_service', 'received_at', 'updated_at', 'claim_status']}
```

The third test protects the other direction: someone changes the warehouse model (for example `paid_amount` from `DECIMAL(12,2)` to `DOUBLE`) and every downstream report is affected.

## On AWS

- A **Glue crawler** infers the schema of files in S3 and writes it to the **Glue Data Catalog**. If a crawler run changes a table's schema (new column, changed type), that is drift you can detect: compare catalog versions, or set the crawler's schema change policy to log rather than update.
- **Glue Data Quality** has a `ColumnCount` rule and a `SchemaMatch` rule (compare with a reference dataset); you can also compare the DynamicFrame schema with the contract inside the job.
- **Redshift `COPY`** from CSV maps fields to table columns by position (or to the column list you give), which is exactly the D07 trap. With `FORMAT AS JSON 'auto'` it maps by field name.

## Exercise

Change the generator so that night 5 *renames* `paid_amount` to `paid_amt` (in `DRIFT_COLUMNS` in `pipeline/generate_data.py`, applied when `i == 4`). Without D07, what does the clean pipeline do with that file, and which tests fail?

<details><summary>Answers</summary>

The clean contract check sees that the required column `paid_amount` is missing and marks the file `QUARANTINED`. We tried it: the run printed `2026-11-05  schema=QUARANTINED received= 2100  loaded= 0  rejected= 0`. The schema tests then fail (header and audit status), the completeness tests fail because 2,100 received rows are neither loaded nor rejected, and the watermark stays on 4 November so the file is retried next time. That is the desired behaviour: loud, with a clear reason, instead of loading 2,100 claims with no amount.

</details>

**Previous:** [07 · Idempotency](07-idempotency.md) · **Next:** [09 · Report reconciliation and performance](09-report-and-performance.md)
