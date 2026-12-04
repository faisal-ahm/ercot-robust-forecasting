# Month 3: controlled observation failures and causal recovery

This is the implemented November 2026 protocol. The approved design is retained in `month3_implementation_specification.md`; execution metadata records the actual December 4, 2026 run. The November workload allocation is a plan for researcher review, not a certification of hours worked.

## Scientific question and continuity

October established clean one-hour-ahead forecasts. November asks how those same fitted models behave when the information available to them is damaged, and whether simple causal repairs recover forecast availability or accuracy. A model that accepts missing inputs may still make poor predictions. Conversely, a model that returns fewer predictions may appear accurate only because its hardest hours disappeared. Both error and coverage are therefore required.

Dataset v1.0 remains byte-for-byte unchanged. The original HGB-B, RF-B and Ridge-F fitted pipelines, their model selection, and the three naive baselines remain the October comparison set. HGB-B remains the official validation-selected reference. November adds one separately fitted HGB-C with the already evaluated October C hyperparameters; it does not retune or replace the reference. C uses four separate station temperatures and their heating/cooling terms. Ridge-F uses their regional mean. B has no weather inputs.

## Fixed populations and information availability

The final cohort contains the same 25,065 targets from 2023 through 2025 as October: 8,314, 8,470 and 8,281 by year. The engineering pilot has its own 8,207 eligible 2022 targets and its own fingerprint. The final models were trained through 2022, so pilot scores are engineering checks, not out-of-time accuracy evidence.

Feature construction preserves the complete hourly UTC grid before selecting this cohort. Original natural gaps and artificial failures have different records. Target truth is read from the immutable clean dataset, never from the corrupted source stream. No new clean-eligibility filter is applied after an intervention. Every fixed-cohort target stays in the coverage denominator.

At target time tau, demand inputs use observations through tau-1. Weather uses the latest completed bucket tau-2. Calendar features describe the target hour in America/Chicago. Lags of 24 and 168 are elapsed UTC hours, including DST transitions. The retrospective availability assumption does not measure actual historical publication delays or revisions.

Only evaluation-period sources are injected, detected or repaired. Earlier source history remains unchanged. Failed history is persistent, without later backfill: a gap can continue affecting lagged and rolling features after the current feed resumes. Missing or flagged donors can never be replaced by previously repaired donors.

## Experiment design

| Family | Base configurations | Five-seed realizations | Primary model-policy evaluations |
|---|---:|---:|---:|
| Random temperature deletion | 5 | 25 | 225 |
| Single-station outages | 20 | 100 | 900 |
| Multi-station outages | 22 | 110 | 990 |
| Demand telemetry gaps | 6 | 30 | 900 |
| Demand spikes | 4 | 20 | 240 |
| Demand sustained bias | 8 | 40 | 480 |
| Temperature sustained bias | 30 | 150 | 600 |
| Total | 95 | 475 | 4,335 |

There are 46 additional clean/control evaluations, giving 4,381 in the main holdout run. The pilot has 140 and the independent seed-101 replay has 913, for 5,434 logical evaluations. There are also 770 HGB-B/RF-B weather input-invariance checks. Those reuse verified clean predictions and are not additional inference experiments. The five failure seeds are 101, 202, 303, 404 and 505; the supplementary model seed is 42.

Random streams use PCG64 initialized from SHA-256 of JSON stream keys, converted to little-endian unsigned words for SeedSequence. Keys include the stream namespace, period, seed and applicable station/year. Model, recovery policy and severity do not influence shared event placements. Station order is DFW, Houston, Austin, San Antonio. Scenario IDs include the full configuration, including severity and station scope.

Random missingness deletes exactly floor(p*N) observed temperature cells per station and UTC year, at p=0.05, 0.10, 0.20, 0.30 and 0.40. The source period ends at final target time minus two hours. One ranked permutation per station/year makes the masks nested across rates. This is exact-count random deletion, not independent Bernoulli deletion.

Every block scenario uses one source onset per month (36 final, 12 pilot). Candidate onset selection requires 24 consecutive finite demand values and all four temperatures; the maximum 24-hour block plus 168-hour tail must fit inside that month. Selection uses source availability, never forecast residuals. Every scope, sign, magnitude and duration uses the same monthly onset for a given seed. Single-station durations are 1, 3, 6, 12 and 24 hours. Multi-station scopes are all six pairs, all four triples and all four stations, at 6 and 24 hours. Station outages mask all four weather fields, but only temperature enters the November weather models.

Demand gaps have lengths 1, 2, 3, 6, 12 and 24 hours. A gap of length L has a structural full-model footprint of L+167 target hours because of the 168-hour rolling window. Each individual lag and rolling feature footprint is also saved. A naive model is affected only at its own lag. Weather source s first affects target s+2.

