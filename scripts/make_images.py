#!/usr/bin/env python3
"""Draw docs/images/pipeline.png and docs/images/defect_matrix.png (from results/sample/results.json).

    pip install matplotlib
    python scripts/make_images.py
"""
import json
import os
from collections import OrderedDict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "docs", "images")
NAVY, BLUE, LIGHT, PALE, INK = "#1F2749", "#008ADD", "#7CC8F5", "#EAF6FD", "#1f2330"


def box(ax, x, y, w, h, title, lines, color=NAVY, fg="white"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec=color))
    ax.text(x + w / 2, y + h - 0.22, title, ha="center", va="top", color=fg, fontsize=10.5, fontweight="bold")
    ax.text(x + w / 2, y + h - 0.55, "\n".join(lines), ha="center", va="top", color=fg, fontsize=8.2, linespacing=1.45)


def arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.8))


def pipeline():
    fig, ax = plt.subplots(figsize=(11, 4.6), dpi=200)
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 4.6)
    ax.axis("off")
    w, h, y = 1.95, 2.25, 1.55
    xs = [0.15, 2.35, 4.55, 6.75, 8.95]
    box(ax, xs[0], y, w, h, "Lake (bronze)", ["claims files per night", "member snapshots", "providers, code map", "", "AWS: S3"])
    box(ax, xs[1], y, w, h, "Staging (silver)", ["stg_claims: every row,", "typed", "claims_rejects + reason", "", "AWS: Glue / COPY"])
    box(ax, xs[2], y, w, h, "Warehouse (gold)", ["fact_claims (upsert)", "dim_member (SCD2)", "dim_provider", "", "AWS: Redshift"])
    box(ax, xs[3], y, w, h, "Audit + watermark", ["load_audit counts", "etl_watermark", "", "", "AWS: Lambda,", "CloudWatch"], color=BLUE)
    box(ax, xs[4], y, w, h, "Report", ["rpt_claims_summary", "claims_summary.csv", "", "", "AWS: QuickSight"])
    for i in range(4):
        arrow(ax, xs[i] + w + 0.02, y + h / 2, xs[i + 1] - 0.02, y + h / 2)
    ax.text(5.5, 4.35, "The nightly claims pipeline, and where each test looks", ha="center", fontsize=12.5, color=NAVY, fontweight="bold")
    ax.text(5.5, 4.0, "ETL: transform in Python (pipeline/etl.py)   ·   ELT: load raw, transform in SQL (pipeline/elt.py)",
            ha="center", fontsize=8.6, color=INK)
    tests = [(xs[0], "schema contract\nlate files"), (xs[1], "completeness\nloaded+rejected=received"),
             (xs[2], "sums, keys, orphans,\nrules, SCD2, re-runs"), (xs[3], "watermark, CDC,\nperformance"),
             (xs[4], "report vs\nwarehouse")]
    for x, t in tests:
        ax.add_patch(FancyBboxPatch((x, 0.2), w, 1.05, boxstyle="round,pad=0.02,rounding_size=0.08", fc=PALE, ec=LIGHT))
        ax.text(x + w / 2, 0.72, t, ha="center", va="center", fontsize=8.2, color=NAVY)
    ax.text(0.02, 0.73, "tests", rotation=90, va="center", fontsize=8, color=BLUE)
    fig.savefig(os.path.join(IMG, "pipeline.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def matrix():
    with open(os.path.join(ROOT, "results", "sample", "results.json"), encoding="utf-8") as f:
        res = json.load(f)
    families = OrderedDict([("test_01_completeness", "Completeness"), ("test_02_reconciliation", "Sums"),
                            ("test_03_uniqueness", "Uniqueness"), ("test_04_validity", "Validity"),
                            ("test_05_referential_integrity", "Ref. integrity"), ("test_06_transformation_rules", "Transform"),
                            ("test_07_incremental_cdc", "Incremental/CDC"), ("test_08_scd2", "SCD2"),
                            ("test_09_idempotency", "Re-run"), ("test_10_schema_drift", "Schema"),
                            ("test_11_report_reconciliation", "Report")])
    defects = sorted({r["defects"] for r in res["matrix"]})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=200, sharey=True)
    for ax, path in zip(axes, ("etl", "elt")):
        grid = []
        for d in defects:
            r = next(x for x in res["matrix"] if x["path"] == path and x["defects"] == d)
            row = [sum(1 for t in r["failed"] if t.startswith(fam + "::")) for fam in families]
            grid.append(row)
        ax.imshow(grid, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("k11", ["#ffffff", LIGHT, BLUE, NAVY]),
                  aspect="auto", vmin=0, vmax=6)
        for i, row in enumerate(grid):
            for j, v in enumerate(row):
                if v:
                    ax.text(j, i, str(v), ha="center", va="center", fontsize=8, color="white" if v >= 3 else NAVY)
        ax.set_xticks(range(len(families)))
        ax.set_xticklabels(families.values(), rotation=45, ha="right", fontsize=8)
        ax.set_yticks(range(len(defects)))
        ax.set_yticklabels(defects, fontsize=8.5)
        ax.set_title("%s path: failing tests per family" % path.upper(), fontsize=10, color=NAVY, fontweight="bold")
        ax.set_xticks([x - 0.5 for x in range(1, len(families))], minor=True)
        ax.set_yticks([y - 0.5 for y in range(1, len(defects))], minor=True)
        ax.grid(which="minor", color="#d9e2ec", linewidth=0.6)
        ax.tick_params(which="minor", length=0)
    fig.suptitle("Each defect switched on alone (real run, %s)" % res["run_at"][:10], fontsize=11.5, color=NAVY)
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, "defect_matrix.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(IMG, exist_ok=True)
    pipeline()
    matrix()
    print("Wrote", IMG)
