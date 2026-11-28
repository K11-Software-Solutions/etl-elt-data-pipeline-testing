-- Referential integrity (guide Q4D): facts whose member_key has no row in dim_member.
-- A NULL key is an orphan too: the LEFT JOIN finds no match for it.
SELECT f.claim_id, f.member_key
FROM fact_claims f
LEFT JOIN dim_member m ON m.member_key = f.member_key
WHERE m.member_key IS NULL
ORDER BY 1;
