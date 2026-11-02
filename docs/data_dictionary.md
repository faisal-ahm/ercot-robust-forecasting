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
