# 07 · Idempotency and re-runs

> **Goal:** prove that running the same load twice leaves the warehouse exactly as it was.
>
> **Tests:** `tests/test_09_idempotency.py` · **Defect:** D08

## Why re-runs happen

- The scheduler fires twice (an EventBridge rule and a manual trigger, or a retry after a timeout).
- An operator re-runs a failed night after fixing the cause.
- A backfill reprocesses a week of data after a bug fix.

A pipeline is **idempotent** when running it again with the same input gives the same result. The guide lists it under "Trigger": *re-running the job for the same date does not duplicate data*.

## How a pipeline is made idempotent

| Technique | How it works | Used here |
|---|---|---|
| **Replace the partition** | `DELETE ... WHERE load_date = :day`, then insert | staging, rejects (`clear_partition()`) |
| **Upsert / MERGE on the business key** | replace the row if the key exists, insert if not | `fact_claims` (`merge_facts()`) |
| **Compare before insert (SCD)** | only insert a new version if the attributes changed | `dim_member` |
| **Keep the surrogate key** | an upserted row keeps its old `claim_key` | `merge_facts()` |
| **Run in one transaction** | a failure halfway leaves nothing half-loaded | `run_day()` wraps each night in `BEGIN` / `COMMIT` |

The audit table is the one place where appending is right: `load_audit` should show both runs.

## The test

Copy the finished warehouse, run the last night again on the copy, and compare a **fingerprint** of every business table: the row count plus an MD5 of all rows sorted.

```python
def fingerprint(workdir):
    con = duckdb.connect(config.warehouse_path(workdir), read_only=True)
    return {t: con.execute(
        "SELECT count(*), md5(string_agg(CAST(x AS VARCHAR), '|' ORDER BY CAST(x AS VARCHAR))) FROM %s x" % t
    ).fetchone() for t in TABLES}
```

`CAST(x AS VARCHAR)` turns a whole row into text in DuckDB. On Redshift, compare `count(*)` plus `SUM` of a hash of the key columns, or use `EXCEPT` both ways between the table and a snapshot taken before the re-run.

The test is parametrised over six tables, so the failure tells you *which* table changed.

## What D08 looks like

D08 skips the partition delete, so the re-run appends. Real output:

```text
FAILED test_09_idempotency.py::test_rerun_of_the_last_load_changes_nothing[stg_claims]
  stg_claims changed after a re-run: 10446 rows before, 12546 after
FAILED test_09_idempotency.py::test_rerun_of_the_last_load_changes_nothing[claims_rejects]
  claims_rejects changed after a re-run: 200 rows before, 240 after
```

Note what *passed*: `fact_claims`, both dimensions and the report were unchanged, because the fact load is an upsert. If you only checked the fact table you would miss it, and the next morning `received = loaded + rejected` would fail with no obvious cause. **Check every table the job writes.**

The re-run test also caught three other defects in our matrix (`results/sample/defect_matrix.md`): D01 (duplicate copies get new keys on a re-run), D06 (on a re-run every row is "older" than the watermark, so the rejects disappear) and D09 on the ELT path.

## Exercise

1. Run `python -m pipeline all` and then `python -m pipeline rerun --day 2026-11-05`. Query `load_audit`. How many rows does 5 November have now, and why is that correct?
2. Run the same two commands with `--defects D08` added to both. Compare `SELECT load_date, count(*) FROM stg_claims GROUP BY 1`.

<details><summary>Answers</summary>

1. Two rows for 2026-11-05, one per run, with different `run_id`s. The audit is a log of runs, so it should grow. The completeness checks use the *latest* audit row per load_date.
2. With D08, 2026-11-05 has 4,200 staging rows instead of 2,100: the second run appended a second copy.

</details>

**Previous:** [06 · SCD Type 2](06-scd-type-2.md) · **Next:** [08 · Schema drift and data contracts](08-schema-drift.md)
