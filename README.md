# Robust Short-Term Electricity Demand Forecasting Under Data Quality Failures: An ERCOT Case Study

**Author:** Faisal Ahmad  
**Supervisor:** Professor Negin Fraidouni  
**Department:** Computer Science and Engineering, University of Texas at Arlington

One-hour-ahead ERCOT demand forecasting from EIA demand and NOAA weather for DFW, Houston, Austin and San Antonio. The clean benchmark provides the comparison point for later missing, stale, delayed, shifted and corrupted telemetry experiments.

## Status and progress

| Month | Status | Main outputs |
|---|---|---|
| September 2026 | Complete | Acquisition, UTC alignment, quality audits, EDA, tests and frozen Dataset v1.0 |
| October 2026 | Complete | Causal features, chronological validation, six forecasting methods, feature comparisons, holdout/error analysis and reproducibility |
| November 2026 | Planned | Telemetry-failure experiments and recovery methods |
| December 2026 | Planned | Robustness comparison and final analysis |

September input: 92,082 hourly rows and 19 columns, 2015-07-01 06:00 UTC through 2025-12-31 23:00 UTC, with 241 missing targets. October preserves the supplied reconstructed v1 file unchanged. Its checksum is in `configs/month2.yaml`; September's historical manifests retain the original serialization hash.

October evaluates persistence, daily/weekly seasonal naive, Ridge, Random Forest and HistGradientBoosting on a shared complete-case cohort of 86,574 hours. Selection uses expanding 2019–2022 validation; final models train through 2022 and score 2023–2025 without refitting. The holdout was previously inspected in September EDA and is excluded from model selection. Demand through the origin and the latest completed NOAA hourly bucket are used under the documented retrospective availability assumption.

<!-- BEGIN BENCHMARK RESULT -->
On 25,065 matched holdout hours, **Ridge has the lowest MAE: 410.3 MWh**, RMSE 557.5 MWh and a 73.0% MAE improvement over persistence. **HistGradientBoosting remains the validation-selected reference** (holdout MAE 489.5 MWh; 67.8% improvement). Its selected demand/calendar feature set does not use weather; weather-failure studies will need a weather-dependent comparator.
<!-- END BENCHMARK RESULT -->

## Repository structure

```text
ercot-robust-forecasting/
├── .github/workflows/       # Python 3.11/3.12 tests
├── configs/                 # September data and October benchmark settings
├── data/                    # raw, interim, frozen/generated data; test fixtures
├── docs/                    # methodology, availability, sources, data definitions
├── reports/
│   ├── monthly/             # YYYY-MM_progress_report.tex and .pdf
│   └── time_log.md          # cumulative monthly work log
├── results/
│   ├── fixture_validation/  # deterministic integration fixture
│   ├── month1_finalization/ # September QA/EDA
│   └── month2_benchmark/    # October scores, specification, figures and artifacts
├── scripts/                 # data pipelines, benchmark runner, report build
├── src/ercot_robust/         # acquisition, preprocessing, quality, features,
│                            # modeling, analysis and utilities
├── tests/
├── CITATION.cff
├── Makefile
└── pyproject.toml
```

## Setup and tests

