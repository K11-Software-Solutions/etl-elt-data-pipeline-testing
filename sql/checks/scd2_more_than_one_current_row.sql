-- SCD Type 2 (guide Q4D): exactly one current row per member.
SELECT member_id, count(*) AS current_rows
FROM dim_member
WHERE is_current = TRUE
GROUP BY member_id
HAVING count(*) > 1
ORDER BY 1;
