> Approved planning snapshot. Statements below about implementation not yet starting describe the planning-stage audit. Completed implementation, actual execution and findings are documented in `month3_robustness_protocol.md`, the result manifests and the November progress report.

# November 2026 - Independent Audit and Proposed Implementation Specification

**Project:** Robust Short-Term Electricity Demand Forecasting Under Data Quality Failures: An ERCOT Case Study  
**Author:** Faisal Ahmad · **Supervisor:** Professor Negin Fraidouni · **Department:** CSE, UT Arlington  
**Review date:** December 3, 2026, America/Chicago  
**Status:** Proposed for approval. Planning and isolated diagnostics only; November implementation has not started.

The supplied repository is a usable October foundation. No additional files or information are needed to finalize this plan. The approved November scope is scientifically worthwhile and feasible on a CPU. Its validity depends on retaining a fixed evaluation cohort, separating targets from damaged telemetry, explicitly measuring unavailable forecasts, and implementing recovery at the source-observation level.

The November dates below are the requested workload allocation, not evidence that these activities occurred on those dates. Actual execution timestamps and researcher-confirmed work records must reflect what genuinely happened.

## A. Repository audit

### Independently verified

The actual attachment is `ercot-robust-forecasting(4).zip`; the prompt names `(3).zip`. The archive's content establishes continuity with the expected October state, although this does not establish byte-for-byte equality with the previous ZIP.

| Check | Observed result |
|---|---|
| ZIP integrity | CRC verification passed for all entries |
| Archive bytes / entries | 299,325,763 bytes; 632 entries, including directories |
| Extracted regular files | 437, including Git metadata and caches |
| Latest commit | `ef72a38` - Add October clean-data forecasting benchmark |
| Previous commit | `98aac7c` - Add September research foundation and dataset pipeline |
| Working tree | Clean; Git integrity check found no corruption, only unreferenced objects |
| Frozen input | SHA-256 equals the accepted October checksum |
| Shape / coverage | 92,082 × 19; 2015-07-01 06:00 UTC through 2025-12-31 23:00 UTC |
| UTC grid | Complete, ordered, hourly, unique; zero duplicate timestamps |
| Demand | 241 missing; observed values finite and positive, range 24,763-85,544 MWh |
| Clean cohort | 86,574 timestamps |
| Final development fit | 61,509 timestamps through 2022 |
| Development validation | 32,938 timestamps across 2019-2022 |
| Holdout | 25,065 timestamps: 8,314 / 8,470 / 8,281 in 2023 / 2024 / 2025 |
| Supervised table | Reconstructed in memory with existing functions; exactly equals the saved table |
| Science / configuration / cohort fingerprints | Match October's frozen specification |
| Manifest-listed scientific artifacts | All 18 hashes match, including models, predictions, score tables and figures |
| Saved prediction targets | Match original frozen demand at their UTC target timestamps |
| Saved scores | All six models' annual and pooled validation/holdout metrics reconcile with saved predictions |
| Existing tests | 62 passed on Python 3.12.16; no failures; one harmless physical-core detection warning |
| September fixture | Passed in an isolated destination: 240 hourly rows, one missing demand value, four missing Austin temperatures |
| Preservation | All 437 extracted files matched the pre-inspection byte hashes; no additions or deletions inside the extracted repository |

Archive SHA-256: `fd60356d2458fdaea4ae14db1cbde73ea022246de0a736090582f3f839099707`.

Frozen dataset SHA-256: `c4fc9d0c55b7e95754786ea8e06c374cd131c6d4c9591b779a7a4b5afd10dac8`.

The 19 columns are two timezone-aware timestamps, `demand_mwh`, and four variables for each of `dfw`, `houston`, `austin`, and `san_antonio`: `temp_c`, `dewpoint_c`, `relative_humidity_pct`, and `wind_speed_ms`. Temperature and dew point use °C, humidity %, wind m/s, and demand MWh per hourly interval. Natural temperature gaps total 170, 156, 607, and 154 respectively. These remain distinct from synthetic failures.

### Architecture and completed work

September contains EIA pre-2019 bulk/API acquisition, NOAA station-year acquisition, numeric parsing, last-valid-per-hour weather aggregation, UTC joins, natural-gap audits, EDA, source/time documentation, the frozen dataset, fixtures, and its report. October adds causal feature modules, chronological folds, baselines, preprocessing/estimators, selection/freezing, predictions, diagnostics, six figures, the report pair, and the cumulative log.

Useful existing boundaries are `features/{demand,weather,calendar,dataset}.py`, `modeling/{models,baselines,validation,metrics,benchmark}.py`, and `analysis/forecasting.py`. Pure feature and metric functions are reusable. The October benchmark runner is not a safe Month 3 entry point: its stages can refit models, overwrite predictions, update manifests, and edit the October report.

The implemented feature sets are:

| Set | Inputs | Encoded columns |
|---|---|---:|
| A | Six demand lags, four complete rolling summaries, hourly demand change | 11 |
| B | A plus target local hour, weekday, month | 54 |
| C | B plus four station temperatures and heating/cooling terms | 60 |
| D | C plus station dew point, humidity, wind | 72 |
| E | C without rolling summaries | 56 |
| F | B plus strict regional temperature and heating/cooling terms | 57 |
| G | B plus four station temperatures | 58 |

Set C does **not** directly include the regional mean column. Its heating/cooling features depend on that mean; it also consumes every station temperature separately. Set F consumes the regional mean directly. The regional mean and hinges become missing when any station temperature is missing.

The clean cohort requires all 16 weather variables, even for models that do not use them. This is an intentionally common October comparison population, not a suitable post-failure filtering rule.

| Model | Selected set | Mean annual development MAE | Pooled holdout MAE | Holdout RMSE |
|---|---|---:|---:|---:|
| HGB, official reference | B | 295.90 | 489.47 | 875.31 |
| Random Forest | B | 356.37 | 547.64 | 848.04 |
| Ridge | F | 353.72 | 410.34 | 557.49 |
| Persistence | Lag 1 | 1,466.64 | 1,517.98 | 1,886.60 |
| Daily naive | Lag 24 | 2,451.24 | 2,383.16 | 3,408.41 |
| Weekly naive | Lag 168 | 4,379.19 | 4,454.27 | 6,239.39 |

All errors above are MWh. Mean annual validation MAE differs slightly from pooled validation MAE; selection uses the former. HGB remains the official reference despite Ridge's lower holdout error.

Saved pipelines match the frozen settings: HGB learning rate .05, 400 iterations, 31 leaves, minimum leaf 20, L2=1, early stopping off, seed 42; RF 200 trees, depth 24, minimum leaf 5, max_features=1, bootstrap on, seed 42; Ridge alpha=10 with training-fitted standardization and the existing fixed calendar encoding.

