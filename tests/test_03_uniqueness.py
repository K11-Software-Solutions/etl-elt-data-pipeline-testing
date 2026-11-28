"""Uniqueness: business keys and surrogate keys appear once. Redshift does not enforce PRIMARY KEY
or UNIQUE constraints (it only uses them as hints for the query planner), so these must be tests."""
import pytest

from tests.conftest import assert_no_rows, query


def test_claim_id_is_unique_in_fact_claims(db):
    assert_no_rows(db, "duplicate_claims")


@pytest.mark.parametrize("table, key", [
    ("fact_claims", "claim_key"),
    ("dim_member", "member_key"),
    ("dim_provider", "provider_key"),
    ("dim_provider", "provider_id"),
    ("dim_member", "member_id, valid_from"),
    ("ref_place_of_service", "pos_code"),
])
def test_key_is_unique(db, table, key):
    dups = query(db, "SELECT %s, count(*) FROM %s GROUP BY ALL HAVING count(*) > 1 LIMIT 5" % (key, table))
    assert not dups, "%s.%s has duplicates, e.g. %s" % (table, key, dups)
