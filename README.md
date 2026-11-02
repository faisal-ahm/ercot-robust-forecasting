# ERCOT Robust Forecasting

**Robust Short-Term Electricity Demand Forecasting Under Data Quality Failures: An ERCOT Case Study**

**Author:** Faisal Ahmad  
**Supervisor:** Negin Fraidouni  
**Department:** Computer Science and Engineering, The University of Texas at Arlington

This project studies one-hour-ahead ERCOT electricity-demand forecasting using EIA demand data and NOAA weather data. The first phase builds a clean, reproducible dataset and forecasting baseline. Later phases test how forecasts behave when input data are missing, stale, delayed, shifted, or corrupted.

## Project status

| Month | Status | Main work |
|---|---|---|
| September 2026 | Complete | Data acquisition, preprocessing, UTC alignment, data-quality checks, EDA, tests, Dataset v1.0 |
| October 2026 | Next phase | Feature engineering, chronological validation, baseline forecasts, Ridge, Random Forest, HistGradientBoosting |
| November 2026 | Planned | Telemetry-failure experiments and recovery methods |
| December 2026 | Planned | Robustness comparison, final analysis, documentation |

### September result

- Dataset coverage: **2015-07-01 06:00 UTC to 2025-12-31 23:00 UTC**
- Rows: **92,082**
- Columns: **19**
- Missing ERCOT demand targets: **241 (0.2617%)**
- Automated tests: **14 passed**
- Dataset v1.0 SHA-256: `5b46ca731e3b11c0cd797cb755c5986e3c440e73a7b701e9471e58ed4ed79d14`

The September report is in [`reports/monthly/`](reports/monthly/).

## Data

### ERCOT demand

Source: U.S. EIA Form EIA-930 / Hourly Electric Grid Monitor.

- balancing authority: `ERCO`
- record type: `D`
- historical data: pre-2019 EIA bulk archive + 2019-present EIA API
- target column: `demand_mwh`

### Weather

Source: NOAA/NCEI Local Climatological Data Version 2 (LCDv2).

| Metro | Station ID |
|---|---|
| Dallas-Fort Worth | `USW00003927` |
| Houston | `USW00012960` |
| Austin | `USW00013958` |
| San Antonio | `USW00012921` |

Temperature, dew point, relative humidity, and wind speed are retained for each station. All source joins use UTC.

## Repository structure

```text
ercot-robust-forecasting/
├── .github/workflows/       # automated tests
├── configs/                 # project configuration
├── data/
│   ├── raw/                 # downloaded source files; gitignored
│   ├── processed/           # generated datasets; gitignored
│   └── test_fixtures/       # small deterministic test inputs
├── docs/                    # research design, source notes, data definitions
├── reports/
│   ├── monthly/             # monthly progress reports (.tex and .pdf)
│   └── time_log.md          # project work log, grouped by month
├── results/
│   ├── fixture_validation/  # deterministic pipeline-test outputs
│   └── month1_finalization/ # September QA/EDA outputs and figures
├── scripts/                 # pipeline, finalization, dataset promotion, reports
├── src/ercot_robust/        # project Python package
├── tests/                   # automated tests
├── CITATION.cff
├── Makefile
├── pyproject.toml
└── README.md
```

## Setup

Python 3.11+ is expected.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

macOS/Linux:

```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

Run tests:

```bash
pytest -q
```

Expected result:

```text
14 passed
```

## Rebuild September data

Set an EIA API key, then run:

```powershell
$env:EIA_API_KEY="YOUR_KEY"
python scripts\run_month1.py --acquire
python scripts\finalize_month1.py
python scripts\promote_dataset_v1.py
```

If the raw files are already present:

```powershell
python scripts\run_month1.py
python scripts\finalize_month1.py
```

## Build reports

With a LaTeX installation available:

```bash
make reports
```

## Next phase

October work builds leakage-safe demand, weather, and calendar features; sets up chronological validation; and compares simple forecasting baselines with Ridge Regression, Random Forest, and HistGradientBoosting before robustness experiments begin.
