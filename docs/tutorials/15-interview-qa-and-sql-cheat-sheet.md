# 15 · Interview Q&A and SQL cheat sheet

> **Goal:** answer data-pipeline testing questions clearly, with examples from this lab, and have the key SQL ready.
>
> **How to talk about this lab honestly:** "I built a local lab that mirrors an S3 → Glue → Redshift → QuickSight claims pipeline, with DuckDB, pytest and dbt. I planted ten realistic defects and wrote tests that catch every one." Describe it as a lab. Don't present it as production experience, and don't quote its numbers as production numbers.

## Part 1: Concepts

**1. How do you test an ETL or data pipeline?**
In layers, source to target. Completeness (row counts, and loaded + rejected = received), accuracy (totals and field-by-field reconciliation), uniqueness on business keys, validity (nulls, ranges, allowed values), referential integrity, transformation rules from the mapping spec, incremental and late data, re-runs, schema changes, and performance against the time window. Then I reconcile the dashboard with SQL on the warehouse, because users see the dashboard. In my lab each of these is a test file, and each planted defect is caught by at least one of them.

**2. Data lake vs data warehouse?**
A lake (S3) stores raw data in any format, schema-on-read. A warehouse (Redshift) stores cleaned, modelled tables, schema-on-write, optimised for analytics. Data lands in the lake, an ETL or ELT job transforms it, and the warehouse feeds dashboards. I test each hop.

**3. ETL vs ELT? What changes for testing?**
ETL transforms in code before loading; ELT loads raw data first and transforms with SQL in the warehouse. With ELT, more of my validation is SQL in the warehouse, and the raw table makes source-to-target comparison easy. In my lab both paths build the same warehouse, and some bugs behave differently: a re-ordered source file broke the ETL path, which read columns by position, but not the ELT path, which reads by header name.

**4. What are bronze, silver and gold layers?**
Bronze is raw as received, silver is cleaned and typed with every row kept (plus a reject table), gold is the business model (facts, dimensions, report tables). Keeping every row in silver is what lets you prove received = loaded + rejected.

**5. Why is a matching row count not enough?**
Counts can match while data is wrong: truncated values, wrong code mappings, rounded amounts, or a duplicate cancelling out a missing record. In my lab, a float-and-truncate bug passed every count test and was off by only $6.30 on $25 million; only exact sum and field-level checks caught it.

**6. Where does the expected result come from?**
From something independent of the code under test: the source files, the mapping spec, and invariants. My oracle reads the lake files by column name and applies the spec in plain Python with Decimal; it imports nothing from the pipeline.

**7. How do you test incremental loads and CDC?**
Check the watermark moves correctly and isn't skipped or repeated; updates replace the old version instead of adding a row; the fact holds the latest version; late-arriving records are still loaded; a run with no new data changes nothing. My planted D06 bug filtered on `updated_at > watermark` and silently dropped 6 late claims; the job reported success.

**8. What is SCD Type 2 and how do you test it?**
It keeps history: on a change, the current row is closed and a new current row is inserted. I test one current row per key, no overlaps or gaps (with `LEAD()`), history matching the source snapshots, history rows unchanged, and facts linked to the version valid on the service date. In my lab, not closing the old row gave 77 members two current rows, and on the SQL path the join then duplicated their claims.

**9. What does idempotent mean for a pipeline and how do you test it?**
Running it again with the same input gives the same result. I copy the warehouse, re-run the last load, and compare a row count and checksum of every table. A bug that appended staging rows left the fact table unchanged, so checking only the fact would have missed it.

**10. How do you detect schema drift?**
Compare each incoming file's columns, order and types with a data contract before loading; quarantine on missing required columns, flag extra or re-ordered ones. Also check the warehouse model hasn't changed (`information_schema`). On AWS, compare Glue Data Catalog table versions or use Glue Data Quality rules.

**11. Redshift doesn't enforce primary keys. What does that mean for you?**
Redshift accepts PRIMARY KEY, UNIQUE and FOREIGN KEY constraints but doesn't enforce them (only NOT NULL is enforced); the planner uses them as hints. So duplicates and orphans are possible, and I test for them with GROUP BY/HAVING and LEFT JOIN queries.

**12. How do you validate a dashboard?**
Reconcile its numbers with SQL on the warehouse at the same grain, check filters and defaults, the "data as of" date, refresh status, and row-level security. In my lab a report join without `is_current` inflated the dashboard to $28.9M against $25.0M in the warehouse, with every warehouse test green.

**13. How do you performance-test a pipeline?**
Run it at a scaled volume and assert it finishes inside its window; track the trend over runs; find the slowest step. In my lab the test runs about 100,000 claims and checks a time budget. On AWS I'd look at Glue job duration and DPU-hours and Redshift query history.

**14. Which data quality tools do you know?**
dbt tests (generic tests like unique, not_null, relationships, accepted_values, plus SQL singular tests); Great Expectations (expectation suites in Python, Data Docs); AWS Glue Data Quality (DQDL rules in Glue, results to CloudWatch/EventBridge); Deequ (Spark library, anomaly detection; Glue DQ is built on it). I've run dbt tests hands-on in my lab; one thing I learned is that the `relationships` test ignores NULL keys, so I pair it with `not_null`.

**15. How do you handle test data for healthcare?**
Synthetic data with a fixed seed by default; no PHI. If production-like data is needed, use data de-identified by an approved process, with consistent masking so keys still join. Check logs, notifications and reject files for PHI.

## Part 2: Scenarios

