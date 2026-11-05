# Month-1 Data Dictionary

## Demand table
| Column | Type | Unit | Meaning |
|---|---|---|---|
| datetime_utc | timezone-aware timestamp | UTC | source-normalized hour-ending timestamp |
| demand_mwh | float | MWh for hour | ERCO actual demand reported for that hourly interval |

## Weather station canonical columns
For station prefix `dfw`, `houston`, `austin`, or `san_antonio`:

| Suffix | Unit | Source |
|---|---|---|
| `_temp_c` | degC | HourlyDryBulbTemperature |
| `_dewpoint_c` | degC | HourlyDewPointTemperature |
| `_relative_humidity_pct` | % | HourlyRelativeHumidity |
| `_wind_speed_ms` | m/s | HourlyWindSpeed |

## Temporal/provenance columns
| Column | Meaning |
|---|---|
| datetime_local | UTC converted to America/Chicago after joining |
| station_id | GHCN identifier in raw station record (interim station tables) |

## Missingness policy
NaN means unavailable/unparseable from the current source record. Month 1 does not silently impute primary data. Later recovery experiments must create separate repaired columns or explicit provenance flags.

## Month-2 supervised table

Generated at `data/processed/month2/supervised.parquet`; the frozen v1 schema remains unchanged.

| Field or family | Meaning |
|---|---|
| `target_time`, `origin_time` | UTC target and forecast issue timestamps, one hour apart |
| `y_true` | Unimputed `demand_mwh` target, including missing values |
| `demand_lag_{1,2,3,24,48,168}` | Historical demand at the named elapsed-hour lag |
| `demand_mean_{24,168}`, `demand_std_{24,168}` | Shifted complete trailing windows; population standard deviation |
| `demand_change_1h` | `demand_lag_1 - demand_lag_2` |
| `target_hour`, `target_weekday`, `target_month` | Local target calendar values; weekday Monday=0 |
| `{station}_{variable}_available` | September weather value shifted two target rows |
| `mean_temperature_c` | Mean of all four available station temperatures; missing if any is missing |
| `heating_degree_c`, `cooling_degree_c` | Nonnegative temperature departures below/above 18 degC |
| `weather_bucket_time` | Start of the completed bucket used at the origin |
| `is_weekend`, `season`, `local_date` | Diagnostic-only local calendar fields |
| `excluded_warmup`, `excluded_target`, `excluded_demand_history`, `excluded_weather` | Overlapping exclusion reasons; no automatic repair |
| `eligible_clean` | No exclusion reason is active |

Prediction tables contain `target_time`, `origin_time`, `y_true`, `y_pred`, `model`, `feature_set`, `fold`, `phase` and training-derived high-demand/cold/hot thresholds. Each phase has one row per eligible timestamp per model. Fitted artifacts contain the entire preprocessing/estimator pipeline.

`validation_scores.csv` distinguishes initial tuning, any final retuning and selected-model summaries in `stage`. Tuning rows retain fold, parameter JSON, train MAE, fit/predict time and encoded feature count. `feature_comparison.csv` uses fixed selected C parameters for controlled family/ablation comparisons. Selected summaries and `holdout_scores.csv` report years and `pooled`; pooled means are not the model-selection macro average. `slice_metrics.csv` includes year/pooled diagnostic groups and fixed event windows. `residual_diagnostics.csv` includes the number of actual timestamp pairs at each lag. `cohort_summary.csv` reports the union excluded and overlapping reasons, plus training-threshold high-demand coverage for scored years. Blank metric cells mean undefined or unavailable, never a fabricated zero.