Spikes use exactly floor(0.01*N) observed demand source hours per year, selected through holdout end minus 168 hours. Positions and nearly balanced positive/negative signs are reused at magnitudes 1%, 5%, 10% and 20%. Adjacent selections are permitted and realized source-run lengths are stored. Sustained demand bias applies each signed magnitude for 24 hours. Temperature bias applies +/-1, +/-3 or +/-5 degrees C to each individual station and all four together for 24 hours.

### Placement preflight interpretation

`onset_candidate_counts.csv` records candidate counts in all 48 required months. `sampled_event_preflight.csv` records every sampled duration's eligible-target count. Every maximum-duration event and every complete realization has meaningful affected targets. Nine one-hour weather event windows fall on targets already excluded by October's clean-cohort rules. They remain in the source experiment and are not resampled. This preserves the approved availability-only event selection and fixed population; it does not relax the source-placement rules or imply that each isolated one-hour event contributes an error observation.

## Recovery algorithms

| Policy | Rule at a missing or flagged source cell |
|---|---|
| raw | Preserve the received stream. Native HGB/RF numerical-NaN handling is permitted after verification. Ridge and naive models abstain when their required inputs are absent. |
| W-FF6 | Most recent received finite value from the same station, no older than six hours. |
| W-D24 | Same station at exactly 24 hours earlier; otherwise W-FF6. |
| W-SP | Mean of available same-time donor stations after development-calibrated monthly median pair offsets; otherwise W-D24. |
| W-AVG | Ridge-only available-station temperature mean and recomputed hinges. All missing means unavailable. Complete rows retain their original arithmetic path. |
| D-FF3 | Most recent received finite demand, no older than three hours. |
| D-D24 | Exact 24-hour donor; otherwise D-FF3. |
| D-W168 | Exact 168-hour donor; otherwise D-FF3. |
| D-MIX | Equal mean of available 24/168-hour donors, one donor if only one is available; otherwise D-FF3. |
| detect-demand | Flag numerical anomalies, then apply D-MIX with flagged donors excluded. |
| detect-weather | Flag numerical anomalies simultaneously, then apply W-SP with flagged donors excluded. |

Spatial offsets are medians of target-station minus donor-station temperatures, calibrated by UTC month. A month needs 200 observed pairs, otherwise an all-development offset is used if it has 200 pairs; otherwise that donor is unavailable. Spatial reconstruction is simultaneous: a repaired station never becomes another station's donor. W-AVG adapts only Ridge's regional aggregate and is not represented as reconstruction of individual C station predictors.

Repair provenance records source index, column, recovered value, method, donor indices and columns, flag status and unresolved cells. Donor age is exactly the source index difference on the verified hourly grid. No original clean values or injection masks enter the recovery API.

## Numerical detectors

Demand scores are absolute one-hour relative change (development 99.9th percentile) and absolute relative deviation from the available 24/168-hour seasonal mean (99.5th percentile). Their logical OR is used; nonpositive and infinite values are also flagged. Relative denominators are floored at 1 MWh. Missing values are not treated as observed anomalies.

For each station, temperature uses deviation from the median offset-adjusted other stations (requires at least two donors; 99.5th percentile) and absolute same-station 24-hour change (99.9th percentile). All flags are computed from the raw received stream before any correction. Prior flags or repaired values do not feed into later detector scores. Correction donors exclude flags. This is a deliberately simple fixed detector, not an oracle and not an adaptive holdout-trained model.

Pilot parameters use data through 2021. Final parameters use data through 2022 and are frozen before final experiments. No evaluation quantiles are used. The final high-demand threshold is the eligible development cohort's 95th percentile, 63,989.2 MWh.

TP, FP, FN, TN, precision, recall and false-positive rate are evaluated on originally observed source cells against the artificial injection labels. A clean-reference alert is not proof of a real-world sensor fault: original observations lack verified fault labels. Source reconstruction MAE is an auxiliary measure, not a substitute for forecast accuracy. Detector policies also run on zero-corruption inputs, so changes on clean inputs and incremental damage under the same detector can be separated.

## Forecast metrics and matched comparisons

Full, structurally affected, high-demand, affected high-demand, during-event, after-event, policy-affected and outside-original-affected changed populations are recorded, with annual all/affected splits. During demand gaps is defined by forecast origins within the failed source interval; weather uses its explicit two-hour target offset. The structural union is shared across models, with model-specific counts stored separately. Additional policy effects are measured by comparing corrupted-policy inputs against clean-policy inputs, including changes outside the raw corruption footprint. Continuous history is never reset at year boundaries.

Coverage = 100 * finite predictions / intended fixed targets. Error metrics use finite forecasts and explicitly show their count. They include MAE, RMSE, mean signed error (prediction minus truth), 95th-percentile absolute error and positive-target MAPE. Conditional accuracy must always be read alongside coverage.