HGB-C already has four development-fold scores under these same HGB parameters: 278.42, 255.46, 265.15 and 396.20 MWh, averaging **298.81**. No new feature or hyperparameter search is needed. There is no saved final HGB-C model in the archive.

### Compatibility and diagnostic results

The starting environment lacked PyArrow, pytest and requests and had different numerical-library versions. These were supplied outside the repository for this audit.

| Component | October manifest | Audit environment |
|---|---|---|
| Python | 3.12.14 | 3.12.16 |
| NumPy | 2.5.4 | 2.5.4 |
| pandas | 3.1.0 | 3.1.0 |
| PyArrow | 26.0.0 | 26.0.0 |
| SciPy | 1.18.1 | 1.18.1 |
| scikit-learn | 1.9.1 | 1.9.1 |
| joblib | 1.6.0 | 1.6.0 |
| threadpoolctl | 3.7.0 | 3.7.0 |

Original model binaries loaded without version warnings. Predictions across all 25,065 holdout targets differed from saved predictions by 0 for HGB, 0 for Ridge, and at most 1.46×10⁻¹¹ MWh for RF. They pass October's `atol=1e-6`, `rtol=1e-10` criterion. This is verified prediction compatibility with a documented Python patch-version difference, not an assertion that the entire original machine was recreated.

Direct fitted-pipeline probes, bypassing only October's strict input gate, accepted a missing demand lag, all missing demand features, and all missing numerical features for both HGB and RF. Outputs were finite. Ridge rejected NaN. Structural acceptance is not evidence of good predictive accuracy: the models were trained on complete cases. Official scikit-learn documentation also cautions against loading persisted models across library versions and describes missing-value routing for both tree families [1-3].

A synthetic source probe confirmed that one missing demand observation at source index 250 affects each lag at 250+lag, the change feature at 251-252, the 24-hour summaries at 251-274, and the 168-hour summaries at 251-418. Removing all temperatures on a temporary copy left the B input matrices exactly unchanged.

### Discrepancies and verification limits

- Both current October report hashes differ from the run manifest. The current PDF and LaTeX contain the reconciled scientific results and six-page report structure. Preserve them and record their current hashes in November's preservation record. The manifest's older report bytes are not sufficient here to prove every intervening edit was formatting-only; there is no reason to regenerate the benchmark.
- Of 49 historical raw-manifest entries, 46 match; `erco_demand_2019_2025.jsonl` is absent; the EIA and NOAA manifest JSON files have changed. The combined EIA extract and all 44 station-year CSVs are present. This limits exact historical acquisition replay, not November evaluation of the accepted frozen input.
- The September promotion script still expects the original historical serialization hash; the supplied v1 directory contains the Parquet without the old promotion marker/manifest. October's config/specification bind the accepted replacement serialization. Do not rerun promotion or rewrite September provenance.
- Git metadata and caches are packaging clutter, not scientific defects.
- Python 3.11 testing and the original research fits are supported by historical artifacts, not rerun during this audit. Existing synthetic tests do perform small fixture fits; none retrains an October research model.
- Full source reacquisition and raw-to-v1 reconstruction were intentionally not performed. Real-world publication latency, sensor-fault prevalence, and human hours worked cannot be inferred from these diagnostics.

## B. Assessment of the preliminary November plan

The approved direction, source-level failure injection, fixed models, five realizations, chronological separation, and additional weather-dependent HGB are sound. Missingness, outages and numerical bias test genuinely different weaknesses. Keeping stale values and timestamp shifts for December is appropriate.

The preliminary plan leaves several consequential choices unresolved: event frequency, persistent versus backfilled gaps, exact missingness denominator, recovery donor rules, model-specific NaN behavior, target isolation, affected cohorts, detector false positives, and an explicit experiment budget. Without those decisions, apparently better error could simply reflect fewer predictions or hidden access to original values.

Redundant work would include attacking unused weather variables across every magnitude, repeating HGB-C model selection, running every model under every weather scenario, and redoing October fits. Missing controls include applying anomaly detectors to clean observations, checking RF native missingness, and distinguishing regional-mean reconstruction from missing station reconstruction.

## C. Proposed corrections

All rows are essential to the recommended primary design; optional extensions are identified later.

| Preliminary choice | Problem | Replacement and justification | Workload / repository impact |
|---|---|---|---|
| Reuse clean evaluation flow | `model_matrix()` rejects NaN; re-filtering loses failed forecasts | Add a robustness adapter; retain the original cohort and explicit prediction statuses | Within infrastructure/evaluation time; October modules unchanged |
| Reuse builder on damaged demand | Builder also creates damaged `y_true` | Compose existing feature functions without targets; join immutable truth only in evaluator | Small additive input module and leakage tests |
| Treat native handling mainly as HGB comparison | Actual RF pipeline also accepts NaN | Include native RF behavior for demand gaps; Ridge abstains when incomplete | No new fits; same model budget |
| Broad random weather masking | Unused dew point/humidity/wind can inflate apparent failure volume | Primary random experiment masks temperature cells; station outages remove all four station fields | Fewer redundant runs; distinguish cell and station-hour counts |
| Open-ended outage Cartesian product | Unbounded cost and unclear interpretation | Keep all single-station durations; test all 11 multi-station subsets at only 6/24 hours | 95 base configurations total |
| Regional aggregation as universal weather repair | Does not restore C's separate station inputs | Test Ridge-only available mean separately; reconstruct missing station temperatures for shared recovery | One simple training-derived offset table, no extra forecasting models |
| Unspecified filling / seasonal estimates | Unlimited carry-forward or repaired donors can propagate errors silently | Fixed age limits, UTC lags, original observed donors only, one-pass repair | Explicit causal tests; no recursive imputation |
| Numerical correction using simulated masks or existing global QA thresholds | Oracle access / potential holdout calibration | Separate causal detector; fit thresholds on development; evaluate clean alerts and misses | Included in numerical/recovery work; historical QA stays descriptive |
| Recovery percentage for every run | Undefined if corrupted forecasts are absent or no harm occurred | Matched-cohort accuracy metrics plus separate availability restoration | Small metric extension in Month 3 only |
| Repeat validation for new HGB-C | Relevant four-fold evidence already exists | One final fit using frozen C recipe; save separately and verify save/load parity | Saves redundant training |
| Compatibility and testing concentrated late | Fundamental incompatibility would invalidate later results | Preflight at the start; tests with every component; eight-case pilot before holdout | Same 89 hours; final day no longer carries all documentation |

