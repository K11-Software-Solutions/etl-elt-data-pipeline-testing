-- An ELT model built by dbt inside the warehouse: paid amount by provider and service month.
-- It is the "SQL truth" that the dashboard dataset is reconciled against (tests/assert_report_matches_warehouse.sql).
select
    p.provider_id,
    p.provider_name,
    strftime(f.service_date, '%Y-%m') as service_month,
    count(*)                          as claim_count,
    sum(f.paid_amount)                as total_paid
from {{ source('dw', 'fact_claims') }} f
join {{ source('dw', 'dim_provider') }} p on p.provider_key = f.provider_key
group by all
