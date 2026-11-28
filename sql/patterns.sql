-- SQL reconciliation patterns used in tutorial 03. Every query runs against the warehouse this repo builds:
--   python -m pipeline all
--   python scripts/run_sql.py sql/patterns.sql
-- Queries are separated by a line that starts with "-- ##" (the runner prints each result).

-- ## 1. Row counts for one load date: source vs target vs rejects (guide Q4A)
SELECT
  (SELECT count(*) FROM stg_claims     WHERE load_date = DATE '2026-11-03') AS source_count,
  (SELECT count(*) FROM claims_rejects WHERE load_date = DATE '2026-11-03') AS rejected_count,
  (SELECT loaded_count FROM load_audit WHERE load_date = DATE '2026-11-03' ORDER BY finished_at DESC LIMIT 1) AS loaded_count;

-- ## 2. Rows in staging that reached neither the target nor the rejects (guide Q4B): LEFT JOIN ... IS NULL
SELECT s.claim_id, s.load_date
FROM stg_claims s
LEFT JOIN fact_claims f    ON f.claim_id = s.claim_id
LEFT JOIN claims_rejects r ON r.load_date = s.load_date AND r.source_row = s.source_row AND r.source_file = s.source_file
WHERE f.claim_id IS NULL AND r.claim_id IS NULL;

-- ## 3. Duplicates on a business key: GROUP BY ... HAVING (guide Q23)
SELECT claim_id, count(*) AS copies
FROM fact_claims
GROUP BY claim_id
HAVING count(*) > 1;

-- ## 4. The duplicate lines inside one source file, with every copy listed: COUNT(*) OVER (PARTITION BY ...)
SELECT claim_id, source_row, paid_amount, count(*) OVER (PARTITION BY claim_id) AS copies_in_file
FROM stg_claims
WHERE load_date = DATE '2026-11-03'
QUALIFY count(*) OVER (PARTITION BY claim_id) > 1
ORDER BY claim_id, source_row
LIMIT 10;

-- ## 5. Orphans: facts whose dimension row does not exist (guide Q4D)
SELECT f.claim_id, f.member_key
FROM fact_claims f
LEFT JOIN dim_member m ON m.member_key = f.member_key
WHERE m.member_key IS NULL;

-- ## 6. Orphans the other way: claims in staging for members we have never heard of
SELECT s.claim_id, s.member_id
FROM stg_claims s
WHERE s.member_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM dim_member m WHERE m.member_id = s.member_id)
LIMIT 10;

-- ## 7. Latest row per key: ROW_NUMBER() (the newest version of each claim in staging)
SELECT claim_id, load_date, paid_amount, updated_at
FROM (
  SELECT s.*, row_number() OVER (PARTITION BY claim_id ORDER BY updated_at DESC, load_date DESC) AS rn
  FROM stg_claims s
) t
WHERE rn = 1 AND claim_id IN (SELECT claim_id FROM stg_claims GROUP BY 1 HAVING count(DISTINCT load_date) > 1)
ORDER BY claim_id
LIMIT 10;

-- ## 8. Sum reconciliation by month: source (latest accepted version) vs warehouse
WITH latest AS (
  SELECT s.*, row_number() OVER (PARTITION BY s.claim_id ORDER BY s.updated_at DESC, s.load_date DESC, s.source_row) AS rn
  FROM stg_claims s
  LEFT JOIN claims_rejects r ON r.load_date = s.load_date AND r.source_row = s.source_row AND r.source_file = s.source_file
  WHERE r.claim_id IS NULL
),
src AS (SELECT strftime(service_date, '%Y-%m') AS month, sum(paid_amount) AS src_total FROM latest WHERE rn = 1 GROUP BY 1),
tgt AS (SELECT strftime(service_date, '%Y-%m') AS month, sum(paid_amount) AS tgt_total FROM fact_claims GROUP BY 1)
SELECT coalesce(src.month, tgt.month) AS month, src_total, tgt_total, tgt_total - src_total AS difference
FROM src FULL OUTER JOIN tgt ON tgt.month = src.month
ORDER BY 1;

-- ## 9. Set difference: rows in one table and not the other (EXCEPT; Redshift also supports MINUS)
SELECT claim_id FROM stg_claims WHERE load_date = DATE '2026-11-05'
EXCEPT
SELECT claim_id FROM fact_claims
EXCEPT
SELECT claim_id FROM claims_rejects WHERE load_date = DATE '2026-11-05';

-- ## 10. SCD Type 2: more than one current row per member (guide Q4D)
SELECT member_id, count(*) AS current_rows
FROM dim_member
WHERE is_current = TRUE
GROUP BY member_id
HAVING count(*) > 1;

-- ## 11. SCD Type 2: look at the next version with LEAD() to find overlaps and gaps
SELECT member_id, plan_code, valid_from, valid_to,
       lead(valid_from) OVER (PARTITION BY member_id ORDER BY valid_from) AS next_from
FROM dim_member
WHERE member_id IN (SELECT member_id FROM dim_member GROUP BY 1 HAVING count(*) > 2)
ORDER BY member_id, valid_from
LIMIT 9;

-- ## 12. Day-over-day change with LAG(): a sudden drop in volume is often the first sign of trouble
SELECT load_date, received_count,
       received_count - lag(received_count) OVER (ORDER BY load_date) AS change_vs_previous_night
FROM load_audit
ORDER BY load_date;

-- ## 13. Distribution check: share of each reject reason per night
SELECT load_date, reject_reason, count(*) AS n,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY load_date), 1) AS pct_of_night
FROM claims_rejects
GROUP BY 1, 2
ORDER BY 1, 3 DESC
LIMIT 14;

-- ## 14. Field-by-field comparison of one sample claim across layers
SELECT 'staging' AS layer, claim_id, paid_amount, service_date, place_of_service AS code FROM stg_claims WHERE claim_id = (SELECT min(claim_id) FROM fact_claims)
UNION ALL
SELECT 'warehouse', claim_id, paid_amount, service_date, service_category FROM fact_claims WHERE claim_id = (SELECT min(claim_id) FROM fact_claims);
