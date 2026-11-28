# 01 · Set up and run the pipeline

> **Goal:** run the whole pipeline on your laptop, look inside the lake and the warehouse, and run the tests in clean mode and in defects mode.
>
> **Needs:** Python 3.10 or newer (checked with 3.11). Nothing else, no cloud account, no Docker.

## Install

```powershell
git clone https://github.com/K11-Software-Solutions/etl-elt-data-pipeline-testing
cd etl-elt-data-pipeline-testing
python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt   # duckdb and pytest
```

[DuckDB](https://duckdb.org/) is a database that runs inside Python and stores everything in one file. It speaks normal SQL (very close to PostgreSQL, which Redshift is based on), so the queries you practise here carry over.

## Run the pipeline

```powershell
python -m pipeline all                 # generate the lake, then run the ETL path (clean mode)
```

Output from a real run (the time varies by machine):

```text
Generated the lake in 0.3 s (scale 1.0). Active defects: none
  2026-11-01  schema=OK          received=  2040  loaded=  2000  rejected=   40
  2026-11-02  schema=OK          received=  2100  loaded=  2060  rejected=   40
  2026-11-03  schema=OK          received=  2100  loaded=  2060  rejected=   40
  2026-11-04  schema=OK          received=  2106  loaded=  2066  rejected=   40
  2026-11-05  schema=OK          received=  2100  loaded=  2060  rejected=   40
Pipeline (ETL) finished in 1.9 s.
```

Every night: **received = loaded + rejected**. The 40 rejected rows a night are on purpose: the generator puts bad rows in every file (missing member, bad date, negative amount, unknown member or provider, unknown code, duplicate line) so the pipeline has something to reject.

Other commands:

```powershell
python -m pipeline all --path elt              # the ELT path (load raw, transform in SQL)
python -m pipeline all --mode defects          # all 10 planted defects switched on
python -m pipeline all --defects D05           # just one defect
python -m pipeline rerun --day 2026-11-05      # run one night again
python -m pipeline defects                     # list the defects
python -m pipeline all --scale 10              # 10x the volume (about 100,000 claims)
```

## Look at the lake

```text
lake/
  claims/client=acme/2026/11/01/claims_20261101.csv   ... one file per night
  members/2026/11/01/members_20261101.csv             full member snapshot per night
  providers/providers.csv
  reference/place_of_service_map.csv
  _manifest.json                                      what the generator planted, per day
```

The first lines of a claims file:

```text
claim_id,member_id,provider_id,service_date,place_of_service,paid_amount,received_at,updated_at
C000001173,M0000475,P00037,11/01/2026,11,3114.18,2026-11-01T16:26:10-05:00,2026-11-01 21:26:10
C000001602,M0000398,P00011,10/12/2026,11,1778.37,2026-11-01T22:19:55-05:00,2026-11-02 03:19:55
```

Notice the two timestamp styles: `received_at` is the client's local time with its UTC offset, `updated_at` is UTC. The second claim was received at 22:19 on 1 November in the client's time zone, which is already 2 November in UTC. Tutorial 04 shows why that matters.

## Look at the warehouse

Open the DuckDB file from Python (or install the [DuckDB CLI](https://duckdb.org/docs/installation/) if you prefer):

```powershell
python -c "import duckdb; c = duckdb.connect('warehouse/claims_dw.duckdb', read_only=True); print(c.sql('SELECT load_date, count(*) FROM stg_claims GROUP BY 1 ORDER BY 1'))"
```

Try these:

```sql
SELECT reject_reason, count(*) FROM claims_rejects GROUP BY 1 ORDER BY 2 DESC;
SELECT * FROM load_audit ORDER BY load_date;
SELECT * FROM dim_member WHERE member_id IN (SELECT member_id FROM dim_member GROUP BY 1 HAVING count(*) > 1) ORDER BY member_id, valid_from LIMIT 10;
SELECT * FROM rpt_claims_summary LIMIT 10;
```

## Run the tests

```powershell
python -m pytest                       # clean mode, ETL path: everything should pass
python -m pytest --path elt            # clean mode, ELT path
python -m pytest --mode defects        # every defect on: many tests fail, on purpose
python -m pytest --defects D09 -q      # one defect on: which tests catch it?
python -m pytest -m "not performance"  # skip the scaled-volume performance test
```

Each test session builds its own lake and warehouse in a temporary folder, so tests never touch your `lake/` and `warehouse/` folders. Use `--workdir=some/folder` (with the `=`) to keep the files and look at them afterwards.

Real results from this repo (see `results/sample/summary.md` for the full list):

| Path | Mode | Tests | Passed | Failed |
|---|---|---|---|---|
| ETL | clean | 59 | 59 | 0 |
| ELT | clean | 59 | 59 | 0 |
| ETL | defects | 59 | 28 | 31 |
| ELT | defects | 59 | 28 | 31 |

## Repo map

| Folder | What is in it |
|---|---|
| `pipeline/` | The pipeline: generator, ETL path, ELT path, shared warehouse steps, defect catalogue |
| `contracts/` | The feed contract (expected columns) and the code mapping spec. Tests read these, not the pipeline code |
| `tests/` | pytest suite, one file per test type, plus `oracle.py` (the expected results worked out independently) |
| `sql/checks/` | The reconciliation queries. Each returns the *bad* rows, so zero rows means pass |
| `dbt/` | Optional dbt project with generic and singular tests on the same warehouse |
| `scripts/run_both_modes.py` | Runs clean mode, defects mode and each defect alone; writes `results/sample/` |
| `results/sample/` | Real outputs from those runs |

**Previous:** [00 · Fundamentals](00-fundamentals.md) · **Next:** [02 · Test design for a data pipeline](02-test-design.md)
