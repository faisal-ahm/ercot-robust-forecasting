# Data-Failure Taxonomy

A failure scenario is represented as:

`F = (source, variable, failure_type, severity, duration, scope, onset_rule, seed)`

This forces later experiments to vary one documented dimension at a time rather than vaguely referring to "bad data."

| Failure type | Definition | Why it differs scientifically | Planned examples |
|---|---|---|---|
| Explicit missingness | Value is absent/NaN | The model/recovery layer knows information is unavailable | 5/10/20/30/40% random weather missingness |
| Single-station outage | All selected fields from one station unavailable over a contiguous block | Tests temporal outage duration and geographic redundancy | 1/3/6/12/24 h per station |
| Multi-station outage | Two, three or four stations unavailable together | Tests geographic redundancy failure | all combinations or controlled subsets |
| Load telemetry gap | Recent demand lag(s) unavailable | Directly attacks the strongest likely predictors | newest 1/2/3/6/12/24 h missing |
| Stale/frozen value | A previous valid value is repeated while appearing numerically valid | Harder to detect than NaN; can create false confidence | freeze 1/3/6/12/24 h |
| Timestamp shift | Correct observations attached to the wrong time | Values remain plausible but temporal relationship is corrupted | +/-1, +/-2, optionally +/-3 h |
| Magnitude corruption | Value numerically perturbed | Simulates sensor/reporting errors without missingness | +/-10/25/50% weather or lagged demand |
| Natural source gap | Value absent in agency source before artificial injection | Must remain distinguishable from simulated failures | provenance mask, never silently relabeled |

## Recovery families to compare later
Weather: forward fill, linear interpolation where causally permitted, previous-hour value, same hour previous day, estimate from remaining stations, and native missing-value handling where supported.

Demand: previous available value, same hour previous day, same hour previous week, weighted daily/weekly historical estimate, and explicitly justified interpolation only when it does not use future information.

## Causal constraint
A recovery method is invalid for a real-time forecast if it uses observations that would occur after the forecast issue time. For example, ordinary two-sided interpolation can be useful for retrospective data repair but cannot be described as an operational recovery method unless the future endpoint was actually available.
