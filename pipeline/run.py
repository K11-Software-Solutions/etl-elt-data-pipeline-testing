"""Orchestrator: the local stand-in for EventBridge -> Glue job -> Redshift load -> Lambda notification."""
import datetime as dt
import os
import time
import uuid

from . import config, elt, etl, warehouse
from . import defects as defect_catalogue
from .generate_data import generate

PATHS = {"etl": etl, "elt": elt}


def run_day(con, workdir, day, path, defects, run_id):
    """One nightly load for one partition (load_date = day)."""
    started = dt.datetime.now()
    source_file = config.claims_file(workdir, day)
    status = warehouse.check_contract(warehouse.read_header(source_file), defects)
    received = warehouse.count_rows(source_file)

    con.execute("BEGIN TRANSACTION")
    try:
        warehouse.load_reference(con, workdir)
        warehouse.load_providers(con, workdir)
        warehouse.load_members_scd2(con, workdir, day, defects)
        warehouse.clear_partition(con, day, defects)
        if status == "QUARANTINED":
            loaded = rejected = 0  # a required column is missing: load nothing and say so loudly
        else:
            loaded, rejected = PATHS[path].process(con, workdir, day, source_file, defects)
            warehouse.merge_facts(con, day)
            warehouse.update_watermark(con, day)
        warehouse.write_audit(con, run_id, path, day, source_file, status, received, loaded, rejected, started)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"day": day.isoformat(), "schema_status": status, "received": received, "loaded": loaded, "rejected": rejected}


def run(workdir, path="etl", defects=frozenset(), days=None, rerun=False, log=print):
    """Process every partition newer than the high-water mark (or the given days when rerun=True)."""
    con = warehouse.connect(workdir)
    try:
        warehouse.create_schema(con)
        hwm = warehouse.processed_partitions(con)
        todo = days or config.DAYS
        if not rerun and hwm is not None:
            todo = [d for d in todo if d > hwm]
        run_id = uuid.uuid4().hex[:8]
        results = []
        for day in todo:
            if not os.path.exists(config.claims_file(workdir, day)):
                log("  %s: no file in the lake, nothing to do" % day)
                continue
            r = run_day(con, workdir, day, path, defects, run_id)
            results.append(r)
            log("  %(day)s  schema=%(schema_status)-11s received=%(received)6d  loaded=%(loaded)6d  rejected=%(rejected)5d" % r)
        warehouse.build_report(con, workdir, defects)
        con.execute("CHECKPOINT")
        return results
    finally:
        con.close()


def build(workdir, path="etl", mode="clean", defects=None, scale=1.0, log=print):
    """Generate the lake from scratch and run the whole pipeline. Returns (active defects, seconds)."""
    active = defect_catalogue.parse(mode, defects)
    db = config.warehouse_path(workdir)
    for f in (db, db + ".wal"):
        if os.path.exists(f):
            os.remove(f)
    t0 = time.perf_counter()
    generate(workdir, scale=scale, defects=active)
    log("Generated the lake in %.1f s (scale %s). Active defects: %s" % (time.perf_counter() - t0, scale,
                                                                          ", ".join(sorted(active)) or "none"))
    t1 = time.perf_counter()
    run(workdir, path=path, defects=active, log=log)
    seconds = time.perf_counter() - t1
    log("Pipeline (%s) finished in %.1f s. Warehouse: %s" % (path.upper(), seconds, db))
    return active, seconds
