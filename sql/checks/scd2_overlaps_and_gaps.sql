-- SCD Type 2: each version must start the day after the previous one ends (no overlap, no gap),
-- an older version must not be current, and the latest version must be current and open-ended.
-- LEAD() looks at the next version of the same member.
WITH h AS (
    SELECT member_id, member_key, valid_from, valid_to, is_current,
           lead(valid_from) OVER (PARTITION BY member_id ORDER BY valid_from, member_key) AS next_from
    FROM dim_member
)
SELECT member_id, member_key, valid_from, valid_to, next_from, is_current,
       CASE WHEN next_from IS NOT NULL AND next_from <= valid_to    THEN 'OVERLAP'
            WHEN next_from IS NOT NULL AND next_from > valid_to + 1 THEN 'GAP'
            WHEN next_from IS NOT NULL AND is_current               THEN 'OLD_VERSION_STILL_CURRENT'
            ELSE 'LATEST_NOT_CURRENT_OR_CLOSED'
       END AS problem
FROM h
WHERE (next_from IS NOT NULL AND (next_from <> valid_to + 1 OR is_current))
   OR (next_from IS NULL AND (NOT is_current OR valid_to <> DATE '9999-12-31'))
ORDER BY 1, 3;
