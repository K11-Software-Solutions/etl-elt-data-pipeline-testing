# 03 · SQL reconciliation patterns

> **Goal:** write, from memory, the queries a data tester uses every day: counts, orphans, duplicates, sums, latest row per key, and window functions.
>
> **File:** `sql/patterns.sql` · **Run it:** `python -m pipeline all` then `python scripts/run_sql.py sql/patterns.sql`

All outputs below are real, from the clean-mode warehouse. The SQL is standard and runs on Redshift with at most small changes (noted where needed).

## 1. Count reconciliation (guide Q4A)

```sql
SELECT
  (SELECT count(*) FROM stg_claims     WHERE load_date = DATE '2026-11-03') AS source_count,
  (SELECT count(*) FROM claims_rejects WHERE load_date = DATE '2026-11-03') AS rejected_count,
  (SELECT loaded_count FROM load_audit WHERE load_date = DATE '2026-11-03'
   ORDER BY finished_at DESC LIMIT 1)                                       AS loaded_count;
```

```text
source_count | rejected_count | loaded_count
2100         | 40             | 2060
```

Expected: `source_count = loaded_count + rejected_count`. Why not simply count `fact_claims WHERE load_date = ...`? Because an adjusted claim moves to the load_date of its newest version. Counting the fact table per load_date would give a different (still correct) number, and that confuses many people the first time.

## 2. Rows that disappeared: `LEFT JOIN ... IS NULL` (guide Q4B)

```sql
SELECT s.claim_id, s.load_date
FROM stg_claims s
LEFT JOIN fact_claims f    ON f.claim_id = s.claim_id
LEFT JOIN claims_rejects r ON r.load_date = s.load_date AND r.source_row = s.source_row
                          AND r.source_file = s.source_file
WHERE f.claim_id IS NULL AND r.claim_id IS NULL;
```

A `LEFT JOIN` keeps every row from the left table; when there is no match, the right side's columns are NULL. "Not in the target **and** not in the rejects" means the row was silently dropped. Clean mode returns 0 rows. With defect D06 on, it returns the 6 late-arriving claims.

`NOT EXISTS` gives the same answer and is often clearer:

```sql
SELECT s.claim_id FROM stg_claims s
WHERE NOT EXISTS (SELECT 1 FROM fact_claims f WHERE f.claim_id = s.claim_id)
  AND NOT EXISTS (SELECT 1 FROM claims_rejects r WHERE r.source_row = s.source_row AND r.load_date = s.load_date);
```

Avoid `NOT IN (subquery)` when the subquery can return NULL: if any value is NULL, `NOT IN` returns no rows at all.

## 3. Duplicates: `GROUP BY ... HAVING` (guide Q23)

```sql
SELECT claim_id, count(*) AS copies
FROM fact_claims
GROUP BY claim_id
HAVING count(*) > 1;
```

`WHERE` filters rows *before* grouping; `HAVING` filters groups *after*. Redshift does **not** enforce `PRIMARY KEY` or `UNIQUE` constraints (it accepts them and uses them only as hints for the query planner), so this query is how you prove there are no duplicates.

## 4. See every copy: `COUNT(*) OVER (PARTITION BY ...)`

`GROUP BY` collapses rows; a window function keeps them and adds a column.

```sql
SELECT claim_id, source_row, paid_amount,
       count(*) OVER (PARTITION BY claim_id) AS copies_in_file
FROM stg_claims
WHERE load_date = DATE '2026-11-03'
QUALIFY count(*) OVER (PARTITION BY claim_id) > 1;
```

```text
claim_id   | source_row | paid_amount | copies_in_file
C000004240 | 855        | 4331.06     | 2
C000004240 | 2074       | 4331.06     | 2
C000004536 | 576        | 2854.18     | 2
```

`QUALIFY` filters on a window function. DuckDB, Snowflake and BigQuery have it; Redshift added `QUALIFY` in 2023. On older engines, wrap the query in a subquery and filter in the outer `WHERE`.

## 5. Orphans (guide Q4D)

```sql
-- Facts whose dimension row does not exist
SELECT f.claim_id, f.member_key
FROM fact_claims f
LEFT JOIN dim_member m ON m.member_key = f.member_key
WHERE m.member_key IS NULL;

-- Source rows for members we have never heard of (these should be in claims_rejects)
SELECT s.claim_id, s.member_id
FROM stg_claims s
WHERE s.member_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM dim_member m WHERE m.member_id = s.member_id);
```

The second query returns the planted unknown members (ids starting with `M9`, which the generator never puts in a snapshot). They are fine *as long as they were rejected*.

## 6. Latest row per key: `ROW_NUMBER()`

The most useful window function for a data tester. Number the rows of each key, newest first, and keep row 1.

```sql
SELECT claim_id, load_date, paid_amount, updated_at
FROM (
  SELECT s.*, row_number() OVER (PARTITION BY claim_id ORDER BY updated_at DESC, load_date DESC) AS rn
  FROM stg_claims s
) t
WHERE rn = 1;
```

Always add a **tie-breaker** to the `ORDER BY` (here `load_date`, then `source_row`), otherwise two rows with the same timestamp can come out in either order and your test becomes flaky.

