"""ETL path: Extract the file, Transform in Python, then Load the result.

This is how an AWS Glue (PySpark) job usually works: read from S3, clean and transform in code,
write curated files back to S3, then COPY them into Redshift. Here the "curated" files are CSVs
in lake/curated/ and the COPY is DuckDB's read_csv.
"""
import csv
import datetime as dt
import os
from decimal import Decimal, InvalidOperation

from . import config, warehouse

STG_COLUMNS = ("claim_id VARCHAR, member_id VARCHAR, provider_id VARCHAR, service_date DATE, place_of_service VARCHAR, "
               "paid_amount DECIMAL(12,2), received_at VARCHAR, updated_at TIMESTAMP, load_date DATE, "
               "source_file VARCHAR, source_row INTEGER")
ACCEPTED_COLUMNS = ("claim_id VARCHAR, member_key BIGINT, provider_key BIGINT, service_date DATE, place_of_service VARCHAR, "
                    "service_category VARCHAR, paid_amount DECIMAL(12,2), received_date DATE, updated_at TIMESTAMP")
REJECT_COLUMNS = "claim_id VARCHAR, load_date DATE, reject_reason VARCHAR, source_file VARCHAR, source_row INTEGER"


def _date(text):
    try:
        return dt.datetime.strptime(text, "%m/%d/%Y").date()
    except (TypeError, ValueError):
        return None


def _decimal(text):
    try:
        v = Decimal(text)
    except (InvalidOperation, TypeError):
        return None
    return v if v.is_finite() and v.as_tuple().exponent >= -2 else None


def _read(path, defects):
    """Yield (source_row, record dict). Clean: by header name. D07: by position, as if the
    columns were always in contract order, which silently shifts values when the source changes."""
    expected = config.feed_columns()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        for n, row in enumerate(reader, start=1):
            if "D07" in defects:
                yield n, dict(zip(expected, row))
            else:
                yield n, dict(zip(header, row))


def process(con, workdir, day, source_file, defects):
    """Return (loaded_count, rejected_count). Leaves the temp table batch_accepted for the merge."""
    src = os.path.basename(source_file)
    members = {}  # member_id -> list of (valid_from, valid_to, member_key)
    for mid, vf, vt, key in con.execute("SELECT member_id, valid_from, valid_to, member_key FROM dim_member ORDER BY member_key").fetchall():
        members.setdefault(mid, []).append((vf, vt, key))
    providers = dict(con.execute("SELECT provider_id, provider_key FROM dim_provider").fetchall())
    if "D03" in defects:
        # Hard-coded copy of the mapping with a typo, instead of reading the reference table.
        pos_map = {"02": "TELEHEALTH", "11": "OFFICE", "19": "OUTPATIENT", "20": "URGENT_CARE",
                   "21": "INPATIENT", "22": "OUTPATIENT", "23": "URGENT_CARE", "81": "LAB"}
    else:
        pos_map = dict(con.execute("SELECT pos_code, service_category FROM ref_place_of_service").fetchall())
    hwm = warehouse.hwm_updated_at(con)

    stg, accepted, rejects, seen = [], [], [], set()
    for n, r in _read(source_file, defects):
        sdate = _date(r.get("service_date"))
        amount = _decimal(r.get("paid_amount"))
        updated = r.get("updated_at") or ""
        stg.append([r.get("claim_id"), r.get("member_id"), r.get("provider_id"), sdate or "", r.get("place_of_service"),
                    "" if amount is None else amount, r.get("received_at"), updated, day, src, n])

        if "D06" in defects and dt.datetime.strptime(updated, "%Y-%m-%d %H:%M:%S") <= hwm:
            continue  # incremental filter on the business timestamp: late rows vanish without a trace

        cid = r.get("claim_id")
        member_key = None
        for vf, vt, key in members.get(r.get("member_id"), []):
            if sdate and vf <= sdate <= vt:
                member_key = key
                break
        provider_key = providers.get(r.get("provider_id"))
        category = pos_map.get(r.get("place_of_service"))

        if cid in seen and "D01" not in defects:
            reason = "DUPLICATE_IN_BATCH"
        elif not r.get("member_id"):
            reason = "MISSING_MEMBER_ID"
        elif sdate is None or sdate > day:
            reason = "INVALID_SERVICE_DATE"
        elif amount is None or amount < 0:
            reason = "INVALID_AMOUNT"
        elif member_key is None and "D02" not in defects:
            reason = "UNKNOWN_MEMBER"
        elif provider_key is None and "D02" not in defects:
            reason = "UNKNOWN_PROVIDER"
        elif category is None:
            reason = "UNKNOWN_POS"
        else:
            reason = None
        seen.add(cid)
        if reason:
            rejects.append([cid, day, reason, src, n])
            continue

        received = dt.datetime.fromisoformat(r["received_at"])
        received_date = received.astimezone(dt.timezone.utc).date() if "D04" in defects else received.date()
        paid = Decimal(int(float(r["paid_amount"]) * 100)) / 100 if "D05" in defects else amount
        accepted.append([cid, "" if member_key is None else member_key, "" if provider_key is None else provider_key,
                         sdate, r["place_of_service"], category, paid, received_date, updated])

    # Load: write the curated output, then bulk-load it (Glue writes to S3, Redshift COPYs it).
    cur = os.path.join(config.lake_dir(workdir), "curated", day.strftime("%Y/%m/%d"))
    stg_csv = _write(os.path.join(cur, "stg_claims.csv"), stg)
    acc_csv = _write(os.path.join(cur, "accepted_claims.csv"), accepted)
    rej_csv = _write(os.path.join(cur, "rejected_claims.csv"), rejects)
    con.execute("CREATE OR REPLACE TEMP TABLE batch_accepted (%s)" % ACCEPTED_COLUMNS)
    for table, path, spec, rows in (("stg_claims", stg_csv, STG_COLUMNS, stg),
                                    ("claims_rejects", rej_csv, REJECT_COLUMNS, rejects),
                                    ("batch_accepted", acc_csv, ACCEPTED_COLUMNS, accepted)):
        if rows:  # an empty file cannot be read (nothing to detect the format from)
            con.execute("INSERT INTO %s SELECT * FROM read_csv(?, header=false, delim=',', quote='\"', columns=%s)"
                        % (table, _cols(spec)), [config.sql_path(path)])
    return len(accepted), len(rejects)


def _write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    return path


def _cols(spec):
    """'a INT, b VARCHAR' -> DuckDB read_csv columns struct."""
    # DECIMAL(12,2) contains a comma, so re-join pieces that were split inside parentheses.
    merged, buf = [], None
    for p in spec.split(","):
        buf = p if buf is None else buf + "," + p
        if buf.count("(") == buf.count(")"):
            merged.append(buf.strip())
            buf = None
    return "{" + ", ".join("'%s': '%s'" % tuple(m.split(" ", 1)) for m in merged) + "}"
