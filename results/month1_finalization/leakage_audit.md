# Month-1 Leakage and Information-Availability Audit

## Dataset inspected

- Rows: 92,082
- UTC coverage: 2015-07-01 06:00:00+00:00 through 2025-12-31 23:00:00+00:00
- Columns: 19

## Findings

1. The Month-1 base table contains contemporaneous demand, station weather observations, and timestamps. It does **not** yet contain engineered lag, rolling, lead, or forecast-target columns.
2. Columns with names suggestive of future/lead information detected automatically: none.
3. `demand_mwh` is the observed demand series. For one-hour-ahead modeling, the eventual target must be constructed as demand at `t+1`; the feature row at `t` must not contain that future value.
4. `datetime_local` is derived from the canonical UTC timestamp and is safe for calendar-feature derivation.
5. Current weather columns are observations aligned to the same canonical hour. A later operational interpretation must state the assumed observation/reporting availability at forecast time; no observed `t+1` weather may be used unless it is explicitly replaced by a legitimate weather forecast product.
6. Any rolling statistic added later must be trailing only. Centered windows are prohibited because they include future observations.
7. Missing target values remain missing. They must be excluded from target scoring rather than imputed as ground truth.
8. Missing historical load/weather inputs may be retained for the robustness study, because those are precisely the failure conditions to be simulated and repaired later.

## Month-1 decision

Dataset v1.0 is a **base observational table**, not a model-ready supervised matrix. Feature engineering and chronological splitting remain separate steps so future information cannot leak into Month-1 preprocessing.
