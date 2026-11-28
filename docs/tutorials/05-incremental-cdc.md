# 05 · Incremental loads, CDC and late-arriving data

> **Goal:** test a pipeline that loads only what is new each night: the high-water mark, updates (CDC), and records that arrive late.
>
> **Tests:** `tests/test_07_incremental_cdc.py` · **Defect:** D06

## Full load vs incremental load

- **Full load:** every night, empty the target and reload everything. Simple and safe, but slow and expensive at volume.
- **Incremental load:** every night, process only what is new or changed since the last run. Fast, but now the pipeline must remember *where it stopped*, and that memory can be wrong.

## The high-water mark (watermark)

A **high-water mark** is the highest value already processed. The next run processes only data above it. Two common choices:

| Watermark on | Example | Risk |
|---|---|---|
| **Arrival** (partition date, file name, ingestion time) | `hwm_partition = 2026-11-04`, so tonight process `2026-11-05` | A file delivered into an *old* partition is skipped |
| **Business timestamp** (`updated_at` in the data) | `WHERE updated_at > :hwm` | A record whose timestamp is older than the watermark is skipped: **late-arriving data** |

This pipeline keeps both in the `etl_watermark` table:

```sql
SELECT * FROM etl_watermark;
-- pipeline | hwm_partition | hwm_updated_at      | updated_at
-- claims   | 2026-11-05    | 2026-11-06 04:59:29 | (time of the run)
```

The clean pipeline decides *what to process* by `hwm_partition` (arrival). Defect D06 adds a filter on the business timestamp:

```python
# pipeline/etl.py (D06)
if "D06" in defects and updated_at <= hwm:
    continue  # incremental filter on the business timestamp: late rows vanish without a trace
```

```sql
-- pipeline/elt.py (D06), as generated for the night of 4 November
FROM stg_claims WHERE load_date = DATE '2026-11-04' AND updated_at > TIMESTAMP '2026-11-04 04:59:39'
```

On 4 November the client delivers 6 claims that were last updated on 1 November (they were stuck in the client's system). With the D06 filter they are older than the watermark, so they are skipped: not loaded, not rejected, no error. The job reports success.

AWS Glue has a built-in version of this idea, **job bookmarks**, which remember which S3 objects (or which values of a key column, for JDBC sources) a job has already processed. Test them the same way: deliver a late file and check it is picked up.

## CDC: changes, not just new rows

**Change data capture (CDC)** means the source sends inserts *and* updates (and sometimes deletes). In this data, about 3% of each night's rows (60 rows at scale 1) are **adjustments**: a claim from an earlier night sent again with a new `paid_amount` and a newer `updated_at`.

The pipeline applies them with an **upsert** (in Redshift, `MERGE`): if the `claim_id` exists, replace it; if not, insert it. `pipeline/warehouse.py`, `merge_facts()`:

```sql
DELETE FROM fact_claims WHERE claim_id IN (SELECT claim_id FROM batch_accepted);
INSERT INTO fact_claims SELECT ... FROM batch_accepted;   -- keeps the original claim_key
```

Things to test for CDC:

1. An update replaces the old version; it does not add a second row (uniqueness, `test_03`).
2. The fact holds the **latest** version: amount, `updated_at` and `load_date` of the newest row (`test_adjusted_claims_hold_the_latest_version`).
3. An *older* version arriving after a newer one must not overwrite it. This data has no such case; it is a good extra test to write (see the exercise).
4. Deletes, if the source sends them: soft delete (a flag) or hard delete, as the spec says.

## The tests

| Test | Rule |
|---|---|
| `test_watermark_points_to_the_last_processed_partition` | after 5 nights, `hwm_partition = 2026-11-05`, exactly one watermark row |
| `test_adjusted_claims_hold_the_latest_version` | every adjusted claim has the newest amount, `updated_at` and `load_date` |
| `test_late_arriving_claims_are_loaded` | every claim last updated more than a day before its file arrived is in the fact |
| `test_a_run_with_no_new_files_changes_nothing` | run the pipeline again with no new partitions: it processes nothing, counts unchanged |

The last test works on a **copy** of the warehouse (`shutil.copytree` into a pytest `tmp_path`), so it can run the pipeline without changing the warehouse other tests are reading.

Real failure with D06 on:

```text
FAILED tests/test_07_incremental_cdc.py::test_late_arriving_claims_are_loaded
AssertionError: 6 of 6 late-arriving claims are missing: ['C000008121', 'C000008122', 'C000008123', 'C000008124', 'C000008125', 'C000008126']
```

The completeness tests catch it too (`test_no_staging_row_is_silently_dropped` returns the same 6 rows), which is why you want both kinds of test.

## Late-arriving dimensions

The opposite problem: a claim arrives for a member who is not in the member feed *yet* (the member file is late). Options are to reject the claim, to hold it and retry, or to load it pointing to a placeholder "unknown member" row and fix it later. Whatever the design, test that it is applied consistently and that held or placeholder rows are fixed when the member arrives. In this repo unknown members are rejected with `UNKNOWN_MEMBER`.

## Exercise

1. Run `python -m pytest --defects D06 -q -m "not performance"` and list every failing test. Which of them would still catch the problem if the oracle did not exist?
2. Write a test (in words) for rule 3 above: an older version must not overwrite a newer one.

<details><summary>Answers</summary>

1. In our run, the same 11 tests failed on both paths: four completeness tests (`test_loaded_plus_rejected_equals_received`, `test_no_staging_row_is_silently_dropped`, `test_warehouse_holds_exactly_the_expected_claims`, `test_fact_row_count_equals_distinct_accepted_claims`), three reconciliation tests (grand total, by provider, staging vs warehouse), `test_late_arriving_claims_are_loaded`, the idempotency test for `claims_rejects`, and two report tests. `test_loaded_plus_rejected_equals_received`, `test_no_staging_row_is_silently_dropped` and `test_paid_by_provider_staging_vs_warehouse` use only warehouse tables, so they would catch it without the oracle. The full list is in `results/sample/defect_matrix.md`.
2. Generate a file on night 5 that contains claim X with `updated_at` *earlier* than the version loaded on night 4. After the run, the fact must still hold the night-4 amount, and the old version should be logged (or rejected as `STALE_VERSION`) so that loaded + rejected = received still holds.

</details>

**Previous:** [04 · Quality tests](04-quality-tests.md) · **Next:** [06 · SCD Type 2](06-scd-type-2.md)
