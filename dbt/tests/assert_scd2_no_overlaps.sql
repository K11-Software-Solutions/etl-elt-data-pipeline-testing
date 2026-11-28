-- Each member version must end the day before the next one starts; older versions are not current.
with h as (
    select member_id, valid_from, valid_to, is_current,
           lead(valid_from) over (partition by member_id order by valid_from, member_key) as next_from
    from {{ source('dw', 'dim_member') }}
)
select * from h
where next_from is not null and (next_from <> valid_to + 1 or is_current)
