-- A singular dbt test is a query that returns the bad rows. dbt fails the test if any row comes back.
select member_id, count(*) as current_rows
from {{ source('dw', 'dim_member') }}
where is_current
group by member_id
having count(*) > 1
