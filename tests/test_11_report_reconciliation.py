"""Report vs warehouse: the dashboard dataset (QuickSight stand-in) must agree with SQL on the warehouse
and with the source. Users see the dashboard, not the table."""
import csv
from collections import defaultdict
from decimal import Decimal

from pipeline import config
from tests.conftest import assert_no_rows, scalar


def test_report_matches_the_warehouse_by_provider_and_month(db):
    assert_no_rows(db, "report_vs_warehouse")


def test_report_file_matches_the_report_table(built, db):
    with open(config.report_path(built.workdir), newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == scalar(db, "SELECT count(*) FROM rpt_claims_summary")
    assert sum(Decimal(r["total_paid"]) for r in rows) == scalar(db, "SELECT sum(total_paid) FROM rpt_claims_summary")


def test_report_grand_total_matches_the_source(db, oracle):
    assert scalar(db, "SELECT sum(total_paid) FROM rpt_claims_summary") == oracle.total_paid()


def test_report_uses_each_members_current_plan(db, oracle):
    expected = defaultdict(lambda: [0, Decimal("0")])
    for c in oracle.claims.values():
        k = (c["provider_id"], c["service_date"].strftime("%Y-%m"), oracle.current_plan(c["member_id"]))
        expected[k][0] += 1
        expected[k][1] += c["paid_amount"]
    actual = {(p, m, plan): [n, paid] for p, m, plan, n, paid in db.execute(
        "SELECT provider_id, service_month, current_plan_code, claim_count, total_paid FROM rpt_claims_summary").fetchall()}
    bad = [(k, expected.get(k), actual.get(k)) for k in set(expected) | set(actual) if expected.get(k) != actual.get(k)]
    assert not bad, "%d report row(s) differ, (key, expected, report) e.g. %s" % (len(bad), bad[:3])


def test_data_as_of_is_the_latest_load(db, oracle):
    assert scalar(db, "SELECT min(data_as_of) FROM rpt_claims_summary") == oracle.days[-1]
