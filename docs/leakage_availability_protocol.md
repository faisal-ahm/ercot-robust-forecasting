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
