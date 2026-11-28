-- Staging rows that reached neither the fact table nor the reject table.
select s.load_date, s.claim_id, s.source_row
from {{ source('dw', 'stg_claims') }} s
left join {{ source('dw', 'fact_claims') }} f on f.claim_id = s.claim_id
left join {{ source('dw', 'claims_rejects') }} r
       on r.load_date = s.load_date and r.source_file = s.source_file and r.source_row = s.source_row
where f.claim_id is null and r.claim_id is null
