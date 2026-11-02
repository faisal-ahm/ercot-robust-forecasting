# EIA-930 Source Validation

## Source

Primary source: U.S. Energy Information Administration Form EIA-930 / Hourly Electric Grid Monitor.

- balancing authority: `ERCO`
- record type: `D`
- frequency: hourly
- canonical project time: UTC
- target column: `demand_mwh`

## Historical coverage

EIA publishes pre-2019 operating data separately from the current API series. The acquisition code therefore combines:

- `EBA-pre2019.zip` for data before 2019;
- EIA API v2 `electricity/rto/region-data` for 2019 onward.

The processed ERCOT series used for Dataset v1.0 covers **2015-07-01 06:00 UTC through 2025-12-31 23:00 UTC**.

## Data checks

The final hourly grid contains **92,082 timestamps**. There are no duplicate UTC timestamps after normalization. Missing target values are retained as missing rather than filled during dataset construction.

The project stores the source value as `demand_mwh`, matching EIA's hourly energy unit.

## Source links

- https://www.eia.gov/opendata/
- https://www.eia.gov/opendata/browser/electricity/rto/region-data
- https://www.eia.gov/opendata/bulk/EBA-pre2019.zip
