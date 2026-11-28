-- Sum reconciliation (guide Q4C, adapted): paid amount and claim count per provider, staging vs warehouse.
-- Staging holds every received row, so first keep the accepted rows (not rejected), then only the
-- LATEST version of each claim (ROW_NUMBER: the "latest row per key" pattern).
WITH accepted AS (
    SELECT s.*
    FROM stg_claims s
    LEFT JOIN claims_rejects r
           ON r.load_date = s.load_date AND r.source_file = s.source_file AND r.source_row = s.source_row
    WHERE r.claim_id IS NULL
),
latest AS (
    SELECT *, row_number() OVER (PARTITION BY claim_id ORDER BY updated_at DESC, load_date DESC, source_row) AS rn
    FROM accepted
),
src AS (
    SELECT provider_id, sum(paid_amount) AS src_total, count(*) AS src_claims
    FROM latest WHERE rn = 1 GROUP BY 1
),
tgt AS (
    SELECT p.provider_id, sum(f.paid_amount) AS tgt_total, count(*) AS tgt_claims
    FROM fact_claims f LEFT JOIN dim_provider p ON p.provider_key = f.provider_key GROUP BY 1
)
SELECT coalesce(src.provider_id, tgt.provider_id) AS provider_id, src_total, tgt_total, src_claims, tgt_claims
FROM src FULL OUTER JOIN tgt ON tgt.provider_id IS NOT DISTINCT FROM src.provider_id
WHERE src_total IS DISTINCT FROM tgt_total OR src_claims IS DISTINCT FROM tgt_claims
ORDER BY 1;
