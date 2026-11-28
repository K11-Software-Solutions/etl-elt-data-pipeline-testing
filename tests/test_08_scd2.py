"""SCD Type 2 on dim_member: history is kept, exactly one current row, no overlaps or gaps."""
import datetime as dt

from tests.conftest import assert_no_rows, query


def test_exactly_one_current_row_per_member(db):
    assert_no_rows(db, "scd2_more_than_one_current_row")


def test_versions_have_no_overlaps_or_gaps(db):
    assert_no_rows(db, "scd2_overlaps_and_gaps")


def test_history_matches_the_member_snapshots(db, oracle):
    actual = {}
    for mid, plan, state, vf, vt in query(db, "SELECT member_id, plan_code, state, valid_from, valid_to "
                                              "FROM dim_member ORDER BY member_id, valid_from, member_key"):
        actual.setdefault(mid, []).append([plan, state, vf, vt])
    expected = {m: h for m, h in oracle.member_history.items()}
    bad = [(m, expected[m], actual.get(m)) for m in expected if actual.get(m) != expected[m]]
    assert not bad, "%d member(s) with the wrong history, (member, expected, actual) e.g. %s" % (len(bad), bad[:2])


def test_current_row_matches_the_latest_snapshot(db, oracle):
    latest = oracle.snapshots[oracle.days[-1]]
    current = {}
    for mid, plan, state in query(db, "SELECT member_id, plan_code, state FROM dim_member WHERE is_current"):
        current.setdefault(mid, set()).add((plan, state))
    bad = [(m, latest[m], sorted(current.get(m, []))) for m in latest if current.get(m) != {latest[m]}]
    assert not bad, "%d member(s) whose current row is not the latest snapshot, e.g. %s" % (len(bad), bad[:3])


def test_history_rows_are_closed_the_day_before_the_change(db):
    rows = query(db, """SELECT a.member_id, a.valid_to, b.valid_from FROM dim_member a
                        JOIN dim_member b ON b.member_id = a.member_id AND b.valid_from > a.valid_from
                        WHERE NOT EXISTS (SELECT 1 FROM dim_member c WHERE c.member_id = a.member_id
                                          AND c.valid_from > a.valid_from AND c.valid_from < b.valid_from)""")
    bad = [r for r in rows if r[1] != r[2] - dt.timedelta(days=1)]
    assert not bad, "%d version(s) not closed the day before the next one starts, e.g. %s" % (len(bad), bad[:3])
