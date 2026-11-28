"""Command line.

    python -m pipeline all                      generate the lake + run the ETL path, clean mode
    python -m pipeline all --path elt           same with the ELT path
    python -m pipeline all --mode defects       every planted defect switched on
    python -m pipeline all --defects D03,D05    only these defects
    python -m pipeline rerun --day 2026-11-05   run one day again (idempotency)
    python -m pipeline defects                  list the planted defects
"""
import argparse
import datetime as dt
import os

from . import config, run
from .defects import DEFECTS, parse


def main():
    ap = argparse.ArgumentParser(prog="python -m pipeline", description="Local healthcare claims pipeline (ETL / ELT)")
    ap.add_argument("command", choices=["all", "run", "rerun", "defects"])
    ap.add_argument("--path", choices=["etl", "elt"], default=os.environ.get("PIPELINE_PATH", "etl"))
    ap.add_argument("--mode", choices=["clean", "defects"], default=os.environ.get("PIPELINE_MODE", "clean"))
    ap.add_argument("--defects", default=os.environ.get("PIPELINE_DEFECTS"), help="comma-separated ids, e.g. D01,D07")
    ap.add_argument("--scale", type=float, default=1.0, help="1 = about 10,000 claims over 5 days")
    ap.add_argument("--workdir", default=config.ROOT, help="folder that holds lake/, warehouse/ and reports/")
    ap.add_argument("--day", help="YYYY-MM-DD, for rerun")
    a = ap.parse_args()

    if a.command == "defects":
        for k, (title, text) in DEFECTS.items():
            print("%s  %-34s %s" % (k, title, text))
        return
    if a.command == "all":
        run.build(a.workdir, path=a.path, mode=a.mode, defects=a.defects, scale=a.scale)
    elif a.command == "run":
        run.run(a.workdir, path=a.path, defects=parse(a.mode, a.defects))
    elif a.command == "rerun":
        if not a.day:
            ap.error("rerun needs --day")
        run.run(a.workdir, path=a.path, defects=parse(a.mode, a.defects), days=[dt.date.fromisoformat(a.day)], rerun=True)
    print("Report: %s" % config.report_path(a.workdir))


if __name__ == "__main__":
    main()
