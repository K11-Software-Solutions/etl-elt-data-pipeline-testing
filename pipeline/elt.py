"""ELT path: Extract and Load the raw file first, then Transform inside the warehouse with SQL.

This is the Redshift / dbt style: COPY the file into a raw table as text, then build staging
and the model with SQL. Most of your testing then also happens with SQL in the warehouse.
"""
import os

from . import config, warehouse


def process(con, workdir, day, source_file, defects):
    d = day.isoformat()
    src = os.path.basename(source_file)

    # 1. Load: the file as text into bronze. Columns are matched BY NAME from the header,
    #    so a re-ordered source file still lands correctly (unlike the positional ETL read in D07).
    con.execute("""
        INSERT INTO raw_claims
        SELECT claim_id, member_id, provider_id, service_date, place_of_service, paid_amount, received_at, updated_at,
               DATE '{d}', '{src}', CAST(row_number() OVER () AS INTEGER)
        FROM read_csv('{f}', header=true, all_varchar=true)
    """.format(d=d, src=src, f=config.sql_path(source_file)))

    # 2. Staging (silver): type every column; anything that will not cast becomes NULL.
    con.execute("""
        INSERT INTO stg_claims
        SELECT claim_id, member_id, provider_id,
               CAST(try_strptime(service_date, '%m/%d/%Y') AS DATE),
               place_of_service,
               TRY_CAST(paid_amount AS DECIMAL(12, 2)),
               received_at,
               TRY_CAST(updated_at AS TIMESTAMP),
               load_date, source_file, source_row
        FROM raw_claims WHERE load_date = DATE '{d}' AND source_file = '{src}'
    """.format(d=d, src=src))

    # 3. Transform with SQL. Each {placeholder} is where a planted defect changes the SQL.
    late_filter = ""
    if "D06" in defects:
        late_filter = "AND updated_at > TIMESTAMP '%s'" % warehouse.hwm_updated_at(con)
    dup = "FALSE AND " if "D01" in defects else ""
    orphan = "FALSE AND " if "D02" in defects else ""
    pos_source = ("(SELECT pos_code, CASE WHEN pos_code = '23' THEN 'URGENT_CARE' ELSE service_category END "
                  "AS service_category FROM ref_place_of_service)") if "D03" in defects else "ref_place_of_service"
    received_date = ("CAST(CAST(received_at AS TIMESTAMPTZ) AT TIME ZONE 'UTC' AS DATE)" if "D04" in defects
                     else "CAST(left(received_at, 10) AS DATE)")  # the client's local date, as written
    paid = ("CAST(trunc(CAST(paid_amount AS DOUBLE) * 100) / 100 AS DECIMAL(12, 2))" if "D05" in defects
            else "paid_amount")

    con.execute("""
        CREATE OR REPLACE TEMP TABLE batch_checked AS
        SELECT s.*, m.member_key, p.provider_key, pos.service_category,
               CASE
                 WHEN {dup}s.dup_rank > 1                                  THEN 'DUPLICATE_IN_BATCH'
                 WHEN s.member_id IS NULL OR s.member_id = ''              THEN 'MISSING_MEMBER_ID'
                 WHEN s.service_date IS NULL OR s.service_date > DATE '{d}' THEN 'INVALID_SERVICE_DATE'
                 WHEN s.paid_amount IS NULL OR s.paid_amount < 0            THEN 'INVALID_AMOUNT'
                 WHEN {orphan}m.member_key IS NULL                          THEN 'UNKNOWN_MEMBER'
                 WHEN {orphan}p.provider_key IS NULL                        THEN 'UNKNOWN_PROVIDER'
                 WHEN pos.service_category IS NULL                          THEN 'UNKNOWN_POS'
               END AS reject_reason
        FROM (SELECT *, row_number() OVER (PARTITION BY claim_id ORDER BY source_row) AS dup_rank
              FROM stg_claims WHERE load_date = DATE '{d}' {late_filter}) s
        LEFT JOIN dim_member m   ON m.member_id = s.member_id AND s.service_date BETWEEN m.valid_from AND m.valid_to
        LEFT JOIN dim_provider p ON p.provider_id = s.provider_id
        LEFT JOIN {pos_source} pos ON pos.pos_code = s.place_of_service
    """.format(d=d, dup=dup, orphan=orphan, late_filter=late_filter, pos_source=pos_source))

    con.execute("""
        INSERT INTO claims_rejects
        SELECT claim_id, DATE '{d}', reject_reason, source_file, source_row FROM batch_checked WHERE reject_reason IS NOT NULL
    """.format(d=d))
    con.execute("""
        CREATE OR REPLACE TEMP TABLE batch_accepted AS
        SELECT claim_id, member_key, provider_key, service_date, place_of_service, service_category,
               {paid} AS paid_amount, {received_date} AS received_date, updated_at
        FROM batch_checked WHERE reject_reason IS NULL
    """.format(paid=paid, received_date=received_date))
    loaded = con.execute("SELECT count(*) FROM batch_accepted").fetchone()[0]
    rejected = con.execute("SELECT count(*) FROM batch_checked WHERE reject_reason IS NOT NULL").fetchone()[0]
    return loaded, rejected
