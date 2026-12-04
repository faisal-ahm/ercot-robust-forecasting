# November 2026 complete delivery

The archive contains one top-level `ercot-robust-forecasting` folder with **18,942 files**, including all required Git-ignored scientific data, models, masks, predictions and provenance. It is checked for ZIP integrity and tested after clean extraction before delivery. The exact path, byte size, status and SHA-256 inventory is in `month3_delivery_inventory.json`; that inventory does not attempt to hash itself.

## Preservation and changes

- Original scientific/project files retained: 198.
- Original files preserved byte-for-byte: 194.
- Original files extended, with their complete original bytes preserved as a prefix: 4.
- Added files, including detailed experiment artifacts: 18,744.
- Deleted files: **0**. Renamed files: **0**.
- Git history is excluded from the ZIP so your existing `.git` remains untouched. No commit or push was performed.

The four extended files are `README.md`, `Makefile`, `.gitignore` and `docs/research_protocol.md`. No historical scientific source, test, model, dataset, prediction, report or time-log file was modified.

## Added functionality

`configs/month3.yaml` and `requirements/month3-constraints.txt` define the approved grid and compatible environment. `src/ercot_robust/robustness` implements source-level injection, target-free inputs, causal recovery/detectors, matched metrics, exact prediction storage and validated checkpoints. `src/ercot_robust/analysis/robustness.py` generates summaries, figures and provenance audits. `scripts/run_month3.py` is the portable entry point. Four new test modules add 38 tests to the 62 historical tests.

The optional `scripts/compact_month3_predictions.py` losslessly reduces prediction-file sizes for delivery. Its audit records exact preservation of all float bits, indices, statuses, null locations and schemas, with refreshed checkpoint byte hashes and unchanged scientific fingerprints. All metrics were reconstructed again after compaction.

The new reports are `reports/monthly/2026-11_progress_report.tex` and `.pdf`. The PDF has 11 visually reviewed pages. Documentation includes the approved planning snapshot, implemented protocol, Windows instructions, activity-review allocation and this delivery inventory.

## Included scientific results

The `results/month3_robustness` tree includes all 475 primary realizations, 4,335 primary evaluations, 46 controls, 770 weather negative-control checks, 140 pilot evaluations and 913 replay evaluations. All 5,434 evaluations are complete. The separate HGB-C model and development-calibrated recovery parameters are included. Exact predictions, statuses, cohorts, source masks, event coordinates, repair donors and feature footprints are stored under `runs` by phase and scenario.

Top-level CSV/JSON files provide raw and paired metrics, five-seed summaries, detection results, realized station/year/pooled failure rates, source-reconstruction diagnostics, restored-forecast accuracy, trace selections, environment and completion metadata. Eight figures cover the six approved figure groups. No additional data from this conversation are needed to use the archive.

Validation reconstructed **75,516 forecast-metric rows and 53,780 comparison rows**. The supporting audit checked **3,494,293 repairs and 4,240,461 donor references**, plus 813 detector rows and 12 aggregate tables. The seed-101 replay's maximum difference was 2.91e-11 MWh, within the approved tolerances; masks and statuses match exactly. All 100 automated tests pass. The only test warning concerns container physical-core discovery; the runner bounds its workers explicitly.

## Installation and administrative review

Follow `month3_windows_setup.md`: back up the current repository, copy the extracted folder's contents into its existing root, replace matching files, and retain `.git`. No deletions or manual source merges are required. Quick verification does not rerun the full experiments. The already completed experiment stages need not be repeated.

The approved 89-hour November allocation remains a proposal for researcher verification in `month3_activity_review.md`. Actual experiments ran December 4, 2026; no historical hours or signatures were fabricated, and `reports/time_log.md` is unchanged.

## New file counts by top-level directory

| Directory | New files |
|---|---:|
| `configs` | 1 |
| `docs` | 6 |
| `reports` | 2 |
| `requirements` | 1 |
| `results` | 18,721 |
| `scripts` | 2 |
| `src` | 7 |
| `tests` | 4 |
