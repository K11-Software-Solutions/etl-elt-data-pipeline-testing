-- Referential integrity: facts whose provider_key has no row in dim_provider.
SELECT f.claim_id, f.provider_key
FROM fact_claims f
LEFT JOIN dim_provider p ON p.provider_key = f.provider_key
WHERE p.provider_key IS NULL
ORDER BY 1;
