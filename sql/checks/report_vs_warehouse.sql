-- Report reconciliation: the dashboard dataset (rpt_claims_summary) must match the warehouse,
-- by provider and service month. Users see the report, not the table.
WITH rpt AS (
    SELECT provider_id, service_month, sum(claim_count) AS claims, sum(total_paid) AS paid
    FROM rpt_claims_summary GROUP BY 1, 2
),
dw AS (
    SELECT p.provider_id, strftime(f.service_date, '%Y-%m') AS service_month,
           count(*) AS claims, sum(f.paid_amount) AS paid
    FROM fact_claims f LEFT JOIN dim_provider p ON p.provider_key = f.provider_key
    GROUP BY 1, 2
)
SELECT coalesce(rpt.provider_id, dw.provider_id) AS provider_id,
       coalesce(rpt.service_month, dw.service_month) AS service_month,
       rpt.claims AS report_claims, dw.claims AS warehouse_claims, rpt.paid AS report_paid, dw.paid AS warehouse_paid
FROM rpt FULL OUTER JOIN dw
  ON rpt.provider_id IS NOT DISTINCT FROM dw.provider_id AND rpt.service_month = dw.service_month
WHERE rpt.claims IS DISTINCT FROM dw.claims OR rpt.paid IS DISTINCT FROM dw.paid
ORDER BY 1, 2;