## D. Final recommended research methodology

### D1. Data and forecasting contract

Maintain five logically separate objects: immutable truth keyed by UTC, original natural-missingness flags, corrupted observations, recovery output/provenance, and predictions/statuses. Recovery receives only corrupted observations and fitted development parameters. It never receives truth, the original full data frame, artificial masks, or event labels. The evaluator alone may use masks and original values for diagnostics.

Use the full hourly grid. Build source-derived features before selecting targets. Reuse `demand_features`, `weather_features`, and `calendar_features`; do not reuse damaged `y_true` or recomputed `eligible_clean`. Enforce the existing allowlist, column order and calendar categories. Reject infinities and unexpected pipeline errors; do not quietly convert software failures into missing forecasts.

Target τ uses demand through τ−1 and weather buckets through τ−2. Weather bucket b closes at b+1; calendar fields describe the target in America/Chicago. Demand repair is fixed when its source observation is available under the retrospective assumption; weather repair is fixed when its bucket closes. Later data cannot revise earlier repaired cells or forecasts. UTC lags 24/168 mean elapsed hours, including DST.

For final evaluation use the original **25,065** holdout timestamps, frozen before corruption. Keep full prior history; do not inject into pre-2023 history. Preserve that pre-period source history unchanged and begin detection/recovery only at the evaluation-period start, so parameters fitted through 2022 are never used to invent earlier real-time repairs. Apply the analogous rule to the 2022 pilot with its through-2021 parameters. The earliest artificial effects therefore begin at January 1 01:00 for demand and 02:00 for weather. Keep all clean boundary targets and explain why the first targets are unaffected.

Primary gaps permanently remove those historical observations from the forecaster's record. New observations resume after the outage, but missed values are not subsequently backfilled. Numerical corruption similarly remains attached to its original source timestamp. This studies a damaged observation history. Issue-specific temporary access and later backfill require a different as-of information model and remain outside November.

### D2. Deterministic placement and masks

Use seeds **101, 202, 303, 404, 505** for failures and seed **42** for HGB-C fitting. Random streams use a SHA-256 digest of canonical JSON containing stream namespace, evaluation period, replicate seed, and relevant station/year keys, converted to fixed unsigned words for NumPy `SeedSequence`/PCG64. Do not use Python's process-randomized `hash()`. Model and recovery names never enter the mask seed.

For severity ladders, reuse the same cell priorities, signs and event onsets. Severity is excluded from the shared random-stream key; each severity remains in the scenario ID and manifest. Record algorithm/version, canonical station order, full masks or event coordinates, and fingerprints. Independent scenarios always start from a fresh derived copy.

**Random temperature missingness:** for each station and UTC year, take naturally observed temperature cells in the allowed source period, rank once using seeded random priorities, and mask the first `floor(p*N)` at p=.05/.10/.20/.30/.40. This gives nested exact-count random deletion, not Bernoulli deletion. The latest weather source bucket is holdout_end−2 hours. Report per-station/year and pooled realized rates, counts of newly missing cells, and affected target counts.

**Block events:** use 36 onsets per realization, one uniformly sampled eligible UTC hour in each calendar month of 2023-2025. A candidate must have 24 consecutive finite demand values and finite temperatures at all four stations. Require `[onset, onset+23h+168h]` to lie inside that month. This reserves the maximum raw demand propagation tail and prevents overlap between monthly raw-effect windows. Selection uses timestamp and availability conditions only, not demand magnitude, forecast error, holidays or extreme-event labels. Fail explicitly if a month has no candidate; do not silently shorten an event or reduce the event count.

Use the same master onsets for all stations, subsets, durations, signed biases and block families within a replicate. Shorter durations share the onset and are prefixes of longer events. This is a controlled experiment conditional on initially observed source values, not a claim to reproduce the natural distribution of outages. All four station fields are masked for a station outage, but pre-existing missing non-temperature values are not counted as new failures.

**Demand intermittent spikes:** select exactly `floor(.01*N_year)` naturally observed source hours per year, from holdout_start through holdout_end−168h. Reuse selected hours at all magnitudes. Assign a nearly equal number of positive and negative signs using a separate seeded permutation; any odd extra sign is randomized. Adjacent selected hours are allowed and their realized runs are reported. Each selected hour is independently perturbed; this is not a sustained-bias event.

**Magnitude transformations:** demand `D'(t)=D(t)*(1+sign*a)` for a=.01/.05/.10/.20; temperature `T'(t)=T(t)+sign*d` for d=1/3/5 °C. Demand block bias lasts 24 hours with one sign throughout each realization; both positive and negative settings are separate configurations. Temperature bias lasts 24 hours, with either one selected station or all four biased together. No percentage scaling of Celsius, no arbitrary clipping, and no perturbation of naturally missing values. The prescribed demand factors remain positive.

A raw demand block of L hours affects the full models' rolling-history inputs over **L+167** consecutive target hours. Track each individual lag and rolling feature as well. Weather source bucket s first affects target s+2. Recovery/detector donor dependencies can extend effects beyond these raw intervals: compute them on the continuous grid and report additional affected targets and any boundary censoring. Never reset a scenario or recovery state at a year/month boundary merely for reporting.

### D3. Recovery policies

All missingness policies act only on unavailable values; observed values remain unchanged. For numerical correction, detector-flagged values become unavailable before the named recovery policy runs. Donors must be received, finite, and not detector-flagged. Donors are never previously reconstructed values. Every repair records its method, donor timestamp(s), station(s), age, and unresolved status. No unlimited fallback, two-sided interpolation, future endpoints, or hidden original observations are permitted.

| Policy | Exact rule |
|---|---|
| Raw/native | No explicit recovery. HGB/RF may accept numerical NaN after capability checks; Ridge and individual naive baselines emit unavailable when their required inputs are missing |
| W-FF6 | Fill each missing temperature from that station's latest observed value at age ≤6 elapsed hours; otherwise leave missing |
| W-D24 | Use that station's exact source-time t−24 observation; if unavailable, W-FF6; otherwise unresolved |
| W-SP | Estimate a missing station from currently available stations using development-fitted monthly pairwise offsets; if none usable, W-D24, then its FF6 fallback |
| W-AVG, Ridge only | For an incomplete bucket, use the arithmetic mean of genuinely available temperatures, dividing by their actual count; recompute hinges. No remaining station means missing. Do not reconstruct C's station inputs with this policy |
| D-FF3 | Last observed demand at age ≤3 elapsed hours; otherwise missing |
| D-D24 | Exact t−24 demand if available; otherwise D-FF3 |
| D-W168 | Exact t−168 demand if available; otherwise D-FF3 |
| D-MIX | Equal mean of t−24 and t−168 if both available; the single available donor if only one; otherwise D-FF3 |

