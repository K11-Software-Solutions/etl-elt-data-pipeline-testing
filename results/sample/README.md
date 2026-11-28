# Sample results (real runs)

Everything in this folder came from real runs of this repo on a Windows 11 laptop (Python 3.11, DuckDB 1.5.6). It is lab output from synthetic data, not a measurement of any real system.

| File | Produced by | What it shows |
|---|---|---|
| `summary.md` | `python scripts/run_both_modes.py` | Clean vs defects mode on both paths, the failing tests, and the performance check |
| `defect_matrix.md` | same | Each defect switched on alone: which tests caught it, on which path |
| `results.json` | same | The raw data behind both files (also used to draw `docs/images/defect_matrix.png`) |
| `dbt_build_clean.txt` | `dbt build` on a clean ELT warehouse | `PASS=30` |
| `dbt_build_defects.txt` | `dbt build` on a defects-mode ELT warehouse | 7 errors, 5 skipped |

Re-create them with:

```powershell
python scripts/run_both_modes.py      # about 8-10 minutes
python scripts/make_images.py         # needs matplotlib
```
