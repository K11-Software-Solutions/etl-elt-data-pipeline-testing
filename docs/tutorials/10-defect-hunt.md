# 10 · The defect hunt

> **Goal:** find ten planted bugs from test failures alone, the way you would in a real investigation, and then check your answers against the defect matrix.
>
> **Time:** 1–2 hours. Try it before reading `pipeline/defects.py`.

## The rules

1. Do **not** open `pipeline/defects.py` or search the code for `"D0"` yet.
2. Switch on every defect: `python -m pytest --mode defects -m "not performance"`.
3. For each failing test, read the message, query the warehouse, and write down: *what is wrong, which layer it happens in, and what the root cause probably is*.
4. Keep the warehouse to query: `python -m pytest --mode defects --workdir=hunt -m "not performance"`, then `python scripts/run_sql.py sql/patterns.sql --db hunt/warehouse/claims_dw.duckdb`.

## A playbook for each failure

The same steps as the AWS troubleshooting answer in the guide (Part 6), applied to tables:

1. **Locate the layer.** Is the problem already in the lake file, in staging, in the fact, or only in the report? Compare the same claim across layers (pattern 14 in `sql/patterns.sql`).
2. **Measure it.** How many rows? Which nights? Which providers, codes, members? A defect that hits exactly one code, or only evening timestamps, or only members with history, tells you a lot.
3. **Find one example and follow it.** Take one bad `claim_id` and look at its source line, staging row, reject row, fact row.
4. **Name the rule that was broken**, in the words of the mapping spec.
5. **Suggest the test or alarm** that would catch it next time, and where it should run.

## Symptoms to look for

| You see | Ask yourself |
|---|---|
| Fact count higher than accepted claims | duplicates loaded? a join that fans out? |
| Fact count lower, no new rejects | rows dropped silently: a filter? a watermark? |
| Counts all fine, totals slightly off | rounding, float, truncation |
| One category too big, another too small | a code mapping |
| Dates off by one day for some rows | time zone, or an inclusive/exclusive boundary |
| Many rejects with one reason on one night | the file changed (schema drift) or a reference feed failed |
| Tables grow after a re-run | partition not replaced; append instead of merge |
| Report differs, warehouse fine | the report's own SQL: joins, filters |

## Check your answers

![Failing tests per test family for each defect, from a real run](../images/defect_matrix.png)

Each row above is a separate run with **only that defect on** (`scripts/run_both_modes.py`). Every one of the ten defects was caught by at least one test on both paths. The full list of failing tests per defect is in `results/sample/defect_matrix.md`.

<details><summary>Answers: the ten defects</summary>

| Id | Defect | Layer | Typical first clue | Tests that caught it (ETL / ELT) |
|---|---|---|---|---|
| D01 | De-duplication skipped | transform | `duplicate_claims` returns rows; reject counts lower than spec | 9 / 9 |
| D02 | Orphans loaded with NULL keys | transform | `orphan_fact_*` return rows; NULL keys | 11 / 11 |
| D03 | POS 23 mapped to URGENT_CARE | transform | only the two mapping tests fail | 2 / 2 |
| D04 | received_date from UTC | transform | 3,007 claims one day late | 1 / 1 |
| D05 | float + truncation on amounts | transform | counts fine, total $6.30 short | 7 / 7 |
| D06 | incremental filter on `updated_at` | extract | 6 staged rows neither loaded nor rejected | 11 / 11 |
| D07 | no schema check, positional read | extract | night 4: 0 loaded (ETL); header ≠ contract | 12 / 2 |
| D08 | partition not replaced on re-run | load | staging 10,446 → 12,546 after a re-run | 2 / 2 |
| D09 | SCD2 old row not closed | dimension | 77 members with two current rows | 9 / 17 |
| D10 | report join without `is_current` | report | report $28.9M vs warehouse $25.0M | 3 / 3 |

Interesting differences between the paths:

- **D07** hurts only the ETL path's data, because the ELT path reads the CSV by column name. The schema tests still fail on both, which is right: the change should be noticed either way.
- **D09** does more damage on ELT, because the SQL point-in-time join returns both "current" rows and duplicates the claims. The Python lookup in the ETL path stops at the first match.

</details>

## What makes these tests good at catching bugs

Looking at the matrix:

- **Narrow tests point to the cause.** D03 and D04 fail exactly one family (transformation rules). When only those fail, you know where to look.
- **Broad tests are the safety net.** The completeness and sum tests together catch six of the ten defects (D01, D02, D05, D06, D07, D09) on at least one path. They don't tell you *why*, but they rarely miss *that* something is wrong.
- **Some defects are caught by only one family.** D08 only by the re-run test, D10 only by the report tests. Without those two test files, two real bugs would reach production with every other test green.

## Exercise: plant your own defect

Pick one and add it to the pipeline behind a new id (`D11`) in `pipeline/defects.py`, then check which tests catch it. If none do, write the missing test.

- The job silently drops rows where `place_of_service` is `02` (telehealth).
- `service_date` is parsed as `DD/MM/YYYY` (dates after the 12th fail, earlier ones are swapped).
- Rejected rows are written without a reason.
- The watermark is updated *before* the load, and the load then fails halfway.

**Previous:** [09 · Report and performance](09-report-and-performance.md) · **Next:** [11 · Data quality tools](11-data-quality-tools.md)
