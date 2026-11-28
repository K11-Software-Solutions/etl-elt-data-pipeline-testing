"""Sum reconciliation: counts can match while the money is wrong, so reconcile the amounts too."""
from decimal import Decimal

from tests.conftest import assert_no_rows, query, scalar


def test_grand_total_paid_matches_the_source(db, oracle):
    total = scalar(db, "SELECT coalesce(sum(paid_amount), 0) FROM fact_claims")
    assert total == oracle.total_paid(), "warehouse %s vs source %s (difference %s)" % (
        total, oracle.total_paid(), total - oracle.total_paid())


def test_paid_by_provider_matches_the_source(db, oracle):
    dw = dict(query(db, """SELECT p.provider_id, sum(f.paid_amount) FROM fact_claims f
                           LEFT JOIN dim_provider p ON p.provider_key = f.provider_key GROUP BY 1"""))
    exp = oracle.paid_by_provider()
    diffs = {k: (exp.get(k), dw.get(k)) for k in set(dw) | set(exp) if exp.get(k) != dw.get(k)}
    assert not diffs, "%d provider(s) differ, (source, warehouse) e.g. %s" % (len(diffs), dict(list(diffs.items())[:5]))


def test_paid_by_provider_staging_vs_warehouse(db):
    assert_no_rows(db, "paid_by_provider_staging_vs_fact")


def test_every_claim_amount_matches_to_the_cent(db, oracle):
    dw = query(db, "SELECT claim_id, paid_amount FROM fact_claims")
    bad = [(cid, oracle.claims[cid]["paid_amount"], amt) for cid, amt in dw
           if cid in oracle.claims and Decimal(amt) != oracle.claims[cid]["paid_amount"]]
    assert not bad, "%d claim(s) with a different amount, (claim, source, warehouse) e.g. %s" % (len(bad), bad[:5])
