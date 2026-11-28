-- Transformation rule: service_category must follow the place-of-service reference mapping.
SELECT f.claim_id, f.place_of_service, f.service_category AS loaded, r.service_category AS expected
FROM fact_claims f
LEFT JOIN ref_place_of_service r ON r.pos_code = f.place_of_service
WHERE f.service_category IS DISTINCT FROM r.service_category
ORDER BY 1;
