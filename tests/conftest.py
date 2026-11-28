"""Builds the warehouse once per test session, then hands every test a read-only connection.

    pytest                                  clean mode, ETL path (every test should pass)
    pytest --mode defects                   every planted defect on (many tests should fail)
    pytest --defects D03                    one defect on, to see which tests catch it
    pytest --path elt                       the ELT path instead of ETL
The same options can be set with PIPELINE_MODE, PIPELINE_DEFECTS and PIPELINE_PATH.
"""
import os
import sys
from types import SimpleNamespace

import duckdb
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pipeline import config, run  # noqa: E402
from tests.oracle import Oracle   # noqa: E402

CHECKS = os.path.join(ROOT, "sql", "checks")


def pytest_addoption(parser):
    g = parser.getgroup("pipeline")
    g.addoption("--mode", choices=["clean", "defects"], default=os.environ.get("PIPELINE_MODE", "clean"))
    g.addoption("--defects", default=os.environ.get("PIPELINE_DEFECTS"), help="e.g. D01,D07")
    g.addoption("--path", choices=["etl", "elt"], default=os.environ.get("PIPELINE_PATH", "etl"))
    g.addoption("--workdir", default=os.environ.get("PIPELINE_WORKDIR"),
                help="build here instead of a temp folder; write it as --workdir=PATH so pytest "
                     "does not mistake the folder for a test path")


def pytest_report_header(config):
    o = config.option
    return "pipeline: path=%s mode=%s defects=%s" % (o.path, o.mode, o.defects or ("all" if o.mode == "defects" else "none"))


@pytest.fixture(scope="session")
def built(request, tmp_path_factory):
    o = request.config.option
    workdir = o.workdir or str(tmp_path_factory.mktemp("pipeline"))
    active, seconds = run.build(workdir, path=o.path, mode=o.mode, defects=o.defects, log=lambda *a: None)
    return SimpleNamespace(workdir=workdir, path=o.path, defects=active, seconds=seconds)


@pytest.fixture(scope="session")
def db(built):
    con = duckdb.connect(config.warehouse_path(built.workdir), read_only=True)
    yield con
    con.close()


@pytest.fixture(scope="session")
def oracle(built):
    return Oracle(built.workdir)


def query(con, sql, params=None):
    return con.execute(sql, params or []).fetchall()


def scalar(con, sql, params=None):
    return con.execute(sql, params or []).fetchone()[0]


def run_check(con, name, limit=5):
    """Run sql/checks/<name>.sql. Each check returns the BAD rows, so zero rows means pass."""
    with open(os.path.join(CHECKS, name + ".sql"), encoding="utf-8") as f:
        sql = f.read()
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    return rows, cols


def assert_no_rows(con, name):
    rows, cols = run_check(con, name)
    sample = "\n".join("  " + ", ".join("%s=%s" % kv for kv in zip(cols, r)) for r in rows[:5])
    assert not rows, "%s returned %d bad row(s). First rows:\n%s" % (name, len(rows), sample)