For W-SP, estimate `b[j,k,m]=median(T_j−T_k)` from paired natural observations in development month m. A missing station j is the arithmetic mean of `T_k(t)+b[j,k,m]` over available donor stations k. Require at least 200 paired development observations for a monthly offset; otherwise use the all-month offset if it has at least 200 pairs; otherwise omit that donor. Preserve observed stations. Estimate all missing stations from the original same-bucket donor set simultaneously, avoiding order dependence. Recompute strict four-station mean and 18°C hinges after station reconstruction. These are simple station adjustments, not additional forecasting-model fits.

W-AVG is a separate regional-feature policy because a changing station mix can shift the regional proxy. W-SP directly addresses that issue and can supply C's individual station inputs. Both may fail or introduce bias; neither is assumed superior.

Repairs to demand histories must be followed by complete recomputation of lags, changes and rolling statistics. Forward-fill age is measured from an actual donor, never reset by a newly imputed cell. At the end of an outage, new observations resume; prior repaired or unresolved historical values remain in the rolling window until they age out.

### D4. Numerical anomaly detection

Use one transparent detector per source, followed by a fixed recovery policy. No oracle recovery is included in the primary budget.

Demand detector scores are (i) absolute relative change from t−1 and (ii) absolute relative deviation from the mean of available raw t−24/t−168 values. Use one seasonal donor if only one exists; if neither exists, omit that score. Denominators are `max(abs(reference),1 MWh)`. Estimate the 99.9th percentile of change scores and 99.5th percentile of seasonal scores from naturally observed development data. Flag when an available score strictly exceeds its threshold, or demand is nonpositive/nonfinite other than ordinary NaN. Nonpositive/infinite synthetic demand is not expected under this matrix. Correct flags with D-MIX.

Temperature detector scores are (i) absolute deviation from the median of other stations after the W-SP station offsets, requiring at least two other observed stations, and (ii) absolute deviation from the same station at t−24. Fit each station's 99.5th-percentile spatial and 99.9th-percentile temporal thresholds on development data. Flag if either available score strictly exceeds its threshold; if neither score can be computed, record undetectable. Correct flags using W-SP and its fallbacks. Compute simultaneous-station flags from the unrepaired observation vector before applying any corrections.

Detector scores always use the received raw stream, without consulting previous flags or repaired values; this avoids recursive detection feedback. Correction donors exclude flagged values. All donor times are still causal. These simple detectors can miss plausible bias, misclassify genuine extremes, and flag a healthy station when other stations are wrong. Four-station common bias is especially difficult for spatial comparison. Such outcomes must be measured, not hidden by retuning.

For the 2022 engineering pilot, fit offsets and thresholds only through 2021. After the recipe and tests are fixed, fit final recovery parameters through 2022 and freeze them. No holdout quantiles or adaptation are allowed. The older whole-dataset descriptive anomaly audit must not be reused as a trained operational detector.

Report detection TP/FP/FN counts, precision, recall, and false-positive rate relative to injection labels on originally observed cells. Also report detector alert rate, induced forecast error, and coverage on **zero-corruption** inputs. Because original measurements lack verified fault labels, clean-reference alerts are not proof of real sensor malfunction. Source reconstruction MAE and repair coverage on artificially damaged cells are useful supporting metrics; they do not replace forecast metrics.

### D5. Models, fitting and clean controls

Weather failures use Ridge-F and supplementary HGB-C. HGB-B and RF-B are negative controls; all their actual input matrices must remain unchanged under weather-only injection/recovery. The naive baselines are also input-invariant and need no repeated weather experiment grid.

Demand failures use the three frozen October models and all three naive baselines. Omit HGB-C from the primary demand grid because the additional weather inputs are not the intervention of interest; combined weather-demand failures are outside this month's matrix.

After approval, fit **one** HGB-C on the original 61,509 eligible development rows through 2022, with the verified October recipe and seed 42. Retain all existing preprocessing/encoding rules. Save as `hgb_C_clean_development_2022.joblib` under Month 3, along with its feature order, fit cohort hash, hyperparameters and fitted-artifact checksum. Reuse the existing C fold scores as development evidence. Establish its clean holdout prediction table once, verify save/reload parity, and do not reselect a winning model from this holdout.

Preflight original model parity using `abs(new−saved) <= 1e-6 + 1e-10*abs(saved)` MWh. Pin the verified library versions. If a later environment fails this check, stop that branch and resolve compatibility; a newly trained reproduction is separately identified and requires a documented amendment. It cannot silently replace the original reference or serve as an “exact reproduction” merely because its MAE is similar.

### D6. Cohorts, statuses and metrics

Let C be the frozen 25,065-target cohort. Raw/native, recovered and clean predictions each have a finite/unavailable status. Every target remains in the coverage denominator even if a method abstains.

Define the scenario's affected set A before recovery from source-mask dependency propagation: all directly or indirectly touched features, regardless of whether a nonlinear transformation or model happens to cancel their effect. Store model-specific affected sets and the union across the compared models. Use the common union for cross-model affected comparisons; show model-specific diagnostics separately. For weather-only negative controls, the model-specific affected set is empty, but comparisons on the weather-family union remain useful.

Also track A-policy: targets whose model input values or missingness differ after a recovery/detector relative to that same policy's no-injection run. Report targets outside A changed by the policy, including false-positive repairs. Never infer affected membership from large prediction errors or use method-specific subsets without labeling them.

For each model/realization/policy report:

- Full C and affected A metrics, plus annual splits and a training-defined high-demand slice. Use final high-demand threshold **63,989.2 MWh** from the verified October development cohort.
- Eligible targets, affected targets, valid predictions, unavailable predictions, coverage, affected coverage, and unavailable reason.
- MAE, RMSE, signed error `prediction−truth`, and 95th-percentile absolute error. MAPE is optional, using the existing positive-target rule. Daily peak metrics are optional and not a robustness headline.
- Pairwise clean/raw, clean/recovered and raw/recovered errors on their respective intersections. Always recompute the clean error on that exact intersection.
- Three-condition recovery effectiveness only on the common intersection of clean, raw and recovered predictions.
- During-outage and post-resumption demand metrics, labeled by forecast-origin time. For a source gap [s,s+L−1], forecasts with origins inside that interval are “during”; later affected forecasts are “after.” Source-time weather events retain the explicit +2-hour target offset.

On a specified matched set S:

`D = 100*(MAE_raw(S)−MAE_clean(S))/MAE_clean(S)`.

