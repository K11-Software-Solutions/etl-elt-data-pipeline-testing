"""Paths and constants shared by the pipeline and the tests."""
import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACTS = os.path.join(ROOT, "contracts")
SQL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql")

# Five nightly loads. 1 Nov 2026 is the day US daylight saving time ends, so every timestamp
# in the lab is US Eastern Standard Time (UTC-5).
DAYS = [dt.date(2026, 11, 1) + dt.timedelta(days=i) for i in range(5)]
CLIENT = "acme"


def lake_dir(workdir):
    return os.path.join(workdir, "lake")


def warehouse_path(workdir):
    return os.path.join(workdir, "warehouse", "claims_dw.duckdb")


def report_path(workdir):
    return os.path.join(workdir, "reports", "claims_summary.csv")


def claims_file(workdir, day):
    return os.path.join(lake_dir(workdir), "claims", "client=%s" % CLIENT, day.strftime("%Y/%m/%d"),
                        "claims_%s.csv" % day.strftime("%Y%m%d"))


def members_file(workdir, day):
    return os.path.join(lake_dir(workdir), "members", day.strftime("%Y/%m/%d"), "members_%s.csv" % day.strftime("%Y%m%d"))


def providers_file(workdir):
    return os.path.join(lake_dir(workdir), "providers", "providers.csv")


def pos_map_file(workdir):
    return os.path.join(lake_dir(workdir), "reference", "place_of_service_map.csv")


def feed_contract():
    with open(os.path.join(CONTRACTS, "claims_feed_v1.json"), encoding="utf-8") as f:
        return json.load(f)


def feed_columns():
    return [c["name"] for c in feed_contract()["columns"]]


def sql_path(p):
    """DuckDB accepts forward slashes on every platform."""
    return p.replace("\\", "/")
