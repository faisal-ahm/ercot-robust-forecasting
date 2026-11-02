# Month-1 Finalization Audit — Generated Results

This file summarizes **computed outputs** from the real local dataset. It is not a substitute for the narrative monthly progress report; it provides the quantitative evidence that report should cite.

## Integrated dataset

- Rows: **92,082**
- UTC coverage: **2015-07-01 06:00:00+00:00 → 2025-12-31 23:00:00+00:00**
- Columns: **19**
- Missing ERCOT demand targets: **241 (0.2617%)**
- Raw files hashed for reproducibility: **49**

## Demand missingness classification

- `source_value_missing`: 192
- `source_timestamp_missing`: 48
- `documented_dst_gap`: 1

There are **9** contiguous missing-demand runs; the longest is **48 h**. Missing target values are preserved rather than imputed.

## Weather quality

- `austin_wind_speed_ms`: 2826 missing (3.069%), longest run 90 h
- `austin_relative_humidity_pct`: 1428 missing (1.551%), longest run 90 h
- `austin_dewpoint_c`: 1293 missing (1.404%), longest run 90 h
- `austin_temp_c`: 607 missing (0.659%), longest run 90 h
- `dfw_wind_speed_ms`: 178 missing (0.193%), longest run 90 h
- `dfw_temp_c`: 170 missing (0.185%), longest run 90 h
- `dfw_dewpoint_c`: 170 missing (0.185%), longest run 90 h
- `dfw_relative_humidity_pct`: 170 missing (0.185%), longest run 90 h

Significant weather gap runs (≥6 h): **145**. Largest weather-variable gap: **90 h**.

## Exploratory results

- Mean hourly demand: **46223.82 MWh for hour**
- Median hourly demand: **43977.00**
- Observed demand range: **24763.00 – 85544.00**
- Mean four-station temperature vs demand Pearson correlation: **0.3251**
- Spearman correlation: **0.3681**
- Demand autocorrelation at 1 h: **0.9864**
- Demand autocorrelation at 24 h: **0.9555**
- Demand autocorrelation at 168 h: **0.8639**

### Winter Storm Uri case window

- Hours examined: **312**
- Peak observed demand in window: **69215.00**
- Minimum four-station mean temperature: **-13.05 °C**

The demand observed during forced curtailment must not be interpreted as unconstrained consumer demand.

### Summer 2023 case window

- Peak observed demand: **85432.00**
- Maximum four-station mean temperature: **40.98 °C**
- Highest-demand local day in the case window: **2023-08-10**

## Anomaly register

The generated anomaly register contains **155** entries. It includes all missing-demand runs, weather gaps of at least six hours, and the historical coverage boundary.

## Dataset freeze status

`data/processed/candidate_v1/` has been created as a **candidate**, not yet declared final. Review these outputs before promoting it to `v1`.
