<p align="center">
  <img src="docs/images/k11_logo.png" alt="K11 Software Solutions" width="120">
</p>

<h1 align="center">ETL / ELT Data Pipeline Testing: Beginner to Advanced</h1>

<p align="center">
  A hands-on learning path from K11 Tech Lab for testing data pipelines: a local healthcare <b>claims</b> pipeline (lake → staging → warehouse → report) with an ETL path and an ELT path, ten planted defects, 59 pytest tests, dbt tests, SQL reconciliation patterns and a mapping to AWS (S3, Glue, Redshift, Lambda, EventBridge, CloudWatch, QuickSight).
  <br>Runs on a laptop with Python only: <b>no cloud account, no bill, no Docker</b>.
</p>

<p align="center">
  <a href="docs/ETL_ELT_Data_Pipeline_Testing_Guide.pdf"><b>📘 Download the PDF guide</b></a> ·
  <a href="#learning-path">Learning path</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="results/sample/defect_matrix.md">Defect matrix</a> ·
  <a href="docs/tutorials/15-interview-qa-and-sql-cheat-sheet.md">Interview Q&amp;A and SQL cheat sheet</a>
</p>

---

![The nightly claims pipeline](docs/images/pipeline.png)

## What's inside

| Folder | Contents |
|---|---|
| [`docs/tutorials/`](docs/tutorials/) | 16 Markdown tutorials (00–15) with hands-on steps, self-checks and answers |
| [`pipeline/`](pipeline/) | The pipeline: synthetic data generator, ETL path (Python transform, then load), ELT path (load raw, transform in SQL), shared warehouse steps, defect catalogue |
| [`tests/`](tests/) | 59 pytest tests in 12 files, one per test type, plus an independent test oracle |
| [`sql/`](sql/) | `checks/`: reconciliation queries that return the bad rows · `patterns.sql`: 14 SQL patterns with real output in tutorial 03 |
| [`dbt/`](dbt/) | Optional dbt project (dbt-duckdb): generic and singular tests and a gold model on the same warehouse |
| [`contracts/`](contracts/) | The feed contract and the code mapping spec that the tests check against |
| [`scripts/`](scripts/) | Run clean + defects modes and the per-defect matrix, run any SQL file, draw the charts |
| [`results/sample/`](results/sample/) | Real outputs: clean vs defects summary, defect matrix, dbt logs, performance |
| [`.github/workflows/`](.github/workflows/) | CI: clean mode must pass on both paths, dbt must pass, defects mode must fail |
| [`docs/ETL_ELT_Data_Pipeline_Testing_Guide.pdf`](docs/ETL_ELT_Data_Pipeline_Testing_Guide.pdf) | The whole path as a designed PDF guide |

## Quick start

You need **Python 3.10+** (checked with 3.11). See [Tutorial 01](docs/tutorials/01-setup-and-run.md).

```powershell
pip install -r requirements.txt          # duckdb + pytest

python -m pipeline all                   # generate the lake and run the ETL path
python -m pytest                         # clean mode: all 59 tests pass
python -m pytest --mode defects          # all 10 defects on: 31 tests fail, on purpose
python -m pytest --defects D05 -q        # one defect: which tests catch it?
python -m pytest --path elt              # the same tests against the ELT path
```

Optional dbt:

```powershell
pip install -r requirements-dbt.txt
python -m pipeline all --path elt
cd dbt; dbt build --profiles-dir .
```

## The scenario

A typical nightly healthcare **claims** pipeline, as used in senior QA interview case studies: client files land in S3, a Glue job transforms them into Redshift, a Lambda sends a notification, and users read QuickSight dashboards. Here each piece has a local stand-in, and the tables use the same names: `stg_claims`, `fact_claims`, `dim_member` (SCD Type 2), `dim_provider`, `claims_rejects`, with `claim_id`, `member_id`, `provider_id`, `service_date`, `paid_amount`, `load_date`, `is_current`.

All data is **synthetic** (generated with a fixed seed). There is no real patient data (PHI) in this repository.

## The planted defects

| Id | Defect | Caught by (tests failed, ETL / ELT) |
|---|---|---|
| D01 | Duplicates loaded (de-duplication skipped) | 9 / 9 |
| D02 | Orphan foreign keys loaded as NULL | 11 / 11 |
| D03 | Wrong code mapping (ER code → urgent care) | 2 / 2 |
| D04 | Date / timezone: received_date taken in UTC | 1 / 1 |
| D05 | Precision loss: amounts through a float and truncated | 7 / 7 |
| D06 | Late-arriving records dropped by the watermark filter | 11 / 11 |
| D07 | Schema drift not detected (positional read, no contract check) | 12 / 2 |
| D08 | Non-idempotent re-run (partition appended, not replaced) | 2 / 2 |
| D09 | SCD Type 2 with two current rows | 9 / 17 |
| D10 | Report fan-out (join without `is_current`) | 3 / 3 |

Each defect was switched on **alone** and the suite run on both paths ([`results/sample/defect_matrix.md`](results/sample/defect_matrix.md)). Every defect is caught by at least one test on both paths.

