# 09 · Report reconciliation and pipeline performance

> **Goal:** check the numbers users actually see, and check the job finishes inside its time window at a realistic volume.
>
> **Tests:** `tests/test_11_report_reconciliation.py`, `tests/test_12_performance.py` · **Defect:** D10

## Part 1: the report is the product

Users see the dashboard, not `fact_claims`. The guide's answer to Q20 ends with: *then I check the final report or dashboard numbers against a SQL query on the warehouse*.

In this repo the dashboard dataset is `rpt_claims_summary` (also exported as `reports/claims_summary.csv`): paid amount and claim count **by provider, service month and the member's current plan**, plus a `data_as_of` date. On AWS this would be a QuickSight dataset (often imported into SPICE, QuickSight's in-memory store) built on a Redshift query.

| Test | Rule |
|---|---|
| `test_report_matches_the_warehouse_by_provider_and_month` | report totals = `SUM` on `fact_claims`, per provider and month (`sql/checks/report_vs_warehouse.sql`) |
| `test_report_file_matches_the_report_table` | the exported file = the table (what users download = what the dashboard shows) |
| `test_report_grand_total_matches_the_source` | end to end: report total = the oracle's total from the lake files |
| `test_report_uses_each_members_current_plan` | every report row (provider, month, plan) = the oracle's |
| `test_data_as_of_is_the_latest_load` | the "data as of" date is the last load date |

### D10: a report bug with a perfect warehouse

With D10 on, every warehouse test passes, and three report tests fail. Real output:

```text
report_vs_warehouse returned 116 bad row(s).
AssertionError: assert Decimal('28876012.44') == Decimal('25011434.45')
456 report row(s) differ, e.g. (('P00012', '2026-11', 'HMO-SILVER'), expected [1, 2637.85], report [2, 5568.62])
```

The dashboard showed **$28.9 million** for a warehouse that holds **$25.0 million**. If your testing stops at the warehouse, this goes to the client.

Things to check in any dashboard, beyond totals:

- **Filters and defaults:** the default date range, "all providers" really means all.
- **Row-level security:** a user of client A sees none of client B's rows. (One client in this lab; on QuickSight this is done with row-level security rules on the dataset.)
- **Freshness:** "data as of" matches the last successful load; a failed refresh is visible.
- **Rounding and formatting:** the dashboard may round to dollars; reconcile the unrounded value from the dataset.

## Part 2: performance of the pipeline

The guide: *the job completes within its time window at peak volume*. For a nightly batch, the questions are:

- **Duration:** does a full night's load finish before the business needs it (say, by 06:00)?
- **Scalability:** if volume doubles (a new client, month end), does the time roughly double, or explode?
- **The slowest step:** which load or step dominates?

`test_12_performance.py` builds the pipeline at **scale 10 (104,406 received rows over 5 nights)** in a temp folder and asserts it finishes inside a budget. Real results from our laptop run (Windows 11, Python 3.11, DuckDB 1.5.6):

| Path | Rows received | Pipeline time | Rows/s | Slowest single night | Budget |
|---|---|---|---|---|---|
| ETL | 104,406 | 5.8 s | 17,996 | 1.2 s | 120 s |
| ELT | 104,406 | 3.2 s | 32,545 | 0.4 s | 120 s |

These are lab numbers for a laptop and a local database, useful only to compare runs of *this* pipeline. They say nothing about Glue or Redshift performance. The ELT path is faster here because the transform runs inside the database engine; the ETL path loops over rows in Python.

The budget is generous on purpose (120 s) so a slower CI runner does not fail by chance. Tune it:

```powershell
$env:PERF_SCALE="20"; $env:PERF_BUDGET_S="60"; python -m pytest tests/test_12_performance.py -s
```

`-s` shows the line the test prints, for example:

```text
PERFORMANCE {"path": "etl", "scale": 10.0, "rows_received": 104406, "seconds": 5.8, "rows_per_second": 17996, ...}
```

### Making a performance test useful

- **Trend, not a single number.** Save the result of every run (the CI job uploads it as an artifact) and alert on a jump, for example more than 30% slower than the last 10 runs.
- **Same volume, same data.** The fixed seed makes runs comparable.
- **Find the slow step.** `load_audit.duration_s` gives the time per night; inside the job, log the time per step.
- **On AWS:** Glue job run duration and DPU-hours in the job run history and CloudWatch metrics; for Redshift, `SYS_QUERY_HISTORY` (or `STL_QUERY` on provisioned clusters) for slow statements and the `COPY` duration.

## Exercise

1. Run `python -m pytest --defects D10 -q -m "not performance"`. Count the failures. Which test families pass?
2. Run the performance test at scale 20 on both paths and compare the rows per second with the table above. Does the time grow linearly?

<details><summary>Answers</summary>

1. Three failures, all in `test_11_report_reconciliation.py`. Every completeness, reconciliation, uniqueness, validity, referential, transformation, CDC, SCD2, idempotency and schema test passes, because the warehouse is correct.
2. Your numbers will differ by machine. Roughly linear growth (double the rows, about double the time) is healthy; much worse than linear points to something like a row-by-row lookup or a join without a usable key.

</details>

**Previous:** [08 · Schema drift](08-schema-drift.md) · **Next:** [10 · The defect hunt](10-defect-hunt.md)
