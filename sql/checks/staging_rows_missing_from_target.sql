-- Completeness (guide Q4B): staging rows that reached neither the warehouse nor the reject table.
-- A row like this was silently dropped somewhere in the pipeline.
SELECT s.load_date, s.claim_id, s.source_file, s.source_row
FROM stg_claims s
LEFT JOIN fact_claims f    ON f.claim_id = s.claim_id
LEFT JOIN claims_rejects r ON r.load_date = s.load_date AND r.source_file = s.source_file AND r.source_row = s.source_row
WHERE f.claim_id IS NULL
  AND r.claim_id IS NULL
ORDER BY 1, 2;
