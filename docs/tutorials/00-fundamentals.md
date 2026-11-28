# 00 · Fundamentals: ETL, ELT, lakes, warehouses and layers

> **Goal:** understand the words used in every data-pipeline conversation, and the claims pipeline this whole course tests.
>
> **Time:** 30 minutes. No code yet.

## Why data pipelines need testers

A web page that shows the wrong number usually has a bug in one of two places: the page, or the data behind it. UI tests check the page. Data tests check that the numbers behind the page are complete, correct and on time.

In analytics, the data *is* the product. A claims dashboard that silently drops 6 claims, or rounds every amount down by one cent, still loads quickly and looks fine. Nobody notices until a client compares it with their own system. Data testing is how you find that first.

## The scenario used in this course

A healthcare analytics company receives claims files from client organisations every night.

![The nightly claims pipeline](../images/pipeline.png)

| Step | On AWS (the real job) | In this repo (runs on your laptop) |
|---|---|---|
| A client drops a claims file | S3 bucket, path `client=acme/2026/11/03/` | `lake/claims/client=acme/2026/11/03/claims_20261103.csv` |
| A schedule starts the job | EventBridge rule | `python -m pipeline all` |
| Clean, transform, load | Glue job (PySpark) → Redshift | `pipeline/etl.py` or `pipeline/elt.py` → DuckDB file |
| Warehouse tables | Redshift | `stg_claims`, `fact_claims`, `dim_member`, `dim_provider`, `claims_rejects` |
| Notify when done | Lambda | `load_audit` table with counts |
| Dashboard | QuickSight | `rpt_claims_summary` table and `reports/claims_summary.csv` |

Everything is synthetic. There is no real patient data (PHI) anywhere in the repo; see tutorial 13.

## Data lake vs data warehouse

| | Data lake | Data warehouse |
|---|---|---|
| Example | Amazon S3 | Amazon Redshift |
| Holds | Raw files in any format (CSV, JSON, Parquet), as received | Cleaned, modelled tables |
| Schema | **Schema-on-read**: you decide the structure when you query | **Schema-on-write**: data must fit the table when it is loaded |
| Used for | Landing, archiving, data science, reprocessing | Reporting and dashboards |
| What QA checks | Files arrive on time, in the right path, format and size | Counts, totals, keys, rules, history |

Data usually lands in the lake, is transformed by an ETL or ELT job, and is loaded into the warehouse that dashboards read. **Test each hop**, because each hop can lose or change data.

## ETL vs ELT

- **ETL (Extract, Transform, Load):** the job reads the file, transforms it *in code* (Python, Spark), and loads the finished result. AWS Glue jobs usually work like this. In this repo: `pipeline/etl.py`.
- **ELT (Extract, Load, Transform):** the job loads the raw file into the warehouse first, then transforms it *with SQL inside the warehouse*. Redshift with dbt usually works like this. In this repo: `pipeline/elt.py`.

What changes for a tester:

| | ETL | ELT |
|---|---|---|
| Where the logic lives | Python or Spark code | SQL in the warehouse |
| Where you see raw data | In the lake files only | Also in a raw table (`raw_claims`) |
| How you test | Compare lake files with the target; unit-test the transform code | Mostly SQL in the warehouse; dbt tests |
| A typical bug | Reading columns by position (see defect D07) | A join that fans out (see defect D09 on the ELT path) |

Both paths in this repo produce the same warehouse from the same files. We checked this: in clean mode, the ETL and ELT warehouses contain identical rows in every table.

## Medallion layers: bronze, silver, gold

Many teams organise a pipeline into three layers:

| Layer | Meaning | In this repo |
|---|---|---|
| **Bronze** (raw) | Exactly what arrived, nothing fixed | The lake files; `raw_claims` (ELT, all text) |
| **Silver** (staging, cleaned) | Typed, standardised, every received row kept | `stg_claims`, plus `claims_rejects` for rows that failed a rule |
| **Gold** (modelled) | Business tables for reporting | `fact_claims`, `dim_member`, `dim_provider`, `rpt_claims_summary` |

Keeping every received row in silver is what makes completeness testing possible: you can always prove that *received = loaded + rejected*.

## Facts, dimensions and keys

- A **fact** table holds events or transactions: one row per claim, with amounts and dates.
- A **dimension** table holds the things the facts refer to: members, providers.
- A **business key** is the id that comes from the source (`claim_id`, `member_id`).
- A **surrogate key** is a number the warehouse makes up (`member_key`). A fact stores the surrogate key of the dimension row it belongs to.
- A **slowly changing dimension (SCD) Type 2** keeps history: when a member changes plan, the old row is closed and a new current row is added. Tutorial 06 covers it.

## The tables (same names as Part 4 of the Huron prep guide)

| Table | Key columns |
|---|---|
| `stg_claims` | `claim_id, member_id, provider_id, service_date, paid_amount, load_date` (+ `place_of_service, received_at, updated_at, source_file, source_row`) |
| `fact_claims` | `claim_key, claim_id, member_key, provider_key, service_date, paid_amount, load_date` (+ `service_category, received_date, updated_at`) |
| `dim_member` | `member_key, member_id, plan_code, is_current` (+ `state, valid_from, valid_to`) |
| `dim_provider` | `provider_key, provider_id, provider_name` (+ `specialty`) |
| `claims_rejects` | `claim_id, load_date, reject_reason` (+ `source_file, source_row`) |

## Self-check

1. A dashboard shows last night's totals, but they are 0.3% too low. Name three hops where the difference could have come from.
2. Why does the ELT path have a `raw_claims` table but the ETL path does not?
3. What is the difference between `member_id` and `member_key`?

<details><summary>Answers</summary>

1. The file in S3 (a partial file), the transform (rows rejected or dropped, amounts rounded), the load (a failed or partial COPY), or the report (a filter or join in the dashboard dataset).
2. In ELT the raw file is loaded into the warehouse before any transformation, so it lives in a table. In ETL the raw data stays in the lake and only the transformed result is loaded.
3. `member_id` is the business key from the source system. `member_key` is the warehouse's surrogate key for one *version* of that member; with SCD Type 2 one member_id can have several member_keys.

</details>

**Next:** [01 · Set up and run the pipeline](01-setup-and-run.md)
