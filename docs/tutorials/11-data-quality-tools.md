# 11 · Data quality tools: dbt, Great Expectations, AWS Glue Data Quality, Deequ

> **Goal:** know what each popular data quality tool does, how its checks map to the tests you wrote in pytest, and run dbt tests for real on this warehouse.
>
> **Hands-on:** dbt (in `dbt/`). The other three are described at a "know what it does" level; their snippets were **not run** in this repo.

## The same checks, five ways

| Check | dbt | Great Expectations | Glue Data Quality (DQDL) | Deequ (PyDeequ) |
|---|---|---|---|---|
| Not null | `not_null` | `ExpectColumnValuesToNotBeNull` | `IsComplete "claim_id"` | `.isComplete(...)` |
| Unique | `unique` | `ExpectColumnValuesToBeUnique` | `IsUnique "claim_id"` | `.isUnique(...)` |
| Allowed values | `accepted_values` | `ExpectColumnValuesToBeInSet` | `ColumnValues "col" in [...]` | `.isContainedIn(...)` |
| Range | singular test | `ExpectColumnValuesToBeBetween` | `ColumnValues "paid_amount" >= 0` | `.isNonNegative(...)` |
| Orphans | `relationships` | custom SQL expectation | `ReferentialIntegrity` | join first, then check |
| Row count | singular test | `ExpectTableRowCountToEqual` | `RowCount = 2100` | `.hasSize(...)` |
| Custom SQL | singular test (`.sql` in `tests/`) | `UnexpectedRowsExpectation` | `CustomSql "..."` | Spark SQL, then check |

In this repo the same checks are pytest tests and SQL files in `sql/checks/`, for example `duplicate_claims.sql`, `orphan_fact_members.sql` and `invalid_values_in_fact.sql`.

The ideas are the same everywhere: **declare the rule once, run it on every load, fail or alert on violations.** Learn the ideas; the syntax is a quick lookup.

## dbt tests (hands-on)

