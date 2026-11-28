"""Validity: no unexpected NULLs, values inside allowed ranges, formats and lists."""
import pytest

from tests.conftest import assert_no_rows, query

CATEGORIES = {"TELEHEALTH", "OFFICE", "OUTPATIENT", "URGENT_CARE", "INPATIENT", "EMERGENCY", "LAB"}
PLANS = {"HMO-GOLD", "HMO-SILVER", "PPO-GOLD", "PPO-SILVER", "EPO-BRONZE"}
REASONS = {"DUPLICATE_IN_BATCH", "MISSING_MEMBER_ID", "INVALID_SERVICE_DATE", "INVALID_AMOUNT",
           "UNKNOWN_MEMBER", "UNKNOWN_PROVIDER", "UNKNOWN_POS"}


def test_fact_values_are_present_and_in_range(db):
    assert_no_rows(db, "invalid_values_in_fact")


@pytest.mark.parametrize("table, column, allowed", [
    ("fact_claims", "service_category", CATEGORIES),
    ("dim_member", "plan_code", PLANS),
    ("claims_rejects", "reject_reason", REASONS),
])
def test_accepted_values(db, table, column, allowed):
    found = {r[0] for r in query(db, "SELECT DISTINCT %s FROM %s" % (column, table))}
    assert found <= allowed, "unexpected %s values: %s" % (column, sorted(map(str, found - allowed)))


@pytest.mark.parametrize("table, columns", [
    ("dim_member", "member_key, member_id, plan_code, valid_from, valid_to, is_current"),
    ("dim_provider", "provider_key, provider_id, provider_name"),
    ("claims_rejects", "load_date, reject_reason, source_file, source_row"),
])
def test_required_columns_not_null(db, table, columns):
    cond = " OR ".join("%s IS NULL" % c.strip() for c in columns.split(","))
    n = query(db, "SELECT count(*) FROM %s WHERE %s" % (table, cond))[0][0]
    assert n == 0, "%d row(s) in %s with a NULL in (%s)" % (n, table, columns)