`RANK()` gives ties the same number (1, 1, 3), `DENSE_RANK()` without gaps (1, 1, 2), `ROW_NUMBER()` always unique (1, 2, 3). For "latest row" you want `ROW_NUMBER()`.

## 7. Sum reconciliation (guide Q4C)

Compare totals by a business dimension. A `FULL OUTER JOIN` shows groups that exist on only one side.

```sql
WITH latest AS (
  SELECT s.*, row_number() OVER (PARTITION BY s.claim_id
                                 ORDER BY s.updated_at DESC, s.load_date DESC, s.source_row) AS rn
  FROM stg_claims s
  LEFT JOIN claims_rejects r ON r.load_date = s.load_date AND r.source_row = s.source_row
                            AND r.source_file = s.source_file
  WHERE r.claim_id IS NULL                     -- accepted rows only
),
src AS (SELECT strftime(service_date, '%Y-%m') AS month, sum(paid_amount) AS src_total FROM latest WHERE rn = 1 GROUP BY 1),
tgt AS (SELECT strftime(service_date, '%Y-%m') AS month, sum(paid_amount) AS tgt_total FROM fact_claims GROUP BY 1)
SELECT coalesce(src.month, tgt.month) AS month, src_total, tgt_total, tgt_total - src_total AS difference
FROM src FULL OUTER JOIN tgt ON tgt.month = src.month;
```

```text
month   | src_total   | tgt_total   | difference
2026-09 | 6846042.97  | 6846042.97  | 0.00
2026-10 | 16643049.66 | 16643049.66 | 0.00
2026-11 | 1522341.82  | 1522341.82  | 0.00
```

Redshift has no `strftime`; use `to_char(service_date, 'YYYY-MM')` or `date_trunc('month', service_date)`.

Money must be `DECIMAL`/`NUMERIC`, never `FLOAT`/`REAL`/`DOUBLE`. Compare exactly, to the cent. A tolerance ("within 0.01%") hides real bugs such as defect D05.

## 8. Set difference: `EXCEPT`

```sql
SELECT claim_id FROM stg_claims WHERE load_date = DATE '2026-11-05'
EXCEPT SELECT claim_id FROM fact_claims
EXCEPT SELECT claim_id FROM claims_rejects WHERE load_date = DATE '2026-11-05';
```

Quick and readable for "what is in A but not in B". `EXCEPT` removes duplicates; use `EXCEPT ALL` (DuckDB, PostgreSQL) when the number of copies matters. Redshift also accepts `MINUS`.

## 9. SCD Type 2 checks: `LEAD()`

```sql
SELECT member_id, plan_code, valid_from, valid_to,
       lead(valid_from) OVER (PARTITION BY member_id ORDER BY valid_from) AS next_from
FROM dim_member;
```

```text
member_id | plan_code  | valid_from | valid_to   | next_from
M0000292  | PPO-GOLD   | 1900-01-01 | 2026-11-01 | 2026-11-02
M0000292  | EPO-BRONZE | 2026-11-02 | 2026-11-03 | 2026-11-04
M0000292  | PPO-SILVER | 2026-11-04 | 2026-11-04 | 2026-11-05
M0000292  | EPO-BRONZE | 2026-11-05 | 9999-12-31 | NULL
```

Rule: `next_from = valid_to + 1 day` for every row except the last, and only the last row is current. Tutorial 06 turns this into a test.

## 10. Trends: `LAG()`

```sql
SELECT load_date, received_count,
       received_count - lag(received_count) OVER (ORDER BY load_date) AS change_vs_previous_night
FROM load_audit;
```

A sudden drop in volume is often the first sign that a file was partial or late. Monitoring tools call this a **volume anomaly** check.

## 11. Distribution: share of the total with `SUM() OVER`

```sql
SELECT load_date, reject_reason, count(*) AS n,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY load_date), 1) AS pct_of_night
FROM claims_rejects GROUP BY 1, 2;
```

If the share of `UNKNOWN_MEMBER` jumps from 12% to 90% one night, the member feed probably failed, even though every individual rule "worked".

## Exercise

Write these without looking, then run them with `scripts/run_sql.py`:

1. The five providers with the highest total paid in October 2026.
2. Members who have more than two versions in `dim_member`.
3. For each load_date, the number of claims that were *adjustments* of a claim first received on an earlier night.

<details><summary>Answers</summary>

```sql
-- 1
SELECT p.provider_id, sum(f.paid_amount) AS total
FROM fact_claims f JOIN dim_provider p ON p.provider_key = f.provider_key
WHERE f.service_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY 1 ORDER BY total DESC LIMIT 5;

-- 2
SELECT member_id, count(*) FROM dim_member GROUP BY 1 HAVING count(*) > 2;

-- 3: a row is an adjustment if the same claim_id appeared on an earlier load_date
SELECT s.load_date, count(*) AS adjustments
FROM stg_claims s
WHERE EXISTS (SELECT 1 FROM stg_claims e WHERE e.claim_id = s.claim_id AND e.load_date < s.load_date)
GROUP BY 1 ORDER BY 1;
```

</details>

**Previous:** [02 · Test design](02-test-design.md) · **Next:** [04 · Completeness, accuracy and quality tests](04-quality-tests.md)