`R = 100*(MAE_raw(S)−MAE_recovered(S))/(MAE_raw(S)−MAE_clean(S))`.

Use `epsilon=1e-6 MWh` for a numerically positive denominator. D is undefined when clean MAE ≤epsilon. R is undefined when degradation ≤epsilon, the three-way set is empty, or raw predictions do not exist there. Preserve negative R and R>100 when defined; report absolute changes alongside percentages. Do not clamp results or substitute zero for undefined values.

Availability restoration is separate: `restored=count(raw unavailable AND recovered valid)`; `lost=count(raw valid AND recovered unavailable)`; restoration fraction is restored/raw-unavailable when that denominator is nonzero. Report net coverage change in percentage points. This is particularly necessary for Ridge, whose raw affected forecasts can be entirely absent.

If methods have different coverage, conditional MAE alone does not define a winner. Report matched-cohort sizes and coverage next to every accuracy comparison; add a common intersection across the policies in each family when nonempty. Do not extrapolate conditional error to missing forecasts.

Aggregate scenario metrics across five seeds using mean, sample standard deviation, median and min/max, retaining all five values and undefined counts. Average paired deltas across the same seeds; do not concatenate five realizations and pretend their repeated hours are independent observations. Pooled RMSE/quantiles are recomputed from errors within each realization, not averaged over years. No significance tests or confidence claims are required. A future temporal block-bootstrap study would need a separately specified design.

## E. Final experiment matrix and computational budget

Abbreviations: **W** = Ridge-F + HGB-C; **D** = HGB-B, RF-B, Ridge-F, persistence, daily naive, weekly naive. “Base configurations” exclude seeds; a realized scenario is configuration × seed. Every nonzero family uses all five seeds.

Weather missingness/outage evaluation has nine cells per realization: W × {raw, W-FF6, W-D24, W-SP}, plus Ridge-only W-AVG. Demand-gap evaluation has 30: D × {raw, D-FF3, D-D24, D-W168, D-MIX}. Demand numerical evaluation has 12: D × {raw, detector+D-MIX}. Temperature numerical evaluation has four: W × {raw, detector+W-SP}.

| Failure family | Severity / duration | Scope | Frequency / placement | Base configurations | Realizations | Model-policy evaluations |
|---|---|---|---|---:|---:|---:|
| Random missing temperature | 5/10/20/30/40%; cell deletion | Four stations, separate random cell priorities | Exact floor(pN) per station/year | 5 | 25 | 225 |
| Single-station outage | 1/3/6/12/24 h | Each of four stations; all station fields | 36 matched block onsets | 20 | 100 | 900 |
| Multi-station outage | 6/24 h | All six pairs, four triples, all-four subset | Same 36 onsets | 22 | 110 | 990 |
| Demand gaps | 1/2/3/6/12/24 h | Demand source history | Same 36 onsets | 6 | 30 | 900 |
| Demand intermittent spikes | 1/5/10/20% magnitude; one source hour | Regional demand; balanced signs | 1% of observed source hours per year | 4 | 20 | 240 |
| Demand sustained bias | ±1/±5/±10/±20%; 24 h | Regional demand; sign fixed per configuration | Same 36 onsets | 8 | 40 | 480 |
| Temperature sustained bias | ±1/±3/±5 °C; 24 h | Each single station, plus all four | Same 36 onsets | 30 | 150 | 600 |
| **Total nonzero primary suite** | | | | **95** | **475** | **4,335** |

The 4,335 cells comprise **1,310 raw** and **3,025 recovery** evaluations: 1,510 HGB, 270 RF, 1,745 Ridge and 810 naive evaluations. They are prediction/scoring evaluations, not model fits.

Add **46 zero-corruption/control evaluations**: seven clean configurations; seven weather-recovery cells (three shared policies × two models plus W-AVG); 24 demand-recovery cells (four policies × six models); eight detector-clean cells (six demand, two weather). Thus the holdout budget is **4,381 active logical evaluations**. Identity-verified predictions may be reused.

Additionally check HGB-B/RF-B input invariance for all **385 weather realizations**, giving **770 negative-control checks**. Cached clean predictions and metrics are reused after verified invariance; these are not 770 additional prediction runs. Unused-weather-variable invariance is covered with deterministic controls, not another experimental grid.

**Pilot:** eight 2022 cases using seed 101: 20% random temperature missingness; Austin 24-hour outage; DFW+Houston 6-hour outage; all-four 24-hour outage; demand gap 24 hours; demand spikes 20%; demand bias +20% for 24 hours; all-four temperature bias +5°C for 24 hours. Run 94 nonzero model-policy evaluations plus the same 46 controls = **140 pilot evaluations**. Use 12 monthly onsets in 2022. This is an engineering/causality/runtime pilot; final models trained through 2022 give in-sample pilot forecasts and must not be presented as new out-of-time validation. Historical HGB-C fold results provide the actual development comparison.

Pilot plus first holdout logical budget: **4,521 evaluations**. For final reproducibility verification, use the primary seed-101 execution as the first run and repeat its 867 nonzero cells plus 46 controls once in an isolated output destination: **913 additional evaluations**. The total planned budget including that replay is **5,434 logical evaluations**, one supplementary forecast-model fit, and zero refits of original research models. The replay and pilot do not add new primary scientific scenarios. No optional sensitivity grid is necessary for acceptance. Extra seeds, mixed failures, oracle recovery, robustness retraining or additional durations require an explicit scope amendment.

### Feasibility

Measured here: full-grid feature construction **0.171 s**; 25,065-row prediction **0.325 s HGB**, **0.250 s RF**, **0.013 s Ridge**; raw frame about **14.0 MB**, supervised frame **29.4 MB**, audit process peak **861 MiB**. Timings were measured on this environment, not the user's laptop. HGB-C timing is not yet measured; its prior C fits took roughly 2.5-4.0 seconds per fold in October, while the final B fit took 4.1 seconds.

Using B timing as a provisional C proxy, all primary model predictions total about **581 seconds**. Approximately 1,510 full feature-build equivalents add about **258 seconds**, before recovery, detector passes, scoring and output. A reasonable planning range is **30-90 minutes per full suite**, with **up to three hours reserved** for slower hardware/I/O, the pilot and the one-seed verification replay. Confirm this estimate in the pilot; it is not a runtime guarantee. GPU use is unnecessary.

Execute scenarios sequentially, reuse feature frames across models, cache clean predictions, bound RF/OpenMP to four threads and BLAS to one, and release per-scenario frames. Target ≤2 GB working memory, using an 8 GB or larger machine comfortably. Do not materialize all scenarios simultaneously.

