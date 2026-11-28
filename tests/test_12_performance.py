"""Pipeline performance: the nightly job must finish inside its time window at a scaled volume.

The default is scale 10 (about 100,000 claims over 5 nightly loads) with a 120 second budget, which
is generous on purpose so that CI runners do not fail by chance. Tune with:
    PERF_SCALE=20 PERF_BUDGET_S=60 pytest tests/test_12_performance.py
Skip it with:  pytest -m "not performance"
"""
import json
import os

import pytest

from pipeline import config, run

SCALE = float(os.environ.get("PERF_SCALE", "10"))
BUDGET_S = float(os.environ.get("PERF_BUDGET_S", "120"))


@pytest.mark.performance
def test_pipeline_finishes_inside_its_window(built, tmp_path, record_property):
    workdir = str(tmp_path / "perf")
    _, seconds = run.build(workdir, path=built.path, defects=",".join(sorted(built.defects)) or None,
                           mode="defects" if built.defects else "clean", scale=SCALE, log=lambda *a: None)
    import duckdb
    con = duckdb.connect(config.warehouse_path(workdir), read_only=True)
    received = con.execute("SELECT sum(received_count) FROM load_audit").fetchone()[0]
    slowest = con.execute("SELECT max(duration_s) FROM load_audit").fetchone()[0]
    con.close()
    result = {"path": built.path, "scale": SCALE, "rows_received": received, "seconds": round(seconds, 2),
              "rows_per_second": round(received / seconds), "slowest_load_s": round(slowest, 2), "budget_s": BUDGET_S}
    record_property("performance", result)
    print("\nPERFORMANCE", json.dumps(result))
    if os.environ.get("PERF_RESULT_FILE"):
        with open(os.environ["PERF_RESULT_FILE"], "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
    assert seconds < BUDGET_S, "pipeline took %.1f s for %d rows; the window is %.0f s" % (seconds, received, BUDGET_S)
