-- SCD Type 2 lookup: each fact must point to the member version that was valid on its service_date.
SELECT f.claim_id, f.service_date, m.member_id, m.valid_from, m.valid_to
FROM fact_claims f
JOIN dim_member m ON m.member_key = f.member_key
WHERE f.service_date NOT BETWEEN m.valid_from AND m.valid_to
ORDER BY 1;
