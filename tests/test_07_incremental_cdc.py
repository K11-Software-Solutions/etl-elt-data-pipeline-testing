"""Incremental loads and CDC: only new partitions are processed, updates replace the old version,
and records that arrive late are still loaded."""
import datetime as dt
import shutil

from pipeline import config, run
from tests.conftest import query, scalar


def test_watermark_points_to_the_last_processed_partition(db, oracle):
    assert scalar(db, "SELECT max(hwm_partition) FROM etl_watermark") == oracle.days[-1]
    assert scalar(db, "SELECT count(*) FROM etl_watermark") == 1


def test_adjusted_claims_hold_the_latest_version(db, oracle):
    adjusted = {cid: oracle.claims[cid] for cid in oracle.adjusted}
    assert adjusted, "the generated data should contain adjusted claims"
    dw = {cid: (amt, upd, ld) for cid, amt, upd, ld in
          query(db, "SELECT claim_id, paid_amount, updated_at, load_date FROM fact_claims")}
    bad = [(cid, (c["paid_amount"], c["updated_at"], c["load_date"]), dw.get(cid)) for cid, c in adjusted.items()
           if dw.get(cid) != (c["paid_amount"], c["updated_at"], c["load_date"])]
    assert not bad, "%d of %d adjusted claims are not the latest version, e.g. %s" % (len(bad), len(adjusted), bad[:3])


def test_late_arriving_claims_are_loaded(db, oracle):
    # A claim last updated days before the file it arrived in, i.e. older than the high-water mark of the business timestamp.
    late = sorted(cid for cid, c in oracle.claims.items() if c["updated_at"].date() < c["load_date"] - dt.timedelta(days=1))
    assert late, "the generated data should contain late-arriving claims"
    loaded = {r[0] for r in query(db, "SELECT claim_id FROM fact_claims WHERE claim_id IN (%s)" % ",".join("'%s'" % c for c in late))}
    missing = [c for c in late if c not in loaded]
    assert not missing, "%d of %d late-arriving claims are missing: %s" % (len(missing), len(late), missing)


def test_a_run_with_no_new_files_changes_nothing(built, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(built.workdir, copy)
    before = _counts(str(copy))
    processed = run.run(str(copy), path=built.path, defects=built.defects, log=lambda *a: None)
    assert processed == [], "the watermark should skip partitions that were already loaded, but it processed %s" % processed
    assert _counts(str(copy)) == before


def _counts(workdir):
    import duckdb
    con = duckdb.connect(config.warehouse_path(workdir), read_only=True)
    try:
        return {t: con.execute("SELECT count(*) FROM %s" % t).fetchone()[0]
                for t in ("stg_claims", "claims_rejects", "fact_claims", "dim_member")}
    finally:
        con.close()
