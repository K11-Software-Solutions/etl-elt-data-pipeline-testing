#!/usr/bin/env python3
"""Run the test suite in clean mode, in defects mode, and once per single defect, on both paths.
Writes the real results to results/sample/ (summary.md, defect_matrix.md, results.json).

    python scripts/run_both_modes.py            # everything (about 8 minutes on a laptop)
    python scripts/run_both_modes.py --quick    # clean + defects only, no per-defect matrix
"""
import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pipeline.defects import DEFECTS  # noqa: E402

OUT = os.path.join(ROOT, "results", "sample")


def pytest_run(path, mode, defects=None, extra=()):
    with tempfile.TemporaryDirectory() as tmp:
        xml = os.path.join(tmp, "junit.xml")
        perf = os.path.join(tmp, "perf.json")
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--path", path, "--mode", mode,
               "--junitxml", xml, *extra]
        if defects:
            cmd += ["--defects", defects]
        env = dict(os.environ, PERF_RESULT_FILE=perf)
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
        seconds = time.perf_counter() - t0
        tests, failed = [], []
        for case in ET.parse(xml).getroot().iter("testcase"):
            name = "%s::%s" % (case.get("classname").split(".")[-1], case.get("name"))
            tests.append(name)
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(name)
        perf_result = json.load(open(perf, encoding="utf-8")) if os.path.exists(perf) else None
    return {"path": path, "mode": mode, "defects": defects, "exit_code": proc.returncode, "tests": len(tests),
            "failed": failed, "passed": len(tests) - len(failed), "seconds": round(seconds, 1), "performance": perf_result}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    results = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "python": platform.python_version(),
               "platform": platform.platform(), "runs": [], "matrix": []}
    import duckdb
    results["duckdb"] = duckdb.__version__

    for path in ("etl", "elt"):
        for mode in ("clean", "defects"):
            r = pytest_run(path, mode)
            print("%s %-7s  %d passed, %d failed  (%.0f s)" % (path.upper(), mode, r["passed"], len(r["failed"]), r["seconds"]))
            results["runs"].append(r)
    if not a.quick:
        for path in ("etl", "elt"):
            for d in DEFECTS:
                r = pytest_run(path, "defects", defects=d, extra=("-m", "not performance"))
                print("%s %s  caught by %d test(s)" % (path.upper(), d, len(r["failed"])))
                results["matrix"].append(r)

    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    write_markdown(results)
    print("Wrote", OUT)


def write_markdown(res):
    lines = ["# Real results: clean mode vs defects mode", "",
             "Produced by `python scripts/run_both_modes.py` on %s (Python %s, DuckDB %s, %s)." % (
                 res["run_at"][:10], res["python"], res["duckdb"], res["platform"]), "",
             "These are lab results from the synthetic data in this repo, not measurements of any real system.", "",
             "| Path | Mode | Tests | Passed | Failed | Wall time |", "|---|---|---|---|---|---|"]
    for r in res["runs"]:
        lines.append("| %s | %s | %d | %d | %d | %.0f s |" % (r["path"].upper(), r["mode"], r["tests"], r["passed"], len(r["failed"]), r["seconds"]))
    perf = [r["performance"] for r in res["runs"] if r["performance"] and r["mode"] == "clean"]
    if perf:
        lines += ["", "## Performance check (clean mode)", "", "| Path | Scale | Rows received | Pipeline time | Rows/s | Slowest single load | Budget |",
                  "|---|---|---|---|---|---|---|"]
        for p in perf:
            lines.append("| %s | %s | %s | %.1f s | %s | %.1f s | %.0f s |" % (p["path"].upper(), p["scale"], "{:,}".format(p["rows_received"]),
                         p["seconds"], "{:,}".format(p["rows_per_second"]), p["slowest_load_s"], p["budget_s"]))
    for r in res["runs"]:
        if r["mode"] == "defects":
            lines += ["", "## Failing tests, all defects on, %s path" % r["path"].upper(), ""]
            lines += ["- `%s`" % t for t in r["failed"]]
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    if not res["matrix"]:
        return
    m = ["# Defect matrix: which tests catch which defect", "",
         "Each row is one test run with **only that defect switched on** (`pytest --defects Dxx -m \"not performance\"`).",
         "Run on %s. Every defect is caught by at least one test on both paths." % res["run_at"][:10]
         if all(r["failed"] for r in res["matrix"]) else "Run on %s. WARNING: at least one defect was not caught." % res["run_at"][:10],
         "", "| Defect | What it is | ETL: tests failed | ELT: tests failed |", "|---|---|---|---|"]
    by = {(r["path"], r["defects"]): r for r in res["matrix"]}
    for d, (title, _) in DEFECTS.items():
        m.append("| %s | %s | %d | %d |" % (d, title, len(by[("etl", d)]["failed"]), len(by[("elt", d)]["failed"])))
    for d, (title, text) in DEFECTS.items():
        m += ["", "## %s · %s" % (d, title), "", text, ""]
        etl, elt = set(by[("etl", d)]["failed"]), set(by[("elt", d)]["failed"])
        for t in sorted(etl | elt):
            where = "both" if t in etl and t in elt else ("ETL only" if t in etl else "ELT only")
            m.append("- `%s` (%s)" % (t, where))
    with open(os.path.join(OUT, "defect_matrix.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(m) + "\n")


if __name__ == "__main__":
    main()
