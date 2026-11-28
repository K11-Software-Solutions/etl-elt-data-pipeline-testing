-- Uniqueness (guide Q23): a business key must appear once. Redshift does NOT enforce
-- PRIMARY KEY or UNIQUE constraints, so this has to be a test.
SELECT claim_id, count(*) AS copies
FROM fact_claims
GROUP BY claim_id
HAVING count(*) > 1
ORDER BY copies DESC, claim_id;