[dbt](https://www.getdbt.com/) builds warehouse models with SQL `SELECT` statements and tests them. It is the most common ELT tool, and it has an adapter for DuckDB, so it runs here with no cloud.

```powershell
pip install -r requirements-dbt.txt     # dbt-core 1.10 + dbt-duckdb 1.9 (checked versions)
python -m pipeline all --path elt       # build the warehouse
cd dbt
dbt build --profiles-dir .              # build the gold model and run every test
```

What is in `dbt/`:

- `models/sources.yml` declares the pipeline's tables as **sources** and attaches **generic tests** to columns, one line each:

  ```yaml
  - name: fact_claims
    columns:
      - name: claim_id
        tests: [unique, not_null]      # Redshift would not enforce this; the test does
      - name: member_key
        tests:
          - not_null
          - relationships:
              arguments:
                to: source('dw', 'dim_member')
                field: member_key
  ```

- `models/gold/gold_paid_by_provider_month.sql` is a small ELT model (a view) built by dbt.
- `tests/*.sql` are **singular tests**: a query that returns the bad rows, exactly the pattern of `sql/checks/`. For example `assert_one_current_row_per_member.sql`.

Real results (full logs in `results/sample/dbt_build_clean.txt` and `dbt_build_defects.txt`):

| Warehouse | Result |
|---|---|
| Clean mode, ELT path | `PASS=30 WARN=0 ERROR=0 SKIP=0` |
| Defects mode, ELT path | `PASS=18 ERROR=7 SKIP=5`: failed `assert_loaded_plus_rejected_equals_received` (4 rows), `assert_no_staging_row_dropped` (6), `assert_one_current_row_per_member` (77), `assert_scd2_no_overlaps` (79), `not_null` on `member_key` (25) and `provider_key` (25), `unique` on `claim_id` (72). The gold model and its tests were skipped because their upstream tests failed. |

Two lessons from that run:

- **`relationships` ignores NULLs.** With orphans loaded as NULL keys (D02), the `relationships` tests passed; only `not_null` caught them. Always pair the two.
- **`dbt build` stops downstream work when an upstream test fails.** That is a quality gate built into the tool: a bad source does not flow into the models.

Useful extras to know about: `severity: warn` (report but do not fail), `store_failures` (save the bad rows to a table), **source freshness** (`loaded_at_field` + `freshness:` warns when data is late), **unit tests** for model logic (dbt 1.8+), and packages like `dbt-utils` and `dbt-expectations` for more generic tests.

## Great Expectations (GX)

A Python library. You group **expectations** into a **suite**, run them with a **checkpoint** against a batch of data, and get a pass/fail result plus **Data Docs** (an HTML report). It reads pandas or Spark dataframes and SQL databases, including Redshift. The API changed between versions; in GX Core 1.x the expectations are classes:

```python
import great_expectations as gx
suite = gx.ExpectationSuite(name="fact_claims")
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeUnique(column="claim_id"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="member_key"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(
    column="service_category", value_set=["TELEHEALTH", "OFFICE", "OUTPATIENT", "URGENT_CARE", "INPATIENT", "EMERGENCY", "LAB"]))
```

When to use it: Python-heavy teams, data in dataframes, a need for human-readable reports.

## AWS Glue Data Quality

Built into AWS Glue and based on Deequ. You write rules in **DQDL** (Data Quality Definition Language) and run them on a Data Catalog table, or inside a Glue ETL job with the *Evaluate Data Quality* transform. Results go to the console, to Amazon EventBridge and to CloudWatch, so a failure can trigger an alarm or stop the job. It can also **recommend** rules from a sample of the data.

```text
Rules = [
    RowCount > 0,
    IsComplete "claim_id",
    IsUnique "claim_id",
    ColumnValues "paid_amount" >= 0,
    ColumnValues "service_category" in ["TELEHEALTH", "OFFICE", "OUTPATIENT", "URGENT_CARE", "INPATIENT", "EMERGENCY", "LAB"],
    CustomSql "select count(*) from primary where service_date > load_date" = 0
]
```

When to use it: the pipeline is already on Glue, and you want checks in the job and alerts in AWS without another tool.

## Deequ and PyDeequ

An open-source library from AWS Labs for **Apache Spark** (Scala; PyDeequ is the Python wrapper). Checks run as Spark jobs, so they scale to very large tables. It also offers **metrics computation**, **constraint suggestion**, and **anomaly detection** over a metrics history (for example "row count dropped more than 30% vs yesterday").

```python
from pydeequ.checks import Check, CheckLevel
from pydeequ.verification import VerificationSuite

check = (Check(spark, CheckLevel.Error, "fact_claims")
         .isComplete("claim_id").isUnique("claim_id")
         .isNonNegative("paid_amount")
         .isContainedIn("service_category", ["TELEHEALTH", "OFFICE", "OUTPATIENT", "URGENT_CARE", "INPATIENT", "EMERGENCY", "LAB"]))
result = VerificationSuite(spark).onData(df).addCheck(check).run()
```

When to use it: Spark pipelines (EMR, Glue Spark) with big data, and when you want anomaly detection on metrics.

## Choosing

| Situation | Good fit |
|---|---|
| ELT in Redshift/Snowflake with SQL models | dbt tests |
| Glue jobs, want alerts in AWS | Glue Data Quality |
| Spark at large scale, anomaly detection | Deequ |
| Python dataframes, rich HTML reports | Great Expectations |
| Cross-system reconciliation (file vs warehouse vs report) | pytest (or similar) + SQL, as in this repo |

The last row matters: most tools check *one* dataset against rules. Reconciling the *source file* against the *warehouse* against the *report* usually needs your own test code.

**Previous:** [10 · The defect hunt](10-defect-hunt.md) · **Next:** [12 · Mapping to AWS](12-aws-mapping.md)