Fully expanded output would contain **108,656,775 target-policy-model rows**; predictions alone are about 869 MB before identifiers. Avoid repeatedly storing truth and clean predictions. Retain one cohort/truth index, clean predictions, masks/events, and per-evaluation prediction deltas/statuses for changed or unavailable targets; reconstruct unchanged predictions from the verified clean cache. Use exact differences, not a lossy tolerance, for this storage optimization. Retain enough data to rebuild every score, not just attractive traces. Reserve **2 GB** for primary outputs; compact CSV/JSON/figures should usually remain below 25-50 MB. Measure actual storage in the pilot.

If runtime exceeds the allowance, first profile repeated feature/scoring work and unnecessary full-array prediction. If the full estimate still exceeds three hours, a predefined reduced **three-seed exploratory run** using 101/202/303 has 285 realizations and 2,601 nonzero evaluations, preserving every severity, station subset and policy. It must be labeled reduced/exploratory; it cannot satisfy the approved five-seed completion gate without a plan amendment or later completion of the remaining seeds.

## F. Final 89-hour work plan

All times are Central. Mondays 09:00-14:00; Tuesday-Friday 09:00-13:00. November 26 and 27 are included. Each row is planned work, not completed work.

| Date | Day / hours | Planned work and deliverable | Dependency / acceptance |
|---|---|---|---|
| Nov 2 | Mon 5 | Consolidate this audit, create preservation preflight and version constraints; check model parity and fitted-pipeline capabilities | Inputs/specification hashes match; original models unchanged; baseline test status recorded |
| Nov 3 | Tue 4 | Specify truth/cohort contracts; fit and separately save HGB-C; establish its clean reference and report outline | Exact C recipe, 61,509 training rows, no holdout selection; save/reload parity |
| Nov 4 | Wed 4 | Scenario schema, RNG streams, event sampling, nested severity masks | Validated 95-configuration count; identical seeds reproduce placements; source-boundary tests |
| Nov 5 | Thu 4 | Source-level injection, masks, natural-gap separation and realized-count metadata | Only intended finite observations change; hourly grid/input hashes preserved |
| Nov 6 | Fri 4 | Target-free feature composition, model adapters, prediction statuses and matched metrics | No corrupted truth/filtering; native/abstaining behavior, empty/undefined metric tests |
| Nov 9 | Mon 5 | Random temperature scenarios, reusable masks, missingness summaries and protocol explanation | All five rates nested; station/year counts exact; zero-level identity |
| Nov 10 | Tue 4 | Four single-station outage ladders and matched onset controls | All durations correct; station-field masks correct; B-model invariance |
| Nov 11 | Wed 4 | All multi-station subsets at 6/24 h; all-four outage checks | 22 base configurations; no overlap or silent truncation; matched station comparisons |
| Nov 12 | Thu 4 | Demand gaps and feature-propagation diagnostics | Each lag/window footprint verified, including L+167 tail and independent truth |
| Nov 13 | Fri 4 | Demand spikes/bias and temperature-bias injection; signed severity accounting | Frequency separate from magnitude; common masks/sign pairing; positivity/finite checks |
| Nov 16 | Mon 5 | Four demand recovery policies and donor provenance | 3-hour age cap; UTC seasonal donors; no repaired/hidden donors; full feature recomputation |
| Nov 17 | Tue 4 | Weather temporal/spatial recovery and Ridge-only available-mean comparator | Correct donor counts, station reconstruction, all-missing fallback and causal tests |
| Nov 18 | Wed 4 | Causal numerical detectors; fit pilot thresholds/offsets through 2021 | No whole-holdout calibration; simultaneous station decisions; clean-alert accounting |
| Nov 19 | Thu 4 | Integrate recovery, source reconstruction metrics, coverage and affected-set comparisons | Same masks across policies; counterfactual clean-policy controls; no scenario-state leakage |
| Nov 20 | Fri 4 | Execute eight-case development pilot; profile; resolve defects; freeze final configuration and recovery parameters | 140 logical pilot evaluations reconcile; no holdout-driven design changes; actual timing/memory budget |
| Nov 23 | Mon 5 | Run weather missingness/outages and demand-gap suites with incremental validation | 3,015 nonzero evaluations complete; masks/statuses/checkpoints agree; source hashes stable |
| Nov 24 | Tue 4 | Run numerical-failure suites and clean detector controls | Remaining 1,320 nonzero evaluations complete; primary total 4,335; misses/false positives retained |
| Nov 25 | Wed 4 | Compare recovery, signs, severity, duration, station loss and seed variability | Matched errors and coverage jointly interpreted; annual/high-demand slices reconciled |
| Nov 26 | Thu 4 | Produce compact figures/tables and explanatory report draft | Every figure answers a stated question; representative traces selected without outcome cherry-picking |
| Nov 27 | Fri 4 | Complete narrative, LaTeX/PDF, limitations and independent metric reconciliation | Report numbers trace to results; figures readable; no invented findings or historical rewrites |
| Nov 30 | Mon 5 | Final tests, reproduction checks, preservation diff, README handoff and researcher-confirmed log preparation | Acceptance checklist passed or failures honestly documented; actual execution metadata; December boundary clear |
| **Total** | **89** | **21 working days** | **Five Mondays ×5 + sixteen other weekdays ×4** |

Grouped allocation: audit/contracts/comparator 9 h; scenario and evaluation foundation 12 h; weather scenarios/controls 13 h; demand and numerical injection 8 h; recovery/detectors/integration 17 h; pilot/freeze 4 h; full execution/comparison 13 h; figures/report 8 h; final audit/handoff 5 h. Total 89 h.

Compared with the preliminary schedule, compatibility and supplementary fitting move to the beginning; evaluation contracts precede experiments; tests and protocol writing accompany each component; an explicit pilot occupies November 20; report production starts before the final day. These are allocations of substantive human design, implementation, checking and interpretation; unattended compute time is not treated as equivalent researcher labor.

## G. Proposed repository changes and outputs

The following is a proposed tree, not a set of created repository files.

```text
configs/month3.yaml
requirements/month3-constraints.txt
src/ercot_robust/robustness/
    __init__.py
    scenarios.py       # schema, enumeration, seeding, source injection and masks
    inputs.py          # target-free feature construction and fitted-model adapters
    recovery.py        # causal recovery, calibration and anomaly detection
    evaluation.py      # cohorts, propagation, prediction status, matched metrics
    experiments.py     # preflight, pilot, fit-C, run, resume and provenance
src/ercot_robust/analysis/robustness.py
scripts/run_month3.py
docs/month3_robustness_protocol.md
tests/test_failure_injection.py
tests/test_recovery.py
tests/test_robustness_evaluation.py
tests/test_month3_pipeline.py
results/month3_robustness/
    experiment_spec.json
    preservation_manifest.json
    scenario_manifest.json
    scenarios.csv
    metrics.csv
    comparisons.csv
    detection_metrics.csv
    control_checks.csv
    run_manifest.json
    models/hgb_C_clean_development_2022.joblib
    models/recovery_parameters.json
    cohort.parquet
    predictions/clean.parquet
    predictions/deltas/
    masks/
    figures/
reports/monthly/2026-11_progress_report.tex
reports/monthly/2026-11_progress_report.pdf
```

