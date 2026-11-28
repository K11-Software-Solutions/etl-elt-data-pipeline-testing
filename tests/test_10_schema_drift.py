"""Schema drift: a change in the source layout must be detected, not silently absorbed."""
import pytest

from pipeline import config
from tests.conftest import query

EXPECTED_WAREHOUSE = {
    "fact_claims": {"claim_key": "BIGINT", "claim_id": "VARCHAR", "member_key": "BIGINT", "provider_key": "BIGINT",
                    "service_date": "DATE", "place_of_service": "VARCHAR", "service_category": "VARCHAR",
                    "paid_amount": "DECIMAL(12,2)", "received_date": "DATE", "updated_at": "TIMESTAMP", "load_date": "DATE"},
    "dim_member": {"member_key": "BIGINT", "member_id": "VARCHAR", "plan_code": "VARCHAR", "state": "VARCHAR",
                   "valid_from": "DATE", "valid_to": "DATE", "is_current": "BOOLEAN"},
    "stg_claims": {"claim_id": "VARCHAR", "member_id": "VARCHAR", "provider_id": "VARCHAR", "service_date": "DATE",
                   "place_of_service": "VARCHAR", "paid_amount": "DECIMAL(12,2)", "received_at": "VARCHAR",
                   "updated_at": "TIMESTAMP", "load_date": "DATE", "source_file": "VARCHAR", "source_row": "INTEGER"},
}


def test_every_source_file_matches_the_feed_contract(oracle):
    expected = config.feed_columns()
    drifted = {d.isoformat(): h for d, h in oracle.headers.items() if h != expected}
    assert not drifted, "contract columns %s, but these files differ: %s" % (expected, drifted)


def test_the_pipeline_checked_and_accepted_every_file_schema(db):
    bad = query(db, "SELECT load_date, source_file, schema_status FROM load_audit WHERE schema_status <> 'OK'")
    assert not bad, "files loaded without a passing schema check: %s" % bad


@pytest.mark.parametrize("table", sorted(EXPECTED_WAREHOUSE))
def test_warehouse_columns_and_types_match_the_model(db, table):
    actual = dict(query(db, "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ?", [table]))
    assert actual == EXPECTED_WAREHOUSE[table]
