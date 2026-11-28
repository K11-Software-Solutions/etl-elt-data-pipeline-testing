"""Steps shared by the ETL and ELT paths: schema, dimensions, fact merge, watermark, audit, report."""
import csv
import datetime as dt
import os

import duckdb

from . import config


def connect(workdir, read_only=False):
    path = config.warehouse_path(workdir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return duckdb.connect(path, read_only=read_only)


def create_schema(con):
    with open(os.path.join(config.SQL_DIR, "ddl.sql"), encoding="utf-8") as f:
        con.execute(f.read())


# ---------------------------------------------------------------- schema contract
def read_header(path):
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def count_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def check_contract(header, defects):
    """OK = exact match; DRIFT = all required columns present but order/extra columns differ;
    QUARANTINED = a required column is missing. With D07 the check is not done at all."""
    if "D07" in defects:
        return "NOT_CHECKED"
    expected = config.feed_columns()
    if header == expected:
        return "OK"
    if set(expected) <= set(header):
        return "DRIFT"
    return "QUARANTINED"


# ---------------------------------------------------------------- dimensions
def load_reference(con, workdir):
    con.execute("DELETE FROM ref_place_of_service")
    con.execute("INSERT INTO ref_place_of_service SELECT pos_code, service_category, description "
                "FROM read_csv(?, header=true, all_varchar=true)", [config.sql_path(config.pos_map_file(workdir))])


def load_providers(con, workdir):
    """Type 1 dimension: add providers we have not seen yet."""
    con.execute("""
        INSERT INTO dim_provider
        SELECT (SELECT coalesce(max(provider_key), 0) FROM dim_provider) + row_number() OVER (ORDER BY s.provider_id),
               s.provider_id, s.provider_name, s.specialty
        FROM read_csv(?, header=true, all_varchar=true) s
        WHERE NOT EXISTS (SELECT 1 FROM dim_provider d WHERE d.provider_id = s.provider_id)
    """, [config.sql_path(config.providers_file(workdir))])


def load_members_scd2(con, workdir, day, defects):
    """SCD Type 2 from a full daily snapshot.
    1. Close the current row of every member whose plan or state changed (valid_to = day - 1).
    2. Insert a new current row for changed and brand-new members.
    D09 skips step 1, so the old row stays current."""
    con.execute("CREATE OR REPLACE TEMP TABLE snap AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                [config.sql_path(config.members_file(workdir, day))])
    d = day.isoformat()
    if "D09" not in defects:
        con.execute("""
            UPDATE dim_member SET valid_to = DATE '{d}' - 1, is_current = FALSE
            FROM snap s
            WHERE dim_member.member_id = s.member_id AND dim_member.is_current
              AND (dim_member.plan_code <> s.plan_code OR dim_member.state <> s.state)
        """.format(d=d))
    con.execute("""
        INSERT INTO dim_member
        SELECT (SELECT coalesce(max(member_key), 0) FROM dim_member) + row_number() OVER (ORDER BY s.member_id),
               s.member_id, s.plan_code, s.state,
               CASE WHEN EXISTS (SELECT 1 FROM dim_member x WHERE x.member_id = s.member_id)
                    THEN DATE '{d}' ELSE DATE '1900-01-01' END,
               DATE '9999-12-31', TRUE
        FROM snap s
        WHERE NOT EXISTS (SELECT 1 FROM dim_member x WHERE x.member_id = s.member_id AND x.is_current
                          AND x.plan_code = s.plan_code AND x.state = s.state)
    """.format(d=d))


# ---------------------------------------------------------------- partitions, facts, watermark, audit
def clear_partition(con, day, defects):
    """Idempotent re-runs: replace the load_date partition. D08 skips this, so a re-run appends."""
    if "D08" in defects:
        return
    for t in ("raw_claims", "stg_claims", "claims_rejects"):
        con.execute("DELETE FROM %s WHERE load_date = ?" % t, [day])


def hwm_updated_at(con):
    return con.execute("SELECT coalesce(max(hwm_updated_at), TIMESTAMP '1900-01-01') FROM etl_watermark").fetchone()[0]


def merge_facts(con, day):
    """Upsert the temp table batch_accepted into fact_claims on claim_id (like a Redshift MERGE):
    an adjusted claim replaces the old row and keeps its claim_key."""
    maxk = con.execute("SELECT coalesce(max(claim_key), 0) FROM fact_claims").fetchone()[0]
    con.execute("""CREATE OR REPLACE TEMP TABLE old_keys AS
                   SELECT claim_id, min(claim_key) AS k FROM fact_claims
                   WHERE claim_id IN (SELECT claim_id FROM batch_accepted) GROUP BY claim_id""")
    con.execute("DELETE FROM fact_claims WHERE claim_id IN (SELECT claim_id FROM batch_accepted)")
    con.execute("""
        INSERT INTO fact_claims
        SELECT coalesce(o.k, ? + row_number() OVER (ORDER BY b.claim_id, b.updated_at)),
               b.claim_id, b.member_key, b.provider_key, b.service_date, b.place_of_service, b.service_category,
               b.paid_amount, b.received_date, b.updated_at, ?
        FROM batch_accepted b LEFT JOIN old_keys o USING (claim_id)
    """, [maxk, day])


def update_watermark(con, day):
    con.execute("""
        CREATE OR REPLACE TEMP TABLE new_hwm AS
        SELECT greatest(coalesce((SELECT max(hwm_partition) FROM etl_watermark), DATE '1900-01-01'), ?::DATE) AS p,
               greatest(coalesce((SELECT max(hwm_updated_at) FROM etl_watermark), TIMESTAMP '1900-01-01'),
                        coalesce((SELECT max(updated_at) FROM batch_accepted), TIMESTAMP '1900-01-01')) AS u
    """, [day])
    con.execute("DELETE FROM etl_watermark")
    con.execute("INSERT INTO etl_watermark SELECT 'claims', p, u, now()::TIMESTAMP FROM new_hwm")


def processed_partitions(con):
    row = con.execute("SELECT max(hwm_partition) FROM etl_watermark").fetchone()
    return row[0]


def write_audit(con, run_id, path, day, source_file, status, received, loaded, rejected, started):
    finished = dt.datetime.now()
    con.execute("INSERT INTO load_audit VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [run_id, path, day, os.path.basename(source_file), status, received, loaded, rejected,
                 started, finished, (finished - started).total_seconds()])


# ---------------------------------------------------------------- report (QuickSight stand-in)
def build_report(con, workdir, defects):
    """Paid amount by provider, service month and the member's CURRENT plan.
    The member's current row is found through member_id + is_current. D10 forgets is_current,
    so every claim of a member with history is counted once per version."""
    current = "" if "D10" in defects else "AND m.is_current"
    con.execute("""
        CREATE OR REPLACE TABLE rpt_claims_summary AS
        SELECT p.provider_id, p.provider_name, strftime(f.service_date, '%Y-%m') AS service_month,
               m.plan_code AS current_plan_code, count(*) AS claim_count, sum(f.paid_amount) AS total_paid,
               (SELECT max(load_date) FROM fact_claims) AS data_as_of
        FROM fact_claims f
        JOIN dim_provider p ON p.provider_key = f.provider_key
        JOIN dim_member h   ON h.member_key = f.member_key
        JOIN dim_member m   ON m.member_id = h.member_id {current}
        GROUP BY ALL
        ORDER BY 1, 3, 4
    """.format(current=current))
    out = config.report_path(workdir)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    con.execute("COPY rpt_claims_summary TO '%s' (HEADER, DELIMITER ',')" % config.sql_path(out))
    return out