Keep scenario definitions and injection together initially; they do not need separate tiny modules. Keep forecasting models in their existing module. Reuse pure feature/metric/hash functions; do not duplicate scientific definitions or invoke October's writing stages. The new runner should offer preflight, pilot, supplementary-fit, run, analyze and verify stages, with immutable specification checks and resumable per-scenario completion. Re-running must not silently overwrite a result produced under different settings.

**Existing files to extend after approval:** README with Month 3 usage/status; Makefile with an additive `month3` target; `.gitignore` for Month 3 binaries/masks/detailed predictions; `docs/research_protocol.md` with a clearly separated Month 3 section/link; `reports/time_log.md` by appending only researcher-confirmed actual work. No duplicate administrative time log is needed. The existing report build script already accepts a month; use `make reports MONTH=2026-11` to avoid rebuilding older reports.

**Preserve:** existing acquisition, preprocessing, feature/model/metric/validation code, configs, tests, raw/processed inputs, October outputs, historical manifests, September/October report pairs and existing log entries. No `pyproject.toml` change is presently necessary; add a separate exact version constraints file and record remaining runtime/transitive packages in the run manifest. Keep the general package requirements intact. Existing CI can continue exercising tests; documented frozen-artifact preflight must use the pinned environment.

**Commit:** source/configuration/tests, constraints, protocol/README changes, small result tables, checksums, experiment/run manifests, recovery parameter JSON, selected figures, and eventual report pair. **Keep local/Git-ignored:** model binaries, processed data, full masks/prediction deltas, caches and LaTeX intermediates. A parent `models/` ignore rule must explicitly allow the small recovery-parameter JSON if it remains in that directory. Do not stage regenerated fixture outputs or historical report changes.

### Output schemas and figures

Use explicit `run_id`, `scenario_id`, `replicate_id`, seed, failure family, source, variables, stations, sign, severity value/unit, duration, event count/rate and period in the scenario records. Include requested and realized counts/rates, original natural-missing counts, affected target counts, and mask/event fingerprints. A separate event list is stored in the scenario manifest or masks directory, not expanded into every metric row.

| Output | Required content |
|---|---|
| `metrics.csv` | Scenario/model/artifact ID, policy, period, cohort/slice ID and hash, intended/affected/valid counts, coverage, error metrics, unavailable reasons, repair/source-reconstruction summaries |
| `comparisons.csv` | Conditions being paired, exact intersection ID/hash/count, clean/raw/recovered errors on that intersection, absolute/relative degradation, R with undefined reason, restored/lost counts and coverage change |
| `detection_metrics.csv` | Source/station, scenario/seed, evaluated observed-cell denominator, TP/FP/FN/TN, precision/recall/false-positive rate, clean alerts, unrepaired/undetectable counts |
| `control_checks.csv` | Dataset/model preservation, clean parity, zero-injection identity, weather input invariance, completeness and repeated-run comparison |
| `run_manifest.json` | Actual timestamps, code/configuration/spec hashes, input/October model/spec hashes, C model and recovery parameter hashes, environment/hardware/thread limits, runtime/storage, output checksums, failures and limitations |

Coverage belongs in the metric table; a second independent coverage table is unnecessary. Keep raw seed results; aggregated plotting summaries are derived views. Undefined numbers are null/blank with an explicit reason, never invented zeros.

Produce six focused figure groups: (1) weather missing-rate effects with affected error and coverage; (2) outage duration and station-subset/recovery comparisons, including all-four loss; (3) demand-gap propagation heatmap and post-resumption error/coverage; (4) signed magnitude versus error for demand and temperature; (5) detector detection/false-alert tradeoffs and clean-reference impact; (6) representative forecast traces, with unavailable segments shown as gaps. Use panels to avoid dozens of near-duplicate plots. Plot descriptive five-seed spread, not misleading confidence bands.

Choose trace events in advance: seed 101 and the first eligible January, April, July and October event, with fixed maximum-severity examples where appropriate. Do not select events because a favored recovery method looks best.

The eventual report follows September/October's readable progress-report style: objective and continuity; frozen data/models; what each failure represents; recovery explained with a small example; causal and fair-comparison rules; actually observed error/coverage/detector results; findings including failures; preservation/reproducibility; limitations and the December handoff. Supply both LaTeX and compiled PDF after implementation. No completed report or completed November log is produced at this stage.

## H. Acceptance and verification checklist

