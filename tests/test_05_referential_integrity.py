"""Referential integrity: every fact points to a real member and provider; orphans are rejected, not loaded."""
from tests.conftest import assert_no_rows, query


def test_no_orphan_members_in_fact(db):
    assert_no_rows(db, "orphan_fact_members")


def test_no_orphan_providers_in_fact(db):
    assert_no_rows(db, "orphan_fact_providers")


def test_unknown_members_and_providers_are_rejected_not_loaded(db, oracle):
    orphans = {cid for d in oracle.days for cid, reason in oracle.reject_ids[d]
               if reason in ("UNKNOWN_MEMBER", "UNKNOWN_PROVIDER")}
    loaded = {r[0] for r in query(db, "SELECT claim_id FROM fact_claims")}
    leaked = sorted(orphans & loaded)
    assert not leaked, "%d orphan claim(s) were loaded, e.g. %s" % (len(leaked), leaked[:5])
