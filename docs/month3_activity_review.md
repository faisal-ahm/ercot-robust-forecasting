# Proposed November 2026 activity allocation for researcher verification

The approved allocation is 89 hours across 21 days. This is **not a completed or signed time log**. Faisal Ahmad must confirm the work actually performed, dates and hours before using it administratively. The automated implementation and experiment timestamps record December 4, 2026; they are not backdated to these proposed November dates. Unattended compute time is not interchangeable with researcher labor.

The detailed dependencies and acceptance conditions remain in the approved `month3_implementation_specification.md`. Mondays are 9:00 AM to 2:00 PM; other listed weekdays are 9:00 AM to 1:00 PM, America/Chicago. Weekends are excluded; the approved allocation does not exclude holidays.

| Proposed date | Hours | Activity to verify | Supporting implemented artifacts |
|---|---:|---|---|
| Nov 2 | 5 | Repository preflight, compatible environment, benchmark parity and existing tests | `requirements/month3-constraints.txt`; `preflight.json`; preservation manifest; existing tests |
| Nov 3 | 4 | Truth/cohort contracts, supplementary HGB-C fit and clean reference | `robustness/experiments.py`; phase cohorts; HGB-C binary and metadata |
| Nov 4 | 4 | Scenario schema, deterministic randomization and event placement | `robustness/scenarios.py`; `test_failure_injection.py`; candidate-count CSV |
| Nov 5 | 4 | Source injection, masks and preservation checks | Scenario source masks/events; preservation manifest; injection tests |
| Nov 6 | 4 | Target-free inputs, model adapters and matched metrics | `robustness/inputs.py`; `robustness/evaluation.py`; evaluation tests |
| Nov 9 | 5 | Random temperature deletion scenarios | 25 realized scenarios; nested exact-count masks; seed summaries |
| Nov 10 | 4 | Single-station outage scenarios and negative controls | 100 realized scenarios; `control_checks.csv`; duration figure |
| Nov 11 | 4 | Multi-station outage scenarios | 110 realized scenarios; station-subset figure and tables |
| Nov 12 | 4 | Demand gaps and lag/rolling propagation | 30 realized scenarios; feature dependencies; propagation figure |
| Nov 13 | 4 | Demand and temperature numerical corruption | Spike/bias scenarios; paired signs/positions; realized-statistics records |
| Nov 16 | 5 | Demand recovery and causal donor verification | `robustness/recovery.py`; repair provenance; recovery tests |
| Nov 17 | 4 | Weather recovery and station reconstruction | Monthly offsets; W-SP provenance; all-station and available-mean tests |
| Nov 18 | 4 | Development-calibrated numerical detectors | Pilot/final recovery parameter JSON; detector controls; detection metrics |
| Nov 19 | 4 | Integrated recovery evaluation and affected cohorts | `comparisons.csv`; restored accuracy table; outside-affected slices |
| Nov 20 | 4 | Engineering pilot, profiling, defect resolution and freeze | 140 pilot evaluations; pilot manifest; `experiment_spec.json` |
| Nov 23 | 5 | Main weather and demand-gap experiments | Completed five-seed scenario checkpoints and outputs |
| Nov 24 | 4 | Numerical experiments and clean detector controls | Numerical scenario checkpoints; zero-control forecasts |
| Nov 25 | 4 | Comparative analysis, severity effects and seed variability | Metrics/comparison seed-summary CSVs; report case seed values |
| Nov 26 | 4 | Figures, tables and report drafting | `analysis/robustness.py`; figures; November report source |
| Nov 27 | 4 | LaTeX report, PDF and numerical reconciliation | November TEX/PDF; analysis manifest; artifact validation |
| Nov 30 | 5 | Final tests, replay, preservation and documentation | Replay checks; acceptance checks; delivery inventory; Windows guide |
| Total | 89 | Researcher confirmation required | Historical time log remains unchanged |

Paths without a prefix refer to `results/month3_robustness`, `src/ercot_robust`, or `tests`, according to the artifact type. The final delivery inventory gives exact paths.
