"""Transformation rules: code mappings, dates and lookups follow the mapping spec, field by field."""
from tests.conftest import assert_no_rows, query


def _compare(db, oracle, column):
    rows = query(db, "SELECT claim_id, %s FROM fact_claims" % column)
    bad = [(cid, oracle.claims[cid][column], v) for cid, v in rows if cid in oracle.claims and oracle.claims[cid][column] != v]
    return bad, len(rows)


def test_service_category_follows_the_reference_table(db):
    assert_no_rows(db, "service_category_mapping")


def test_service_category_follows_the_mapping_spec(db, oracle):
    bad, n = _compare(db, oracle, "service_category")
    assert not bad, "%d of %d claims mapped wrongly, (claim, expected, loaded) e.g. %s" % (len(bad), n, bad[:5])


def test_received_date_is_the_clients_local_date(db, oracle):
    # Rule: received_at 2026-11-03T21:15:00-05:00 was received on 3 Nov (local), even though it is 4 Nov in UTC.
    bad, n = _compare(db, oracle, "received_date")
    assert not bad, "%d of %d claims have the wrong received_date, e.g. %s" % (len(bad), n, bad[:5])


def test_service_date_is_parsed_from_mm_dd_yyyy(db, oracle):
    bad, n = _compare(db, oracle, "service_date")
    assert not bad, "%d of %d claims have the wrong service_date, e.g. %s" % (len(bad), n, bad[:5])


def test_fact_points_to_the_member_version_valid_on_the_service_date(db):
    assert_no_rows(db, "fact_member_version_not_valid_on_service_date")


def test_member_plan_on_the_fact_is_the_plan_on_the_service_date(db, oracle):
    rows = query(db, """SELECT f.claim_id, m.member_id, m.plan_code FROM fact_claims f
                        JOIN dim_member m ON m.member_key = f.member_key""")
    bad = [(cid, mid, oracle.plan_at(mid, oracle.claims[cid]["service_date"]), plan) for cid, mid, plan in rows
           if cid in oracle.claims and oracle.plan_at(mid, oracle.claims[cid]["service_date"]) != plan]
    assert not bad, "%d claim(s) linked to the wrong plan, (claim, member, expected, got) e.g. %s" % (len(bad), bad[:5])
