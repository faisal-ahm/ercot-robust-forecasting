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
