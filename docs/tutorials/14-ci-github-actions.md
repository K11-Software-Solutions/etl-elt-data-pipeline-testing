# 14 · CI with GitHub Actions

> **Goal:** run the data tests on every push and pull request, and prove in CI that the tests can actually fail.
>
> **File:** `.github/workflows/data-pipeline-tests.yml`

## What the workflow does

| Job | Runs | Passes when |
|---|---|---|
| **Clean mode (etl)** and **(elt)** | `pytest --path <path> --mode clean` (all 59 tests, including the scaled performance test) | every test passes |
| **dbt tests (ELT warehouse)** | `python -m pipeline all --path elt`, then `dbt build --profiles-dir .` | every dbt test passes |
| **Defects mode must fail (etl)** and **(elt)** | `pytest --mode defects -m "not performance"` | pytest exits with code 1 (tests failed). If defects mode *passes*, the job fails |

The last job is the unusual one. A test suite that never fails is worthless, and a change that accidentally weakens a test (a typo in a query, an `assert` that compares a value with itself) would not be noticed in clean mode. Running the planted defects in CI is a cheap form of **mutation testing**: it proves on every commit that the tests still catch real bugs.

```yaml
- name: Run the tests with every defect switched on (failures expected)
  run: |
    set +e
    python -m pytest --path ${{ matrix.path }} --mode defects -m "not performance" -q -p no:cacheprovider | tee defects.txt
    code=${PIPESTATUS[0]}
    if [ "$code" -eq 0 ]; then echo "Defects mode passed, so the tests did NOT catch the planted defects."; exit 1; fi
    if [ "$code" -ne 1 ]; then echo "pytest exit code $code means an error, not test failures."; exit 1; fi
```

pytest's exit codes: 0 all passed, 1 some tests failed, 2 interrupted, 3 internal error, 4 usage error, 5 no tests collected. Only 1 is the expected result here.

## Reports and artifacts

- Each clean job writes a **JUnit XML** file (`--junitxml`), which many CI tools and test dashboards can read, and the performance result as JSON.
- A short summary (tests, failures, rows per second) is written to the job's **summary page** through `$GITHUB_STEP_SUMMARY`.
- Everything in `results/` is uploaded as an **artifact** for 14 days.

## Triggers

- `push` to `main` and every `pull_request`: the quality gate.
- `workflow_dispatch`: run by hand from the Actions tab, with an input to change the performance-test volume.

You could add a nightly `schedule:` to run at a larger scale, the way a performance trend job would.

## In a real data team

The same structure works with a real warehouse:

1. **On a pull request:** unit tests for transform code, plus the pipeline on a small fixed dataset in a disposable schema (or a local engine like this one). Fast feedback.
2. **After deploy to a test environment:** run the job on a realistic dataset, then the reconciliation suite against the test warehouse.
3. **In production, every night:** the same checks as monitors, with alerts (CloudWatch alarms, Glue Data Quality results to EventBridge, dbt source freshness). A failing check should stop the dashboard refresh rather than publish wrong numbers.

**Previous:** [13 · PHI-aware test data](13-phi-hipaa-test-data.md) · **Next:** [15 · Interview Q&A and SQL cheat sheet](15-interview-qa-and-sql-cheat-sheet.md)
