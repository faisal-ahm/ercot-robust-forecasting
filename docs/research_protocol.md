# Research Protocol v1.0

## Project
**Robust Short-Term Electricity Demand Forecasting Under Data Quality Failures: An ERCOT Case Study**

## Research task
At forecast issue time `t`, predict ERCOT actual system demand for the next reported hourly interval, `D_(t+1)`, using only information defined as available by the experiment's availability protocol.

The core benchmark is:

`D_hat(t+1) = f(D_t, D_(t-1), ..., W_t, W_(t-1), ..., calendar_t)`

where `D` is ERCOT balancing-authority demand and `W` is observed weather. No feature may depend on `D_(t+1)` or observed weather after issue time.

## Research questions
1. How accurately can conventional machine-learning models forecast ERCOT demand one hour ahead using historical demand, weather, and calendar information?
2. How sensitive are those models to missing telemetry?
3. How does telemetry-outage duration affect forecasting accuracy?
4. How sensitive are models to numerically corrupted/outlier measurements?
5. How damaging are plausible-but-stale values relative to explicit missing values?
6. Which simple, interpretable recovery strategies restore the largest fraction of lost accuracy?
7. Does a model with native missing-value handling behave differently from models requiring explicit recovery?
8. Does robustness differ during extreme demand/weather conditions?
9. Secondary: how does temporal drift affect generalization from earlier ERCOT years to later years?

## Source period
The original proposal assumed 2015-01-01 through 2025-12-31. That assumption was rejected after source verification. EIA states that most Hourly Electric Grid Monitor data are available from **2015-07-01**. The project therefore requests data from 2015-07-01 through 2025-12-31 and measures the exact first ERCO UTC timestamp after acquisition rather than manufacturing missing pre-source hours.

A public PUDL-derived reference dataset begins at 2015-07-01 06:00 UTC. If the official acquisition reproduces that first timestamp, the inclusive grid through 2025-12-31 23:00 UTC contains 92,082 hours. This count is a cross-check, not a substitute for measuring the official source.

## Primary sources
### Demand
- U.S. Energy Information Administration, Form EIA-930 / Hourly Electric Grid Monitor.
- Balancing authority facet: `ERCO`.
- Record type: `D` (actual demand).
- Store the canonical value as `demand_mwh` because EIA-930 reports energy during an hourly interval in MWh. For a one-hour interval this is numerically equivalent to the interval's average MW, but keeping the source unit avoids unit ambiguity.

### Weather
NOAA/NCEI Local Climatological Data Version 2 (LCDv2), station-year CSV data sourced from GHCNh.

Stations:
- Dallas/Fort Worth International Airport: legacy WBAN 03927 -> GHCN `USW00003927`.
- Houston Intercontinental Airport: WBAN 12960 -> `USW00012960`.
- Austin Camp Mabry: WBAN 13958 -> `USW00013958`.
- San Antonio International Airport: WBAN 12921 -> `USW00012921`.

Candidate variables retained in Month 1: dry-bulb temperature, dew point, relative humidity when populated, and wind speed. LCDv2 station-year CSVs are SI/metric.

## Canonical time model
All joins use timezone-aware UTC.

A key source-audit result changed the original plan: LCDv2 **summary PDF forms** display Local Standard Time, but GHCNh hourly observation records are indexed in UTC. LCDv2 station-year CSVs derive their hourly observations from GHCNh. Therefore the CSV `DATE` field is treated as UTC, not localized as America/Chicago first. Local time is derived only after the UTC join with `tz_convert("America/Chicago")`, which correctly represents 23-hour spring-forward and 25-hour fall-back local days.

EIA/PUDL documentation describes EIA-930 UTC timestamps as hour-ending. The full pipeline records this semantic in metadata and does not treat an hour-ending label as an hour-beginning label.

## Evaluation partition locked before modeling
No random shuffle is permitted.

Development era: source start through 2022-12-31.

Expanding-window model-selection folds:
- Fold V1: train through 2018-12-31; validate calendar year 2019.
- Fold V2: train through 2019-12-31; validate 2020.
- Fold V3: train through 2020-12-31; validate 2021.
- Fold V4: train through 2021-12-31; validate 2022.

Locked final holdout: **2023-01-01 through 2025-12-31**, evaluated by year and pooled only after features/model families/hyperparameter policy are frozen.

Winter Storm Uri receives a special pre-event analysis: a model intended to evaluate February 2021 as an unseen event must be trained only on data available before the event. Results from Uri must not be used to tune that same event-specific test.

## Raw-data immutability
Downloaded agency files are never edited in place. Each source acquisition records URL/query, retrieval time, byte count and SHA-256 hash. Parsing and cleaning generate new interim/processed files.

## Rules against accidental research fraud
- Do not replace missing official observations with guessed values without a provenance flag.
- Do not delete anomalies solely because they look inconvenient.
- Do not claim an acquisition, QA result, EDA result or model result unless the data/code actually ran.
- Synthetic fixtures may test software behavior but may not be reported as empirical ERCOT/NOAA findings.
- Third-party reference data are isolated from the primary dataset and used only for independent source/timestamp checks.

## Month-1 completion gate
A full Month-1 data release is considered complete only when all official source files have been acquired and hashed, the complete ERCO and four-station coverage reports have executed, the merged hourly table has passed one-to-one temporal QA, and empirical EDA outputs are generated from that merged table. Code existence alone is not sufficient.
