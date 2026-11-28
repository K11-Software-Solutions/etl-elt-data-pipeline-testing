# 06 · Slowly changing dimensions (SCD Type 2)

> **Goal:** understand how a Type 2 dimension keeps history, and test it: one current row per key, no overlaps or gaps, history that matches the source, and facts that point to the right version.
>
> **Tests:** `tests/test_08_scd2.py` · **Defects:** D09 (two current rows), D10 (report fan-out)

## The idea

Members change plans. A report about *last October* should show the plan the member had *in October*. If the warehouse simply overwrote the plan (Type 1), that history would be lost.

**SCD Type 2** keeps every version as its own row:

| member_key | member_id | plan_code | valid_from | valid_to | is_current |
|---|---|---|---|---|---|
| 292 | M0000292 | PPO-GOLD | 1900-01-01 | 2026-11-01 | false |
| 510 | M0000292 | EPO-BRONZE | 2026-11-02 | 2026-11-03 | false |
| 554 | M0000292 | PPO-SILVER | 2026-11-04 | 2026-11-04 | false |
| 570 | M0000292 | EPO-BRONZE | 2026-11-05 | 9999-12-31 | true |

(A real member from the clean-mode warehouse; the data is generated with a fixed seed, so you will see the same rows.)

When the nightly member snapshot shows a change:

1. **Close** the current row: `valid_to = change date - 1 day`, `is_current = false`.
2. **Insert** a new row: `valid_from = change date`, `valid_to = 9999-12-31`, `is_current = true`.

Other SCD types, briefly: **Type 0** never changes; **Type 1** overwrites (no history); **Type 3** keeps the previous value in an extra column; **Type 6** combines 1, 2 and 3.

## The code

`pipeline/warehouse.py`, `load_members_scd2()`:

```sql
-- 1. close the current row of every member whose plan or state changed (D09 skips this step)
UPDATE dim_member SET valid_to = DATE '2026-11-05' - 1, is_current = FALSE
FROM snap s
WHERE dim_member.member_id = s.member_id AND dim_member.is_current
  AND (dim_member.plan_code <> s.plan_code OR dim_member.state <> s.state);

-- 2. insert a new current row for changed and brand-new members
INSERT INTO dim_member
SELECT <next key>, s.member_id, s.plan_code, s.state, <valid_from>, DATE '9999-12-31', TRUE
FROM snap s
WHERE NOT EXISTS (SELECT 1 FROM dim_member x WHERE x.member_id = s.member_id AND x.is_current
                  AND x.plan_code = s.plan_code AND x.state = s.state);
```

Facts are linked to the version that was valid **on the service date** (a point-in-time lookup):

```sql
LEFT JOIN dim_member m ON m.member_id = s.member_id
                      AND s.service_date BETWEEN m.valid_from AND m.valid_to
```

## The tests

| Test | Rule |
|---|---|
| `test_exactly_one_current_row_per_member` | guide Q4D: `GROUP BY member_id HAVING count(*) > 1` on current rows returns nothing |
| `test_versions_have_no_overlaps_or_gaps` | with `LEAD()`: the next version starts exactly the day after this one ends; only the last is current |
| `test_history_matches_the_member_snapshots` | the oracle rebuilds the expected history from the 5 snapshots; compare every version |
| `test_current_row_matches_the_latest_snapshot` | the current row = tonight's snapshot |
| `test_history_rows_are_closed_the_day_before_the_change` | `valid_to = next valid_from - 1` |
| `test_fact_points_to_the_member_version_valid_on_the_service_date` (in `test_06`) | the fact's member version covers its service date |

Also worth testing, though not in this repo: history rows are never *changed* after they are closed (compare yesterday's closed rows with today's), and a re-run on the same snapshot changes nothing (covered by `test_09` for `dim_member`).

## What D09 looks like

With D09 on, step 1 is skipped. Real failures from our run:

```text
scd2_more_than_one_current_row returned 77 bad row(s).
77 member(s) whose current row is not the latest snapshot, e.g.
  ('M0000008', ('HMO-SILVER', 'WI'), [('HMO-SILVER', 'WI'), ('PPO-GOLD', 'WI')])
79 version(s) not closed the day before the next one starts, e.g.
  ('M0000008', valid_to 9999-12-31, next valid_from 2026-11-05)
```

77 members changed plan during the week, and every one of them now has two current rows.

The damage spreads, and how far depends on the path:

- **ELT:** the point-in-time `JOIN` now matches *two* rows for claims after the change, so those claims are loaded twice. `duplicate_claims` returned 23 rows and the fact had 10,029 rows instead of 10,006. Even `loaded + rejected = received` broke, because a join can create rows.
- **ETL:** the Python lookup takes the first matching version, so no duplicates appear, but 9 tests still fail (the SCD tests, plan-on-service-date, and the report tests).

Lesson: a **join that fans out** is one of the most common data bugs. Whenever you join to a dimension, check that the join key is unique on the dimension side *for the rows you are joining*.

## What D10 looks like (the same mistake in the report)

The report shows each claim under the member's **current** plan. To find it, it joins from the fact's member version to the current row of the same member:

```sql
JOIN dim_member h ON h.member_key = f.member_key          -- the version on the fact
JOIN dim_member m ON m.member_id  = h.member_id AND m.is_current   -- D10 forgets "AND m.is_current"
```

Without `is_current`, a member with three versions is counted three times. Real result: the report total was **28,876,012.44** against **25,011,434.45** in the warehouse, 15% too high, while every warehouse test passed. Only the report tests (tutorial 09) caught it.

## Exercise

1. Run `python -m pytest --defects D09 --path elt -q -m "not performance"` and then the same with `--path etl`. Why do more tests fail on ELT?
2. Write a query that lists members whose *plan* changed but whose *state* did not.

<details><summary>Answers</summary>

1. In our run 17 tests failed on ELT and 9 on ETL. The ELT point-in-time join returns both "current" versions, so the claims for those members are duplicated, which also breaks uniqueness, counts and sums. The ETL lookup stops at the first match.
2. 
```sql
SELECT a.member_id, a.plan_code AS old_plan, b.plan_code AS new_plan, b.valid_from
FROM dim_member a
JOIN dim_member b ON b.member_id = a.member_id AND b.valid_from = a.valid_to + 1
WHERE a.plan_code <> b.plan_code AND a.state = b.state;
```

</details>

**Previous:** [05 · Incremental and CDC](05-incremental-cdc.md) · **Next:** [07 · Idempotency and re-runs](07-idempotency.md)
