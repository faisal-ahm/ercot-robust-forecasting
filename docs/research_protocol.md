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

## Month-2 clean benchmark

October uses the reconstructed frozen Dataset v1.0 supplied with the project. Its SHA-256 is `c4fc9d0c55b7e95754786ea8e06c374cd131c6d4c9591b779a7a4b5afd10dac8`. The 92,082 rows, 19 columns, UTC coverage and 241 missing targets agree with September. The binary differs from the original September serialization; historical September manifests and reports retain their original hash. Month 2 validates the supplied hash and structural invariants, without rebuilding the data.

For target timestamp `tau`, origin is `tau - 1h`. The target is hour-ending demand `D_tau`. Predictors contain demand through the origin, calendar variables for the target's local timestamp, and the latest completed NOAA hourly bucket (`tau - 2h`). This extends the September retrospective availability regime; actual publication and revision latency are not observable from the archive.

### Feature comparisons

| Set | Predictors | Encoded columns |
|---|---|---:|
| A | Demand lags 1, 2, 3, 24, 48, 168; trailing 24/168-hour mean and population standard deviation; one-hour demand change | 11 |
| B | A + local target hour, weekday and month, fixed one-hot categories | 54 |
| C | B + four station temperatures and heating/cooling terms about 18 degC | 60 |
| D | C + four stations' dew point, humidity and wind | 72 |
| E | C without the four rolling summaries | 56 |
| F | B + strict four-station mean temperature and heating/cooling terms | 57 |
| G | B + four station temperatures, without heating/cooling terms | 58 |

Rolling windows operate on `demand.shift(1)` and require every observation in the window. The heating term is `max(18 - mean_temperature, 0)` and the cooling term is `max(mean_temperature - 18, 0)`. The mean requires all four stations; it is an unweighted regional proxy, not a population-weighted Texas temperature. Weekend and season are diagnostic groups, not redundant model inputs.

### Cohort and missing values

Construct features on the complete hourly grid before filtering. Score and fit on a common complete-case cohort requiring the target and the union of all candidate predictors, including all 16 available weather values. No target, demand history or weather imputation is performed. All baseline, model, family and ablation comparisons use identical timestamps within each partition. Warm-up, target, demand-history and weather exclusions remain separate flags; their counts overlap and must not be summed. Year/season coverage and high-demand coverage are reported to expose selection effects. Results describe observed clean hours, not all operating conditions or telemetry recovery.

### Selection and final evaluation

Keep the September expanding annual folds and 2023–2025 holdout. Each validation fold fits only earlier eligible targets. Observed earlier validation/holdout demand is allowed as history for later one-step forecasts; models are not recursively forecasting the entire period. The final training sample ends in 2022 and the three final estimators stay fixed throughout 2023–2025. September EDA inspected that period, so it is held out from model selection, not claimed to have been entirely unseen.

1. Tune each model on C: Ridge alpha 0.01, 0.1, 1, 10, 100, 1000; Random Forest 200 trees with depths 12/24 and minimum leaves 5/20; HistGradientBoosting 200/400 iterations and 15/31 leaves, learning rate 0.05, minimum leaf size 20, L2=1. Tree seeds are 42. HGB random internal early stopping is disabled.
2. Compare A–D with each model's selected C parameters. Compare E–G for Ridge and the better C tree model. These controlled comparisons isolate feature changes from tuning changes.
3. Select each model's feature set, then retune its grid on that set. Cache duplicate experiments. The maximum development budget is 172 fold fits; reused C fits reduce the actual count.
4. Rank by mean annual validation MAE, giving each fold equal weight. Candidates within 1% of the lowest MAE are resolved by fewer encoded features, then stronger Ridge regularization, shallower/fewer-tree Random Forest with larger leaves, or fewer HGB leaf-iterations. Between models within 1%, prefer fewer encoded features and then Ridge, HGB, Random Forest. This is a predeclared practical tie rule, not a statistical significance test.
5. Freeze parameters, features, cohort, software versions and development artifact hashes in `benchmark_spec.json` before fitting final models or scoring holdout. Changed code/configuration invalidates a frozen selection. A separate output directory is required for a new selection study.