Use Python 3.11 or 3.12.

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
pytest -q
python scripts/validate_pipeline_fixture.py
```

All 62 tests pass on Python 3.11 and 3.12, including the 14 original September tests and an end-to-end Month-2 synthetic smoke test. Synthetic data are used only for software verification.

## Run the October benchmark

The supplied `data/processed/v1/modeling_base.parquet` is required. No API key or data acquisition is needed.

```bash
python scripts/run_month2.py --stage all
```

With the delivered `benchmark_spec.json`, this reuses the frozen selection, refits the three final models, regenerates scores/figures/report tables and independently verifies repeatability. To repeat model selection in a separate output directory:

```bash
python scripts/run_month2.py --stage all --output results/month2_reproduction
```

Available stages: `prepare`, `validate`, `freeze`, `holdout`, `analyze`, `verify`, `all`. A new selection performs up to 172 development fold fits; Random Forest accounts for most runtime. The seed is 42 and parallelism is limited to four workers. Relevant package versions and actual execution timestamps are recorded in the run manifest.

Build only the October PDF with LaTeX installed:

```bash
make reports MONTH=2026-10
# Or: bash scripts/build_reports.sh 2026-10
```

September acquisition/preprocessing remains available through `scripts/run_month1.py`, `scripts/finalize_month1.py` and `scripts/promote_dataset_v1.py`. It is not part of an October rerun.

## Important outputs

- `results/month2_benchmark/`: cohort, validation/holdout, feature, slice and residual CSVs; `benchmark_spec.json`; `run_manifest.json`; six figures.
- Detailed prediction Parquets and fitted pipelines in the same result directory; generated and Git-ignored.
- `reports/monthly/2026-10_progress_report.tex` and `.pdf`, alongside the preserved September report pair.
- `reports/time_log.md`: September and October sections.
- `docs/research_protocol.md`: feature sets, selection rules, metrics, source-control policy and reproduction details.
- `docs/leakage_availability_protocol.md` and `docs/time_alignment_spec.md`: forecast-origin and completed-weather-bucket rules.

Source-control code/configuration, tests, compact result tables, figures, specification/manifest, report pair and documentation. Keep raw/processed data, prediction files, fitted models, caches and report-build intermediates out of Git. The transfer ZIP includes the complete working tree and generated research artifacts.


## November 2026: observation-failure and recovery study

Month 3 extends the frozen October benchmark with source-level failures, causal recovery, fixed-cohort coverage/error comparisons, detector controls and validated scenario checkpoints. The complete delivery includes 475 primary failure realizations across five seeds, 4,335 primary plus 46 control evaluations, 770 weather input-invariance checks, a 140-evaluation engineering pilot and a 913-evaluation replay. Detailed outputs and ignored scientific binaries are included in the ZIP.

Start with [Windows copy/setup/verification instructions](docs/month3_windows_setup.md). The [implemented protocol](docs/month3_robustness_protocol.md) explains methods and storage. Read the [November PDF](reports/monthly/2026-11_progress_report.pdf), [delivery inventory summary](docs/month3_delivery_summary.md), and [proposed activity review](docs/month3_activity_review.md). Historical reports and time-log entries are preserved; the proposed 89 hours require researcher verification. Actual execution timestamps are recorded separately.

Quick commands from the repository root, after installing the pinned dependencies:

```powershell
.\.venv\Scripts\python.exe scripts\run_month3.py --stage preflight
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_month3.py --stage validate --quick
```

The full computational work is already included. Use `--resume` only with a matching frozen environment. `--stage validate` reconstructs all forecast metrics from saved predictions; `--stage analyze` regenerates the figures and summaries; `--stage build-report` compiles only November. See the Windows guide for the exact supported stages and how to preserve local Git history.

### Install the November delivery on Windows

Back up the existing repository first. Extract `ercot-robust-forecasting_november_2026.zip`, then copy the **contents** of its single `ercot-robust-forecasting` folder into `D:\Projects\UTA_Volunteering\2026_Fall\repo\ercot-robust-forecasting\ercot-robust-forecasting`. Replace matching files and retain your existing `.git`. No existing files need deletion or renaming. The destination should directly contain `pyproject.toml`, `src`, `configs`, `data`, `results`, `reports` and `scripts`.

In PowerShell, create an appropriate Python 3.12 environment (or reuse an already compatible one) and install the pinned dependencies:

```powershell
Set-Location 'D:\Projects\UTA_Volunteering\2026_Fall\repo\ercot-robust-forecasting\ercot-robust-forecasting'
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" -c requirements\month3-constraints.txt
.\.venv\Scripts\python.exe scripts\run_month3.py --stage versions
```

Then run the three quick-verification commands above. For recomputation/resume, use the recorded Python 3.12.16 environment; the detailed guide explains patch-version fingerprint checks and separate-copy replay. The included compiled PDF needs no LaTeX installation. To compile it yourself with `pdflatex` installed, run `.\.venv\Scripts\python.exe scripts\run_month3.py --stage build-report`.

November prediction Parquets use lossless compact storage so the complete ordinary ZIP remains practical to download. Every prediction bit, status, target index, null location and schema was checked before checkpoint output hashes were refreshed. The full audit is `results/month3_robustness/prediction_storage_compaction.json`; the optional `scripts/compact_month3_predictions.py` is unnecessary on this already compacted delivery.
