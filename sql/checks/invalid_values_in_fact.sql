-- Validity: required columns are filled and values are in range and format.
WITH checked AS (
    SELECT claim_id,
           CASE WHEN claim_id IS NULL OR member_key IS NULL OR provider_key IS NULL OR service_date IS NULL
                     OR paid_amount IS NULL OR service_category IS NULL OR load_date IS NULL
                     OR received_date IS NULL                         THEN 'NULL_IN_REQUIRED_COLUMN'
                WHEN paid_amount < 0                                  THEN 'NEGATIVE_AMOUNT'
                WHEN service_date > load_date                         THEN 'SERVICE_DATE_AFTER_LOAD'
                WHEN service_date < DATE '2020-01-01'                 THEN 'SERVICE_DATE_TOO_OLD'
                WHEN NOT regexp_full_match(claim_id, 'C[0-9]{9}')     THEN 'BAD_CLAIM_ID_FORMAT'
           END AS problem
    FROM fact_claims
)
SELECT claim_id, problem FROM checked WHERE problem IS NOT NULL ORDER BY 1;