Clean/raw and clean/recovered errors use their pairwise finite intersections. Accuracy recovery uses the finite clean/raw/recovered intersection:

`R = 100 * (MAE_raw - MAE_recovered) / (MAE_raw - MAE_clean)`.

R is undefined when the intersection is empty or the degradation denominator is no greater than 1e-6 MWh. Negative R and values above 100 are retained. Raw relative degradation is undefined when matched clean MAE is no greater than 1e-6. Absolute errors accompany these percentages.

Availability restoration counts raw-unavailable/recovered-valid targets. On exactly those targets, the tables record recovered and clean MAE/RMSE and their difference. No raw error is invented for an unavailable forecast. Lost forecasts and net coverage changes are separate. Detector comparisons retain the original clean benchmark, the same-policy clean benchmark, and the incremental corrupted-policy error on matched timestamps.

Across-seed summaries retain each base configuration, model, policy, period and population. They report mean, sample SD, median, minimum, maximum and undefined count. All five seed values remain in the underlying tables. Descriptive shading in plots is one SD, not a confidence interval. Repeated hourly observations across seeds are not treated as independent samples for significance testing.

## Artifacts, exact storage and verification

The small approved layout adjustment is to put each phase under `results/month3_robustness/runs/{pilot,holdout,replay}` and each realization beneath its phase. Cohort/truth and clean prediction tables are stored once per phase. Source masks, events, feature dependencies, recovery provenance, model-policy cohorts, predictions, metrics and comparisons are colocated per scenario. This keeps checkpoint boundaries self-contained. Top-level CSV files provide the main holdout results.

Prediction Parquet files store **actual changed float64 values**, target indices and finite/unavailable status, compared bitwise with the clean reference. They do not store arithmetic subtraction deltas or discard small changes. Unchanged values reconstruct from the clean array. `load_prediction` validates indices/statuses; writes are immediately reconstructed and checked bitwise. Truth, timestamps and common predictions are not repeated per evaluation.

For the downloadable delivery, `scripts/compact_month3_predictions.py` losslessly reencodes these November prediction Parquets with Zstandard level 19 and byte-stream split numeric encoding when that reduces size. It checks every floating-point bit, target index, status, null location and schema before replacing any file. Only the corresponding checkpoint output byte hashes are updated; scientific specification fingerprints and execution timestamps are retained. `prediction_storage_compaction.json` records before/after sizes and hashes. Full forecast-metric reconstruction is repeated afterward. Regeneration may produce the original larger Parquet encoding with identical values; compaction is optional and does not rerun models.

Checkpoints contain the specification fingerprint, scenario/seed metadata, all model-policy evaluations, shared cohort/prediction hashes, data/model hashes, status and hashes for every output. Completed matching checkpoints require `--resume`. Partial directories, changed scientific code, incompatible settings, changed environment versions, unexpected files, missing files or corrupt outputs are rejected. After an interrupted write, retain the incomplete directory for diagnosis; move that directory outside `runs` before recomputing that scenario. Valid completed scenarios can then resume. Never edit the frozen artifacts in place to bypass a rejection.

The 913-evaluation replay uses a separate output tree and independently repeats source injection, recovery and prediction. Injection masks, cohort masks and prediction statuses must agree exactly; predictions must agree within atol 1e-6 MWh and rtol 1e-10. Full artifact validation reconstructs every forecast and every saved forecast-metric/comparison row without invoking injection, recovery or a forecasting model. Quick validation checks inventory, hashes, truth, fingerprints and completion counts without recomputing every metric.

Tests cover original pipelines, scenario counts, nested and paired masks, natural gaps, boundary behavior, lossless predictions including signed zero and adjacent floats, causal/prefix invariance, DST/year transitions, nonrecursive donors, flagged donors, model abstention/native NaNs, matched restored/lost cohorts, undefined and unclamped recovery, and checkpoint rejection. The existing 62 tests are retained. The full suite currently has 100 passing tests; final execution details are in `acceptance_checks.json`.

## Limitations and next stage

These are retrospective synthetic failures on October's eligible population, not estimates of observed operational outage frequencies. The holdout was previously inspected for EDA. Correlated natural faults, publication latency, stale telemetry, timestamp shifts, mixed faults and robustness-aware retraining are outside November. Station temperatures are a sparse regional proxy. Long-lived demand-history damage differs from systems that backfill observations. Native missingness support does not imply a model was trained to handle these failures well.

No recovery method is required to improve accuracy for the study to be valid. December should use these measured failure modes to motivate separately approved stale/delayed telemetry or retraining experiments, keeping the clean benchmark and fixed-population reporting intact.
