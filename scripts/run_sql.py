#!/usr/bin/env python3
"""Run a .sql file against the warehouse and print each result.

    python scripts/run_sql.py sql/patterns.sql
    python scripts/run_sql.py sql/checks/duplicate_claims.sql --db path/to/claims_dw.duckdb

Statements are split on lines starting with "-- ##" (each one is printed with its title);
a file without such lines is run as one statement.
"""
import argparse
import os
import re
import sys

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--db", default=os.path.join(ROOT, "warehouse", "claims_dw.duckdb"))
    ap.add_argument("--rows", type=int, default=15, help="max rows to print per query")
    a = ap.parse_args()
    if not os.path.exists(a.db):
        sys.exit("No warehouse at %s. Run: python -m pipeline all" % a.db)
    with open(a.file, encoding="utf-8") as f:
        text = f.read()
    parts = re.split(r"^-- ## ", text, flags=re.M)
    blocks = [("", parts[0])] if len(parts) == 1 else [(p.split("\n", 1)[0], p.split("\n", 1)[1]) for p in parts[1:]]
    con = duckdb.connect(a.db, read_only=True)
    for title, sql in blocks:
        if title:
            print("\n== %s" % title)
        rel = con.sql(sql)
        if rel is None:
            continue
        cols = rel.columns
        rows = rel.fetchall()
        print(" | ".join(cols))
        for r in rows[:a.rows]:
            print(" | ".join("NULL" if v is None else str(v) for v in r))
        print("(%d row%s)" % (len(rows), "" if len(rows) == 1 else "s"))


if __name__ == "__main__":
    main()
