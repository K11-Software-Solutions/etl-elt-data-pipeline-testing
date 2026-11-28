# 04 · Completeness, accuracy and quality tests

> **Goal:** read and run the core test files: completeness, sum reconciliation, uniqueness, validity, referential integrity and transformation rules.
>
> **Tests:** `tests/test_01` to `tests/test_06` · **Run:** `python -m pytest tests/test_01_completeness.py -v`

## How the tests are wired

`tests/conftest.py` builds a fresh lake and warehouse once per test session (in a temp folder), then gives every test three fixtures:

| Fixture | What it is |
|---|---|
| `db` | A **read-only** DuckDB connection to the warehouse. Tests can't change what they test. |
| `oracle` | The expected results, worked out from the lake files by `tests/oracle.py` |
| `built` | The work folder, the path (etl/elt) and the active defects |

The command-line options choose what gets built: `--path etl|elt`, `--mode clean|defects`, `--defects D01,D05`.

## Completeness (`test_01_completeness.py`)

| Test | Rule | Catches |
|---|---|---|
| `test_staging_row_count_matches_each_lake_file` | rows in each file = rows in `stg_claims` for that load_date | a partial read; a re-run that appends (D08) |
| `test_loaded_plus_rejected_equals_received` | the audit balances and agrees with the tables | rows dropped without a reject (D06) |
| `test_no_staging_row_is_silently_dropped` | every staged row is in the fact or the rejects (guide Q4B) | D06 |
| `test_warehouse_holds_exactly_the_expected_claims` | the set of claim_ids in the fact = the oracle's set | missing *and* unexpected claims |
| `test_reject_reasons_match_the_mapping_spec` | per night, the count of each reject reason = the oracle's | orphans loaded instead of rejected (D02), dedup skipped (D01) |
| `test_fact_row_count_equals_distinct_accepted_claims` | one fact row per accepted claim | duplicates, missing rows |

Note the difference between the second and third tests and the fourth: the first two only use the warehouse's own tables. They can be wrong together if the pipeline wrote a wrong audit. The fourth compares with the **source files**, which is stronger.

## Sum reconciliation (`test_02_reconciliation.py`)

| Test | Rule |
|---|---|
| `test_grand_total_paid_matches_the_source` | `SUM(paid_amount)` in the fact = the oracle total, to the cent |
| `test_paid_by_provider_matches_the_source` | the same per provider |
| `test_paid_by_provider_staging_vs_warehouse` | guide Q4C: staging (accepted, latest version) vs the fact |
| `test_every_claim_amount_matches_to_the_cent` | field by field, every claim |

Why have both a total and a per-provider check? Because errors can cancel out. One duplicate of a $120 claim plus one missing $120 claim gives the right total and the right count. The per-provider and per-claim checks still catch it.

Here is the real failure message with defect D05 (precision loss) on:

```text
AssertionError: warehouse 25011428.15 vs source 25011434.45 (difference -6.30)
```

That is $6.30 on $25 million, about 0.00003%. A check with a tolerance of "within 0.01%" would pass. Every count test also passes with D05 on; only the money tests fail. That is the "counts are not enough" answer, with evidence.

## Uniqueness (`test_03_uniqueness.py`)

`claim_id` once in `fact_claims`; surrogate keys unique in every table; `(member_id, valid_from)` unique in `dim_member`. The test is parametrised, so one function checks six keys:

```python
@pytest.mark.parametrize("table, key", [
    ("fact_claims", "claim_key"), ("dim_member", "member_key"), ("dim_provider", "provider_key"),
    ("dim_provider", "provider_id"), ("dim_member", "member_id, valid_from"), ("ref_place_of_service", "pos_code"),
])
def test_key_is_unique(db, table, key):
    dups = query(db, "SELECT %s, count(*) FROM %s GROUP BY ALL HAVING count(*) > 1 LIMIT 5" % (key, table))
    assert not dups
```

## Validity (`test_04_validity.py`)

- No NULL in required columns, amount ≥ 0, service date not after the load date and not before 2020, claim_id format `C` + 9 digits (`sql/checks/invalid_values_in_fact.sql`).
- **Accepted values:** service_category, plan_code and reject_reason must be in their allowed lists. Write the allowed list in the test, from the spec. Do not read it from the warehouse, or a wrong value in the warehouse becomes "allowed".

## Referential integrity (`test_05_referential_integrity.py`)

No fact without a member or provider (`sql/checks/orphan_fact_*.sql`), and every claim the oracle expects to be rejected as `UNKNOWN_MEMBER` / `UNKNOWN_PROVIDER` is *not* in the fact.

A NULL foreign key is an orphan too. Be careful: some tools skip NULLs. dbt's `relationships` test ignores rows where the key is NULL, so with defect D02 on (orphans loaded with a NULL key) dbt's `relationships` tests **pass** and only `not_null` fails. We saw this in a real dbt run (`results/sample/dbt_build_defects.txt`). Always pair a relationship test with a not-null test.

## Transformation rules (`test_06_transformation_rules.py`)

One test per rule in the mapping spec, compared **field by field** with the oracle:

| Rule | Test |
|---|---|
| `place_of_service` → `service_category` per `contracts/place_of_service_map.csv` | `test_service_category_follows_the_mapping_spec` (and the SQL version against the reference table) |
| `received_date` = the client's local date written in `received_at` | `test_received_date_is_the_clients_local_date` |
| `service_date` parsed from `MM/DD/YYYY` | `test_service_date_is_parsed_from_mm_dd_yyyy` |
| the fact points to the member version valid on the service date | `test_fact_points_to_the_member_version_valid_on_the_service_date` |

### The timezone rule in detail

A claim received at `2026-11-03T21:15:00-05:00` was received on **3 November** at the client. In UTC it is `2026-11-04 02:15`. If the job converts to UTC and then takes the date (defect D04), every claim received after 19:00 Eastern moves to the next day. In this data that was 3,007 of 10,006 claims, about 3 in 10 (real test output). Daily counts by received date then disagree with the client's own report, and nothing crashes.

Testing tips for dates and times:

- Write down, in the spec, which time zone each date means. "Date" alone is not a rule.
- Put test data near the boundaries: just before and after midnight local time, the daylight-saving change (here 1 November 2026), month end and year end.
- Compare dates as dates, not as strings.

### Choosing what to compare

Comparing every column of every row is easy here (10,000 rows). In production, with millions of rows, compare **aggregates** on all rows plus **every field on a sample** (for example 1,000 random claims plus known edge cases).

## Exercise

1. Run `python -m pytest --defects D03 -q`. Which tests fail? Why does `test_service_category_follows_the_reference_table` fail even though the reference table in the warehouse is correct?
2. Run with `--defects D04`. Read the failure message. How many claims are affected?

<details><summary>Answers</summary>

1. The two service-category tests fail (on both paths). The pipeline did not use the reference table; it used a hard-coded mapping with a typo. The SQL check joins the fact with the (correct) reference table, so it finds every claim where they disagree.
2. `test_received_date_is_the_clients_local_date` fails with `3007 of 10006 claims have the wrong received_date`, with examples such as `('C000000005', 2026-11-01, 2026-11-02)`: expected the 1st, loaded the 2nd.

</details>

**Previous:** [03 · SQL reconciliation patterns](03-sql-reconciliation-patterns.md) · **Next:** [05 · Incremental loads, CDC and late data](05-incremental-cdc.md)
