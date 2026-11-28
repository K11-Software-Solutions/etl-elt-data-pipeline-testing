-- Completeness (guide Q4A): for the latest run of each load_date, received = loaded + rejected,
-- staging holds exactly the received rows, and the reject table holds exactly the rejected rows.
WITH a AS (
    SELECT *, row_number() OVER (PARTITION BY load_date ORDER BY finished_at DESC) AS rn FROM load_audit
),
s AS (SELECT load_date, count(*) AS stg_count FROM stg_claims GROUP BY 1),
r AS (SELECT load_date, count(*) AS rejects_in_table FROM claims_rejects GROUP BY 1)
SELECT a.load_date, a.received_count, a.loaded_count, a.rejected_count, s.stg_count, r.rejects_in_table
FROM a
LEFT JOIN s ON s.load_date = a.load_date
LEFT JOIN r ON r.load_date = a.load_date
WHERE a.rn = 1
  AND (   a.received_count <> a.loaded_count + a.rejected_count
       OR a.received_count IS DISTINCT FROM s.stg_count
       OR a.rejected_count IS DISTINCT FROM coalesce(r.rejects_in_table, 0))
ORDER BY 1;
