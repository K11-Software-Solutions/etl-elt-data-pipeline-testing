"""Completeness: nothing is lost and nothing is invented between the lake file and the warehouse."""
from collections import Counter

from tests.conftest import assert_no_rows, query, scalar


def test_staging_row_count_matches_each_lake_file(db, oracle):
    staged = dict(query(db, "SELECT load_date, count(*) FROM stg_claims GROUP BY 1"))
    problems = {d.isoformat(): (n, staged.get(d)) for d, n in oracle.received.items() if staged.get(d) != n}
    assert not problems, "load_date: (rows in lake file, rows in stg_claims) -> %s" % problems


def test_loaded_plus_rejected_equals_received(db):
    assert_no_rows(db, "audit_counts_do_not_balance")


def test_no_staging_row_is_silently_dropped(db):
    assert_no_rows(db, "staging_rows_missing_from_target")


def test_warehouse_holds_exactly_the_expected_claims(db, oracle):
    loaded = {r[0] for r in query(db, "SELECT DISTINCT claim_id FROM fact_claims")}
    expected = set(oracle.claims)
    missing, extra = sorted(expected - loaded), sorted(loaded - expected)
    assert not missing and not extra, "missing %d (e.g. %s), unexpected %d (e.g. %s)" % (
        len(missing), missing[:5], len(extra), extra[:5])


def test_reject_reasons_match_the_mapping_spec(db, oracle):
    actual = {}
    for d, reason, n in query(db, "SELECT load_date, reject_reason, count(*) FROM claims_rejects GROUP BY 1, 2"):
        actual.setdefault(d, Counter())[reason] = n
    diffs = {d.isoformat(): {"expected": dict(oracle.rejects[d]), "actual": dict(actual.get(d, {}))}
             for d in oracle.days if actual.get(d, Counter()) != oracle.rejects[d]}
    assert not diffs, diffs


def test_fact_row_count_equals_distinct_accepted_claims(db, oracle):
    assert scalar(db, "SELECT count(*) FROM fact_claims") == len(oracle.claims)
