# 12 · Mapping the local pipeline to AWS

> **Goal:** explain how every piece of this repo corresponds to an AWS service, what a tester checks on each, and (optionally) try a small hands-on lab in your own AWS account.
>
> **Important:** the optional lab at the end was **not run** while writing this course. It is an outline for you to try. Everything else in this course runs locally.

## Piece by piece

| Local piece | AWS service | What it is | What QA checks there |
|---|---|---|---|
| `lake/claims/client=acme/2026/11/03/*.csv` | **Amazon S3** | Object storage; the data lake | File arrived on time, right prefix/partition, name, format, size, row count; no duplicate or empty file |
| `contracts/claims_feed_v1.json` | **Glue Data Catalog** (filled by a **Glue crawler**) | Table definitions over S3 data | Crawled schema = contract; a schema change shows up as a new table version |
| `python -m pipeline all` on a schedule | **Amazon EventBridge** | Scheduled rules and event routing | The rule fired once (metrics: invocations, failed invocations); not twice |
| `pipeline/etl.py` | **AWS Glue job** (PySpark or Python shell) | Serverless ETL | Job run status, duration, error message; job bookmarks (incremental) behave |
| `pipeline/elt.py` | **Redshift `COPY`** + SQL (or dbt) | Load raw files, transform in SQL | `COPY` row counts; rejected lines in `STL_LOAD_ERRORS` |
| `claims_dw.duckdb` | **Amazon Redshift** | The data warehouse | Every test in this repo, as SQL |
| `load_audit`, notification | **AWS Lambda** | Small functions, e.g. "load finished" notice | Success *and* failure notices sent, with correct counts, without PHI |
| Logs, timings | **Amazon CloudWatch** | Logs, metrics, alarms | Errors visible with enough detail; alarm on job failure and on duration |
| `rpt_claims_summary` | **Amazon QuickSight** | Dashboards (datasets, SPICE) | Dataset refreshed; KPIs = SQL on Redshift; row-level security |
| `sql/checks/*.sql` | **Glue Data Quality** / **Athena** | Rules on data; SQL on S3 | Rules pass on each run; quick checks of raw files with Athena |

## Redshift details a tester should know

**Constraints are not enforced.** Redshift accepts `PRIMARY KEY`, `UNIQUE` and `FOREIGN KEY` in `CREATE TABLE`, but does not enforce them; the planner uses them as hints and may even return wrong results if they are declared but untrue. Only `NOT NULL` is enforced. So uniqueness and orphan checks are tests, not database guarantees (tutorials 03–04).

**Loading with `COPY`:**

```sql
COPY stg_claims
FROM 's3://my-claims-lake/claims/client=acme/2026/11/03/'
IAM_ROLE 'arn:aws:iam::123456789012:role/RedshiftLoadRole'
FORMAT AS CSV
IGNOREHEADER 1
DATEFORMAT 'MM/DD/YYYY'
MAXERROR 0;          -- fail the load on the first bad line (the default is 0)
```

**Where load errors go:** if a line cannot be loaded, details are in the system table `STL_LOAD_ERRORS` (provisioned clusters; on Redshift Serverless use `SYS_LOAD_ERROR_DETAIL`):

```sql
SELECT starttime, filename, line_number, colname, type, err_reason, raw_line
FROM stl_load_errors
ORDER BY starttime DESC
LIMIT 20;
```

A tester's question: if `MAXERROR` is set above 0, rejected lines are *skipped*, and your completeness check (received = loaded + rejected) must count them from `STL_LOAD_ERRORS`.

**Other useful system views:** `STL_LOAD_COMMITS` / `SYS_LOAD_HISTORY` (what each COPY loaded), `SYS_QUERY_HISTORY` (query durations), `SVV_TABLE_INFO` (table size, skew).

**`MERGE`** is available in Redshift for upserts, like `merge_facts()` here.

## The investigation path (guide Part 6)

"Yesterday's claims are missing from the dashboard." Walk back from the user to the source, as in this repo's layers:

1. **QuickSight:** last dataset refresh time and status.
2. **Redshift:** `SELECT count(*) FROM fact_claims WHERE load_date = ...`; check `STL_LOAD_ERRORS`.
3. **Glue:** job run history: status, duration, error; the job's CloudWatch logs.
4. **EventBridge:** did the rule fire? Invocations and failed invocations metrics.
5. **S3:** did the file arrive, in the right prefix and format, *before* the job started?
6. **Lambda:** was a notification sent, and what counts did it report?

Then: evidence (run ids, timestamps, log lines), a defect with the root cause, and a new test or alarm (for example a CloudWatch alarm on Glue job failure, and a row-count check before the dashboard refresh).

## Optional free-tier lab (outline, not run)

> **Not run.** This outline was written from AWS documentation, not executed. AWS changes free-tier terms (new accounts since mid-2025 get a credit-based free plan); Glue and Redshift are billed by usage. Before starting, check the current pricing and free-tier pages, **create a billing budget alert**, and delete everything at the end. Use only the synthetic data from this repo, never real PHI.

Goal: be able to say honestly "I've worked hands-on with S3, Glue, Athena, Lambda, EventBridge and CloudWatch" and describe exactly what you did.

1. **S3:** create a bucket; upload `lake/claims/client=acme/2026/11/01/claims_20261101.csv` under the same prefix. Check the object's size and key.
2. **Glue crawler + Data Catalog:** crawl the `claims/` prefix into a database `claims_lab`. Look at the inferred schema. Compare it with `contracts/claims_feed_v1.json`: what types did it guess for `service_date` and `paid_amount`?
3. **Athena:** query the crawled table: row count per partition; duplicates with `GROUP BY claim_id HAVING count(*) > 1`. Compare with the counts in `lake/_manifest.json`.
4. **Glue Data Quality:** on the catalog table, run a ruleset with `IsComplete "claim_id"`, `IsUnique "claim_id"` and `ColumnValues "paid_amount" >= 0`. Some rules should fail, because the raw file contains the planted bad rows. Explain why that is expected.
5. **Lambda + EventBridge:** write a small Python Lambda that logs "file received" with the object key (and no data values). Trigger it with an EventBridge rule on S3 "Object Created" events (enable EventBridge notifications on the bucket). Upload night 2 and check the log line in **CloudWatch Logs**.
6. **CloudWatch alarm:** create an alarm on the Lambda's `Errors` metric. Make the function fail once on purpose and watch the alarm change state.
7. **(Costs more, optional)** a Glue ETL job that reads the crawled table and writes Parquet to a `curated/` prefix; or a Redshift Serverless workgroup to try `COPY` and `STL_LOAD_ERRORS` / `SYS_LOAD_ERROR_DETAIL`. Check pricing and trial credits first.
8. **Clean up:** delete the bucket, crawler, database, Lambda, rule, alarm and any Glue job or Redshift workgroup.

Write down what you did with dates and screenshots. That record is what makes it honest interview material.

**Previous:** [11 · Data quality tools](11-data-quality-tools.md) · **Next:** [13 · PHI and HIPAA-aware test data](13-phi-hipaa-test-data.md)
