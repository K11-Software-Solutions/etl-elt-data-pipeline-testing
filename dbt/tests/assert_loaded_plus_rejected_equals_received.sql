-- received = loaded + rejected for the latest run of every load_date, and staging holds every received row.
with a as (
    select *, row_number() over (partition by load_date order by finished_at desc) as rn
    from {{ source('dw', 'load_audit') }}
),
s as (select load_date, count(*) as stg_count from {{ source('dw', 'stg_claims') }} group by 1)
select a.load_date, a.received_count, a.loaded_count, a.rejected_count, s.stg_count
from a left join s on s.load_date = a.load_date
where a.rn = 1
  and (a.received_count <> a.loaded_count + a.rejected_count or a.received_count is distinct from s.stg_count)