1. **Preservation:** pre/post SHA-256 for v1 and every original scientific artifact; byte-identical historical reports/log content. A narrow allowlist permits additive README/protocol/log/Makefile/ignore extensions only. No historical manifest rewritten.
2. **Compatibility:** all three original models pass full-holdout prediction parity at October's tolerance; saved feature order and fitted parameters match the spec. C save/reload parity passes; C remains supplementary.
3. **Cohort and truth:** all runs retain the same 25,065 target keys and original truth. Deliberately change supplied telemetry at target time and assert scoring truth is unchanged. No injection-dependent clean filtering.
4. **Identity and masks:** zero severity preserves observations/features/predictions; repeated seeds reproduce masks; selected nonzero fixture seeds differ; higher missingness masks are nested; naturally missing cells never become newly injected failures.
5. **Event integrity:** exact source timestamps, station fields, signs, durations and frequency; 36 events for each primary block realization; no clipping/overlap; boundary and no-candidate errors tested.
6. **Propagation:** on a complete synthetic 600-hour grid, remove index 250; verify lag, change, 24-hour and 168-hour footprints listed in A. For contiguous gaps verify L+167 full-model raw-effect targets. Numerical perturbations must propagate through all derived features consistently.
7. **Causality:** for target τ, independently change demand at τ and later and weather buckets τ−1 and later. Inputs, repairs and prediction for τ must not change. Prefix-only and full-history calculations agree. Include DST and year boundaries.
8. **Recovery isolation:** recovery works without original values or masks in its call interface. FF limits use original donor age; seasonal donors use exact elapsed timestamps; imputed donors are never reused; hidden/flagged/naturally missing donors are unavailable.
9. **Spatial correctness:** available mean divides by actual donor count; no donors gives missing; C receives separate station reconstruction; all-four temporal fallback tested; simultaneous repair is independent of station iteration order.
10. **Native/abstaining behavior:** HGB/RF fitted pipelines receive representative NaN patterns; Ridge/naive unavailability is retained. Inf, changed calendar categories, reordered/disallowed columns and unexpected pipeline exceptions fail visibly.
11. **Fair metrics:** hand-calculated fixtures validate intersections, denominator counts, unavailable/restored/lost forecasts, signed error, percentiles, D and R. Include zero clean loss, no damage, negative damage, R<0, R>100 and empty triple intersections.
12. **Detector validity:** parameters use development only; detectors cannot access artificial masks; zero-corruption alerts and off-target changes are counted; large genuine temporal/spatial changes are not automatically equated with known sensor failure.
13. **Controls:** weather-only interventions leave B matrices unchanged for all 385 weather realizations; verified cached predictions stay identical within numerical tolerance. Unused-variable controls do not generate spurious performance claims.
14. **Completeness:** enumeration yields 95 base configs, 475 realizations, 4,335 nonzero evaluations, 46 controls and 770 negative-control checks. Every planned cell has success/status or an explicit execution failure; missing jobs are not counted as model abstentions.
15. **Reproducibility:** use the completed primary seed-101 subset as the first execution and repeat it once in an isolated output destination: 95 realizations and 867 nonzero evaluations per execution. Masks/counts/statuses must match exactly and predictions pass the same numeric tolerance. Do not refit original models; C is loaded from its frozen artifact. Repeat the 46 controls as well, for 913 additional logical evaluations; compare timestamps separately from scientific content.
16. **Existing and new tests:** execute the unchanged existing suite plus purposeful new unit/integration tests; run the old fixture with redirected scratch outputs. Report failures, skips, environment differences and warnings accurately. No arbitrary target test count.
17. **Artifacts and reporting:** independently reconstruct all score tables from saved truth, clean predictions, deltas and statuses; every figure/table/report number traces to those artifacts. Inspect PDF for readable labels, tables and gaps; include adverse findings and limitations.
18. **Administrative integrity:** exactly 89 planned hours; execution timestamps remain actual. Append November log entries only when the researcher verifies the work and time genuinely performed. No automatic backdated completion narrative.

Scientific acceptance depends on valid experiments and honest reporting, not on recovery beating raw/native prediction.

## I. Risks and feasibility assessment

| Risk | Mitigation and remaining limit |
|---|---|
| Future leakage | Source-time one-pass repair, fixed completed-bucket offset, exact UTC donor times, prefix/future-perturbation tests |
| Ground-truth contamination | Target-free features and separate immutable evaluator truth; no corrupted builder target reuse |
| Coverage/selection bias | Fixed original cohort, explicit abstentions, matched intersections, affected metrics and availability restoration |
| Natural missingness / cohort bias | Separate masks and conditioning stated; conclusions apply to October's clean reference hours under induced failures, not all historical operating hours |
| Serialization differences | Verified numerical-library pins and full-cohort parity; no silent replacement model |
| Propagation and state carryover | Continuous source grid, explicit raw dependency footprints, per-policy extra effects, no scenario/month resets |
| Detector misses/false positives | Zero-injection detector controls, label-based synthetic detection scores, extreme-condition caveats; no holdout-driven threshold adjustment |
| Common weather bias / nonrepresentative station mix | Include all-four bias/outage, compare W-AVG with station-adjusted W-SP; acknowledge weather proxy limitations |
| Run-count explosion | Fixed 95×5 matrix; reusable inputs and clean controls; no optional grid automatically added |
| Runtime / memory / storage | CPU timings support feasibility; sequential scenarios and thread caps; pilot measurements; complete but compact prediction deltas |
| Statistical overstatement | Paired seed comparisons with descriptive spread; no independence assumption for hours, events or repeated masks |
| Reused holdout | Freeze design before Month 3 evaluation; describe 2023-2025 as a reused stress-test period, not a newly unseen test set |
| Scope and maintenance | Additive package reusing pure October functions; defer stale/delayed/shifted inputs, mixed failures and robustness retraining |
| Administrative overstatement | Distinguish nominal allocation, actual pipeline dates, and researcher-confirmed human work |

The work fits 89 hours because it includes research design, a causal recovery/evaluation implementation, rigorous testing, controlled execution, interpretation and reporting. Model training and compute alone do not explain that workload. The existing features, models, tests and benchmark substantially reduce engineering risk.

## J. Decisions requiring approval before implementation

No additional information or files are required. Recommend approving this specification as a unit, with these material choices made explicit:

1. **Bounded matrix:** 95 configurations × five seeds, 4,335 nonzero evaluations, 46 controls, with exhaustive multi-station subsets limited to 6/24 hours. This retains the main scientific comparisons without a runaway Cartesian product.
2. **Failure semantics:** persistent missing/corrupted source history without backfill; temperature-only random deletion; matched monthly block onsets; fixed frequency for magnitude studies. These make each intervention interpretable.
3. **Recovery and detectors:** the exact age-limited, nonrecursive policies and development-fitted detector/offset recipes above. Include native RF handling, Ridge abstentions and clean detector controls.
4. **Evaluation and preservation:** fixed October cohort/truth, matched errors plus coverage, original binaries in the verified environment, and one separate HGB-C fit. Keep current historical discrepancies documented without rewriting them.
5. **Execution and workload:** the revised 89-hour dependency order, explicit pilot/freeze gate, compact auditable outputs and five-seed completion requirement. Any three-seed fallback is exploratory until amended or completed.

Approval of this planning specification must be followed by an explicit implementation instruction, as requested. The approved preliminary scope does not authorize implementation by itself.

### External technical references

1. [scikit-learn: Model persistence](https://scikit-learn.org/stable/model_persistence) - compatibility limits for saved models.
2. [scikit-learn: HistGradientBoostingRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html) - native missing-value behavior.
3. [scikit-learn: RandomForestRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestRegressor.html) - native missing-value behavior in the verified library version.

Repository evidence: `configs/month2.yaml`; `docs/{research_protocol,data_dictionary,failure_taxonomy,time_alignment_spec,leakage_availability_protocol}.md`; feature/model/preprocessing/acquisition/analysis modules; all existing test files; `results/month1_finalization/`; `results/month2_benchmark/`; both monthly report pairs; `reports/time_log.md`; and supplied Git metadata. Numerical verification was performed with the existing code and original saved artifacts in isolated temporary diagnostics.

**No authoritative project files have been modified, and November implementation has not started. No replacement repository, replacement ZIP, completed November report or completed November time log has been produced.**