## Learning path

| # | Tutorial | Code | You will learn |
|---|---|---|---|
| **Part 1 · Fundamentals** ||||
| 00 | [Fundamentals](docs/tutorials/00-fundamentals.md) | – | ETL vs ELT, lake vs warehouse, medallion layers, facts and dimensions |
| 01 | [Set up and run the pipeline](docs/tutorials/01-setup-and-run.md) | `pipeline/` | Install, run both paths, look inside the lake and warehouse, run the tests |
| **Part 2 · Test design and SQL** ||||
| 02 | [Test design for a data pipeline](docs/tutorials/02-test-design.md) | `tests/oracle.py` | Risks per hop, test types, the test oracle, checks that return bad rows |
| 03 | [SQL reconciliation patterns](docs/tutorials/03-sql-reconciliation-patterns.md) | `sql/patterns.sql` | Joins, GROUP BY/HAVING, window functions, latest row per key, orphans, duplicates |
| 04 | [Completeness, accuracy and quality tests](docs/tutorials/04-quality-tests.md) | `tests/test_01`–`06` | Counts, sums, uniqueness, validity, referential integrity, transformation rules |
| **Part 3 · Advanced pipeline testing** ||||
| 05 | [Incremental loads, CDC and late data](docs/tutorials/05-incremental-cdc.md) | `test_07` | High-water marks, upserts, late-arriving records |
| 06 | [SCD Type 2](docs/tutorials/06-scd-type-2.md) | `test_08` | History, one current row, overlaps and gaps, join fan-out |
| 07 | [Idempotency and re-runs](docs/tutorials/07-idempotency.md) | `test_09` | Partition replace, MERGE, table fingerprints |
| 08 | [Schema drift and data contracts](docs/tutorials/08-schema-drift.md) | `test_10`, `contracts/` | Contract checks, quarantine, positional vs named columns |
| 09 | [Report reconciliation and performance](docs/tutorials/09-report-and-performance.md) | `test_11`, `test_12` | Dashboard vs warehouse; job inside its time window at scale |
| 10 | [The defect hunt](docs/tutorials/10-defect-hunt.md) | `--mode defects` | Find ten planted bugs from test failures |
| **Part 4 · Tools, cloud and CI** ||||
| 11 | [Data quality tools](docs/tutorials/11-data-quality-tools.md) | `dbt/` | dbt tests (hands-on), Great Expectations, Glue Data Quality, Deequ |
| 12 | [Mapping to AWS](docs/tutorials/12-aws-mapping.md) | – | S3, Glue, Data Catalog, Redshift `COPY` and `STL_LOAD_ERRORS`, Lambda, EventBridge, CloudWatch, QuickSight; optional lab outline (not run) |
| 13 | [PHI and HIPAA-aware test data](docs/tutorials/13-phi-hipaa-test-data.md) | `generate_data.py` | Synthetic data, masking, privacy checks |
| 14 | [CI with GitHub Actions](docs/tutorials/14-ci-github-actions.md) | `.github/workflows/` | Clean mode as the gate; defects mode must fail |
| **Part 5 · Interview** ||||
| 15 | [Interview Q&A and SQL cheat sheet](docs/tutorials/15-interview-qa-and-sql-cheat-sheet.md) | – | 20 questions with answers, the queries to know by heart |

## How it was checked

Real runs on Windows 11, Python 3.11, DuckDB 1.5.6 ([`results/sample/summary.md`](results/sample/summary.md)):

| Path | Mode | Tests | Passed | Failed |
|---|---|---|---|---|
| ETL | clean | 59 | 59 | 0 |
| ELT | clean | 59 | 59 | 0 |
| ETL | defects | 59 | 28 | 31 |
| ELT | defects | 59 | 28 | 31 |

- In clean mode, the ETL and ELT warehouses contain identical rows in every table (fact compared without the surrogate key).
- dbt (dbt-core 1.10.23, dbt-duckdb 1.9.6): clean warehouse `PASS=30`; defects warehouse 7 errors and 5 skipped.
- Performance test at scale 10 (104,406 rows): ETL 5.8 s, ELT 3.2 s, budget 120 s. These are laptop lab numbers, not a benchmark of any AWS service.
- **Not run:** the optional AWS lab in tutorial 12, and the Great Expectations, Glue Data Quality and Deequ snippets in tutorial 11 (described at a "know what it does" level).

## About

Created by **Kavita Jadhav**, Founder & CEO of [K11 Software Solutions](https://github.com/K11-Software-Solutions) (K11 Tech Lab). Companion repos: [jmeter-performance-and-load-testing](https://github.com/K11-Software-Solutions/jmeter-performance-and-load-testing) and [k6-performance-and-load-testing](https://github.com/K11-Software-Solutions/k6-performance-and-load-testing).

## License

[MIT](LICENSE) © 2026 K11 Software Solutions. The code, tutorials and PDF guide may be used, copied and changed freely, including commercially, as long as the copyright notice is kept. The licence does not cover the K11 name or logo.
