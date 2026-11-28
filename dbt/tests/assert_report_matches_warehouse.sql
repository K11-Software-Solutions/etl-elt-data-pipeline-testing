-- The dashboard dataset must match the dbt gold model by provider and month.
with rpt as (
    select provider_id, service_month, sum(claim_count) as claims, sum(total_paid) as paid
    from {{ source('dw', 'rpt_claims_summary') }} group by 1, 2
)
select coalesce(r.provider_id, g.provider_id) as provider_id, coalesce(r.service_month, g.service_month) as service_month,
       r.claims as report_claims, g.claim_count as model_claims, r.paid as report_paid, g.total_paid as model_paid
from rpt r
full outer join {{ ref('gold_paid_by_provider_month') }} g
  on g.provider_id = r.provider_id and g.service_month = r.service_month
where r.claims is distinct from g.claim_count or r.paid is distinct from g.total_paid
