# Time Alignment Specification

## Canonical key
`datetime_utc` is the only physical join key.

## EIA
Treat the EIA/PUDL normalized demand timestamp as an **hour-ending UTC label**. The source record remains unchanged; downstream feature code must know that a value labeled time `t` summarizes the preceding reported hourly interval.

## NOAA LCDv2 station-year CSV
Parse `DATE` directly as UTC because LCDv2's hourly observations are derived from GHCNh, whose observation time fields are UTC.

Do not apply a fixed `UTC-6` or `UTC-5` adjustment before the join.

## Local calendar time
After UTC alignment, derive:

`datetime_local = datetime_utc.tz_convert("America/Chicago")`

The timezone database handles DST transitions:
- spring transition: local 02:00 is absent;
- fall transition: local 01:00 occurs twice with different UTC offsets.

UTC remains continuous and unique across both cases.

## Unit tests implemented
`test_utc_to_chicago_handles_dst_without_fixed_offset` checks four known transition-side timestamps. It verifies both the nonexistent spring 02:00 and repeated fall 01:00 behavior.

## Hourly weather aggregation
Station data can contain observations at minutes other than `:00` and potentially multiple reports per hour. Month-1 canonicalization floors each UTC report to the UTC hour and keeps the **last valid report for each weather variable within that hour**. The unaggregated cleaned record is retained separately in a full data execution so this aggregation can be audited or changed.

This choice is deterministic and operationally interpretable: later-in-hour reports contain the newest observed state. It must not be confused with a mean over future observations from the next hour.

## Month-2 forecast rows

| Field | Physical time |
|---|---|
| `target_time` | EIA hour-ending label `tau` |
| `origin_time` | `tau - 1 hour` |
| `demand_lag_k` | EIA value labeled `tau - k hours` |
| `demand_mean_w`, `demand_std_w` | Full window from `tau-w` through `tau-1`, inclusive |
| `weather_bucket_time` | `tau - 2 hours`, bucket closes at the origin |
| calendar fields | Target label converted to America/Chicago |

The frozen Month-1 table is not shifted or rewritten. Month-2 features apply the availability offset when reading it. Station values inside a bucket may come from different minutes under September's last-valid-per-variable rule, but every contributing report precedes bucket closure. No historical publication-latency claim is inferred.

Daily and weekly naive baselines are 24 and 168 elapsed UTC hours, including DST transitions; they are not always the same local clock hour across DST. Daily peak metrics instead use complete local calendar days, retaining both repeated fall-back hours. Residual correlations use timestamp joins at elapsed-hour offsets and never bridge a missing timestamp by treating adjacent retained rows as adjacent hours.
