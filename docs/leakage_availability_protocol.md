# Information Availability and Leakage Protocol

## Rule
A feature for a forecast issued at time `t` is valid only if its value and the information used to construct it are defined as available by time `t` under the chosen experimental regime.

## Two regimes
### A. Retrospective one-step robustness benchmark
Assume the hour-ending demand value `D_t` and observed weather through `t` are available when issuing the `t+1` forecast. This is the primary benchmark because it directly studies how forecasting degrades when telemetry that is normally present becomes missing/stale/corrupt.

### B. Strict reporting-latency sensitivity analysis
EIA requires demand submission within 60 minutes after the reported hour ends, so `D_t` may not be available exactly at the boundary in a live system. A later sensitivity experiment will enforce an explicit one-hour reporting delay (e.g., newest load observation `D_(t-1)`) or a documented issue-time delay.

Regime A must not be described as a literal zero-latency production implementation.

## Candidate-feature audit
| Candidate | Retrospective benchmark | Strict boundary-time interpretation | Leakage risk |
|---|---|---|---|
| D_t | allowed by benchmark assumption | potentially unavailable due EIA reporting lag | availability assumption |
| D_(t-1), older load | yes | yes | low |
| observed weather at/before t | yes if report time <= t | yes subject to observation receipt | low |
| observed weather t+1 | no | no | target-time leakage |
| D_(t+1) | no | no | direct target leakage |
| trailing rolling mean ending at t | yes | depends on newest included observation | low if shifted correctly |
| centered rolling mean at t | no | no | future leakage |
| whole-dataset normalization fit before split | no | no | train/test leakage |
| interpolation using a future endpoint | retrospective repair only | no | operational leakage |

## Preprocessing rule
Transformations that learn parameters (scalers, imputers, encoders with learned statistics) must be fit on the training fold only. Dataset-wide descriptive QA is permitted, but model inputs may not inherit statistics computed from the locked future holdout.

## Implemented Month-2 contract

Rows are indexed by target timestamp `tau`, with `origin_time = tau - 1h` and `y_true = D_tau`. Demand features use only timestamps at or before the origin. Trailing summaries are computed after a one-row shift on the continuous UTC grid; full windows are required. Gaps are never removed before shifts, and no interpolation, backward fill or target imputation occurs.

The September weather table's bucket `b` contains reports during `[b, b+1h)`. A report at 12:53 is stored at 12:00, but cannot be used by a forecast issued at 12:00. Therefore the latest completed bucket at origin `t` is `t-1h`; target-indexed weather is shifted by two rows. Buckets are assumed available after closing under the retrospective benchmark. Actual receipt times and revisions are not available, so production latency remains a later sensitivity question.

Known-in-advance calendar values describe the target's America/Chicago hour, weekday and month. Full fixed category lists do not learn information from future samples. Numerical scaling is fit only on training data inside an estimator pipeline. HGB uses fixed iteration counts with internal early stopping disabled. No random split is used.

A common complete-case mask is computed without statistical fitting. It defines which hours can be scored across all candidate feature sets; it is not a repair strategy. Training-derived high-demand and temperature thresholds never use validation or holdout values. Later observed targets may be used as lagged history at later origins, but never to fit a model for an earlier origin. Tests perturb future demand/weather, compare prefix and full feature construction, verify training-only scaling and reject unmatched model cohorts.

Selection artifacts are bound to code, configuration and software fingerprints. The specification is written before holdout execution and locks the development CSV/Parquet hashes. Later diagnostics cannot change selected parameters. The final 2023–2025 period was inspected in September EDA; its role is exclusion from Month-2 selection, not complete prior blindness.