**16. Clients say yesterday's claims are missing from the dashboard.**
Walk back hop by hop: QuickSight refresh status → Redshift count by load_date and `STL_LOAD_ERRORS` → Glue job run status and CloudWatch logs → EventBridge rule invocations → S3 file arrival time and format → Lambda notification. Collect evidence, find the root cause, and add a check or alarm so it's caught before the client sees it.

**17. Today's totals are 0.3% lower than the client's own report. Counts match.**
Counts matching while totals differ points to values, not rows: rounding or float types, a wrong mapping that moved rows between groups, or duplicates cancelling out missing rows. Reconcile by provider and by day to localise it, then compare a few claims field by field across layers.

**18. The job ran twice last night.**
Check every table the job writes, not just the fact: compare counts and checksums with the previous state, or with yesterday's audit. Then make sure the design is idempotent (partition replace, MERGE) and add a re-run test to CI.

**19. A source team wants to add a column next month.**
Update the contract first, version it, and add a test file with the new layout. Decide whether the pipeline should load the new column or ignore it, and make sure old-format files still work during the transition.

**20. How would you start on a team where data issues are found by clients?**
First, a small set of high-value checks on the nightly load: row counts (received = loaded + rejected), totals by client per day, duplicates on business keys, orphans, and dashboard vs warehouse. Run them automatically after each load, with an alert, and stop the dashboard refresh on failure. Then add rule-level tests, CI on pipeline changes, and performance tracking.

## Part 3: SQL cheat sheet

```sql
-- Count reconciliation (expected: source = loaded + rejected)
SELECT (SELECT count(*) FROM stg_claims WHERE load_date = :d)     AS source_count,
       (SELECT count(*) FROM claims_rejects WHERE load_date = :d) AS rejected_count;

-- Rows that never reached the target or the rejects
SELECT s.claim_id FROM stg_claims s
LEFT JOIN fact_claims f    ON f.claim_id = s.claim_id
LEFT JOIN claims_rejects r ON r.claim_id = s.claim_id AND r.load_date = s.load_date
WHERE s.load_date = :d AND f.claim_id IS NULL AND r.claim_id IS NULL;

-- Duplicates on a business key
SELECT claim_id, count(*) FROM fact_claims GROUP BY claim_id HAVING count(*) > 1;

-- Orphans
SELECT f.claim_id FROM fact_claims f
LEFT JOIN dim_member m ON m.member_key = f.member_key WHERE m.member_key IS NULL;

-- Latest row per key
SELECT * FROM (
  SELECT s.*, ROW_NUMBER() OVER (PARTITION BY claim_id ORDER BY updated_at DESC, load_date DESC) AS rn
  FROM stg_claims s) t
WHERE rn = 1;

-- Sum reconciliation by group, both directions
SELECT coalesce(s.provider_id, t.provider_id) AS provider_id, s.total AS src, t.total AS tgt
FROM (SELECT provider_id, SUM(paid_amount) AS total FROM stg_claims WHERE load_date = :d GROUP BY 1) s
FULL OUTER JOIN (SELECT p.provider_id, SUM(f.paid_amount) AS total
                 FROM fact_claims f JOIN dim_provider p ON p.provider_key = f.provider_key
                 WHERE f.load_date = :d GROUP BY 1) t ON t.provider_id = s.provider_id
WHERE s.total IS DISTINCT FROM t.total;     -- Redshift: use (s.total <> t.total OR s.total IS NULL OR t.total IS NULL)

-- SCD2: more than one current row
SELECT member_id, count(*) FROM dim_member WHERE is_current GROUP BY 1 HAVING count(*) > 1;

-- SCD2: overlaps and gaps
SELECT * FROM (
  SELECT member_id, valid_from, valid_to,
         LEAD(valid_from) OVER (PARTITION BY member_id ORDER BY valid_from) AS next_from
  FROM dim_member) h
WHERE next_from IS NOT NULL AND next_from <> valid_to + 1;   -- Redshift: DATEADD(day, 1, valid_to)

-- Day-over-day volume change
SELECT load_date, cnt, cnt - LAG(cnt) OVER (ORDER BY load_date) AS change
FROM (SELECT load_date, count(*) AS cnt FROM stg_claims GROUP BY 1) x;

-- Set difference
SELECT claim_id FROM stg_claims WHERE load_date = :d
EXCEPT SELECT claim_id FROM fact_claims;      -- Redshift also accepts MINUS

-- Redshift load errors
SELECT starttime, filename, line_number, colname, err_reason
FROM stl_load_errors ORDER BY starttime DESC LIMIT 20;      -- Serverless: sys_load_error_detail
```

Note: the "sum by provider for one load_date" query above is the guide's simple form. With CDC updates, a claim's fact row moves to the load_date of its newest version, so the per-load-date comparison only works for pipelines without updates. The full version that handles updates is `sql/checks/paid_by_provider_staging_vs_fact.sql` (tutorial 03, pattern 7).

## Window function quick reference

| Function | Use |
|---|---|
| `ROW_NUMBER()` | latest row per key, de-duplication |
| `RANK()` / `DENSE_RANK()` | top N with ties |
| `LAG()` / `LEAD()` | previous / next row: changes, SCD2 gaps |
| `SUM() OVER (PARTITION BY ...)` | share of total, running totals |
| `COUNT(*) OVER (PARTITION BY ...)` | how many copies of each key, without collapsing rows |

**Previous:** [14 · CI with GitHub Actions](14-ci-github-actions.md)