Ridge standardizes numerical features using training statistics. All estimators use the same fixed calendar categories; no future data determine those categories. Trees receive unscaled numerical features. At most four worker threads are used. No deep learning or telemetry-failure simulations are included.

### Metrics and diagnostics

Errors are `prediction - observation` in MWh. Report MAE, RMSE, mean signed error, 95th-percentile absolute error and MAPE (only when every scored target is positive). Empty slices and undefined MAPE are missing, not zero. Improvement is `100 * (1 - model_MAE / baseline_MAE)` on the same cohort. Baselines are persistence, 24-hour daily naive and 168-hour weekly naive using elapsed UTC hours.

High demand uses the training cohort's 95th percentile, inclusive. Cold/hot diagnostic bands use the training cohort's 5th/95th percentiles of available four-station mean temperature. Fold-specific thresholds remain fixed during each validation fold; final thresholds use training through 2022. Daily peak error compares the maxima of rolling one-hour forecasts and observations on complete local days only, allowing 23/24/25-hour DST days. This is not a day-ahead peak forecast. Pooled RMSE and percentiles are recomputed from individual errors rather than averaged from yearly metrics.

Diagnostics cover validation stability; holdout years; local hour, season, weekday/weekend, temperature and demand bands; and residual correlation at actual elapsed lags 1/24/168 without crossing fold fits or compressing gaps. Event windows are fixed in `analysis/forecasting.py`: ordinary winter 2019, summer 2020, Winter Storm Uri 2021 and summer peak 2023. Uri predictions come from the pre-2021 fold, but the event participates in development selection and is reported as a development diagnostic, not an independent event test. Descriptive comparisons do not claim statistical independence of hourly errors.

### Execution and artifact policy

`python scripts/run_month2.py --stage all` prepares features, selects and freezes settings if no specification exists, fits/evaluates final models, generates analysis and independently refits the three estimators to verify predictions. With a saved specification, it reuses frozen settings. For a fresh search use `--output results/month2_reproduction`. Stages `prepare`, `validate`, `freeze`, `holdout`, `analyze` and `verify` are also available. The supplied v1 input requires no acquisition or API key. Model selection caches are disposable and keyed by code, configuration and software versions.

Source-control the Month-2 configuration, code, tests, updated methodology, README, cumulative time log, final report pair, compact result CSVs, benchmark specification, run manifest and selected figures. Raw/interim/processed data, supervised/prediction Parquets, fitted model binaries, caches and report-build intermediates remain ignored. The transfer ZIP includes the frozen input and detailed prediction/model outputs so the complete working tree can be inspected locally. `run_manifest.json` records actual execution time, relevant software versions, artifact hashes, fit/predict timings and numerical repeatability. It is not an environment dump. Timings depend on the machine and are descriptive.

The next phase will apply missing, stale, delayed, shifted and corrupted inputs to the frozen clean reference and compare recovery strategies. The present complete-case cohort and failure-free scores provide the reference; they do not establish robustness.

### Observed Month-2 selection

The frozen reference is HistGradientBoosting with set B (demand and calendar), 400 iterations and 31 leaves. Ridge selects F with alpha 10; Random Forest selects B with depth 24 and minimum leaf size 5. Ridge ranks best on the later holdout, while HGB remains the reference selected without that holdout. This change in ranking is retained as a generalization finding. The reference does not consume weather inputs, so later weather-only failures require a weather-dependent comparator; the reference is a useful control, not evidence of weather-telemetry robustness. Daily peak-magnitude error is insensitive to a one-hour shift on most days, which explains persistence's small value; compare it with high-demand hourly errors rather than using it as a model-selection score.


## November extension

The implemented [Month 3 robustness protocol](month3_robustness_protocol.md) applies controlled source failures and causal repairs to frozen October models, with a separately identified supplementary HGB-C comparator. The original 25,065-target holdout cohort is preserved. Forecast availability, matched errors, restored-forecast accuracy and clean detector effects are reported separately. A distinct 2022 engineering cohort is not interpreted as out-of-time validation. The [approved planning specification](month3_implementation_specification.md) and [activity review](month3_activity_review.md) distinguish planned research allocation from actual execution.
