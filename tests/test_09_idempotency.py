"""Idempotent re-runs: running the same load again (the scheduler fired twice, or an operator re-ran
a failed night) must leave every business table exactly as it was."""
import shutil

import duckdb
import pytest

from pipeline import config, run

TABLES = ["stg_claims", "claims_rejects", "fact_claims", "dim_member", "dim_provider", "rpt_claims_summary"]


def fingerprint(workdir):
    """Row count plus an order-independent checksum of every row, per table."""
    con = duckdb.connect(config.warehouse_path(workdir), read_only=True)
    try:
        return {t: con.execute("SELECT count(*), md5(coalesce(string_agg(CAST(x AS VARCHAR), '|' ORDER BY CAST(x AS VARCHAR)), '')) "
                               "FROM %s x" % t).fetchone() for t in TABLES}
    finally:
        con.close()


@pytest.fixture(scope="module")
def rerun_result(built, tmp_path_factory):
    copy = tmp_path_factory.mktemp("rerun") / "work"
    shutil.copytree(built.workdir, copy)
    before = fingerprint(str(copy))
    last_day = config.DAYS[-1]
    run.run(str(copy), path=built.path, defects=built.defects, days=[last_day], rerun=True, log=lambda *a: None)
    return before, fingerprint(str(copy))


@pytest.mark.parametrize("table", TABLES)
def test_rerun_of_the_last_load_changes_nothing(rerun_result, table):
    before, after = rerun_result
    assert after[table] == before[table], "%s changed after a re-run: %d rows before, %d after" % (
        table, before[table][0], after[table][0])
