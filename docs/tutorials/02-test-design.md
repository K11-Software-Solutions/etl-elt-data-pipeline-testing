# 02 · Test design for a data pipeline

> **Goal:** turn "test the pipeline" into a concrete list of checks, decide what the expected result is for each one, and know which test file in this repo covers it.

## Start from the risks, hop by hop

Walk the data path and ask "what can go wrong here?" at every hop. This list covers a typical S3 → Glue → Redshift claims pipeline, reduced to what you can practise locally.

| Hop | What can go wrong | How we test it here |
|---|---|---|
| File lands in the lake | Wrong path or name, empty file, duplicate file, late file, extra/missing/re-ordered columns | `test_10_schema_drift.py` (contract check), `test_07` (late data) |
| Staging | Rows lost while reading, values that cannot be typed | `test_01_completeness.py` |
| Validation | Bad rows loaded, good rows rejected, rejects without a reason | `test_01` (reject reasons), `test_04_validity.py` |
| Transform | Wrong code mapping, date or timezone shift, rounding | `test_06_transformation_rules.py`, `test_02_reconciliation.py` |
| Load | Duplicates, orphans, partial load, re-run doubles the data | `test_03_uniqueness.py`, `test_05_referential_integrity.py`, `test_09_idempotency.py` |
| Dimensions | SCD2 history wrong, two current rows | `test_08_scd2.py` |
| Incremental | Watermark skips or repeats data; updates not applied | `test_07_incremental_cdc.py` |
| Report | Dashboard total differs from the warehouse | `test_11_report_reconciliation.py` |
| Non-functional | Job too slow for its window | `test_12_performance.py` |

## The test types (Q20 of the guide)

| Type | The question it answers | Example check |
|---|---|---|
| **Completeness** | Did every row arrive? | rows in file = rows in `stg_claims`; received = loaded + rejected |
| **Accuracy / reconciliation** | Are the numbers right? | `SUM(paid_amount)` per provider, source vs warehouse |
| **Uniqueness** | Is each business key there once? | no `claim_id` twice in `fact_claims` |
| **Validity** | Are values allowed? | no NULL keys, amount ≥ 0, category in the allowed list |
| **Referential integrity** | Does every fact point to a real dimension row? | no fact without a member or provider |
| **Transformation rules** | Did each rule from the mapping spec work? | POS 23 → EMERGENCY |
| **Incremental / CDC** | Are only new or changed rows processed, and none missed? | late-arriving claims are loaded |
| **History (SCD2)** | Is history kept correctly? | one current row per member, no overlaps |
| **Idempotency** | Is a re-run safe? | every table identical after running the same night again |
| **Schema** | Did the layout change? | file header = contract |
| **Report** | Do users see the right numbers? | dashboard dataset = SQL on the warehouse |
| **Performance** | Does it finish in time? | 100,000 claims processed inside the window |

## Where does the expected result come from? (the test oracle)

A test needs an expected value that does **not** come from the code under test. Otherwise a bug in the pipeline is also a bug in the expected value, and the test passes.

This repo uses three independent sources of truth:

1. **The source files themselves.** `tests/oracle.py` reads the lake files by column name and works out, in plain Python with `Decimal` arithmetic, what the warehouse should contain. It imports nothing from `pipeline/`.
2. **The mapping spec.** `contracts/place_of_service_map.csv` and `contracts/claims_feed_v1.json` are the business documents. Tests read them; the pipeline is supposed to follow them.
3. **Invariants** that must always hold whatever the data: received = loaded + rejected, one current row per member, a re-run changes nothing.

> **Why counts are not enough** (guide Part 4 follow-up): counts can match while the data is wrong. Values can be truncated, codes mapped wrongly, amounts rounded, or one duplicate can cancel out one missing record. So we also reconcile totals, check business keys, and compare records field by field.

You will see this in practice: with defect D05 (precision loss) switched on, every count test still passes, and only the amount tests fail.

## Write each check so it returns the bad rows

Every query in `sql/checks/` follows one rule: **return the rows that break the rule**. Zero rows means pass. This has three advantages:

- The failure message shows you the evidence (the first bad rows), not just "false".
- The same query works in pytest, in dbt (a *singular test* is exactly this), in AWS Glue Data Quality custom rules, or pasted into the Redshift query editor during an investigation.
- It scales: you never pull millions of good rows out of the warehouse to check them in Python.

The pytest side is two lines:

```python
def test_no_orphan_members_in_fact(db):
    assert_no_rows(db, "orphan_fact_members")     # runs sql/checks/orphan_fact_members.sql
```

## Test data for pipelines

- **Generate it, with a fixed seed.** `pipeline/generate_data.py` always makes the same files, so a failing test fails the same way every time.
- **Plant known bad rows.** Each file contains rows that *should* be rejected. If the reject table is empty, something is wrong.
- **Know the expected counts.** `lake/_manifest.json` records what was planted per day (new claims, updates, invalid rows, duplicates, late rows).
- **No real PHI.** See tutorial 13.

## Exercise

Pick one hop from the first table and write down two more risks that are *not* covered by a test in this repo. For each one, write the check as a sentence: "Return the rows where ...".

<details><summary>Answers</summary>

Some possible answers:

- File landing: "Return the files in today's partition whose size is 0 bytes or whose row count is less than 50% of the 7-day average" (volume anomaly).
- Load: "Return the load_dates where the job finished after 06:00" (freshness / SLA).
- Report: "Return the dashboard rows for client B when logged in as a client A user" (row-level security).
- Privacy: "Return the log lines from the job that contain a member_id" (PHI in logs).

</details>

**Previous:** [01 · Set up and run](01-setup-and-run.md) · **Next:** [03 · SQL reconciliation patterns](03-sql-reconciliation-patterns.md)
