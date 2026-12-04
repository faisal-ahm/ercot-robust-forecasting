# Installing and checking the complete November delivery on Windows

The archive already includes completed experiments, fitted models, original datasets, all predictions and the compiled report. You do not need to rerun the experiments to use the delivery.

The delivery uses an ordinary ZIP. November prediction files were losslessly compacted inside it; all values, statuses and indices were checked exactly, and checkpoint hashes were refreshed. The storage audit is `results/month3_robustness/prediction_storage_compaction.json`. You do not need to run the optional compaction script after extracting this delivery.

## 1. Copy the update

Make a backup of your current project folder first. Extract `ercot-robust-forecasting_november_2026.zip`. Inside is one folder named `ercot-robust-forecasting`. Copy **that folder's contents** into:

`D:\Projects\UTA_Volunteering\2026_Fall\repo\ercot-robust-forecasting\ercot-robust-forecasting`

Replace matching files when Windows asks. Keep the existing `.git` folder: the ZIP does not contain one. Do not replace or delete the entire existing repository. No pre-existing files need deletion or renaming. Do not add another `ercot-robust-forecasting` wrapper level.

Open PowerShell and run:

```powershell
Set-Location 'D:\Projects\UTA_Volunteering\2026_Fall\repo\ercot-robust-forecasting\ercot-robust-forecasting'
Get-Item pyproject.toml, configs\month3.yaml, scripts\run_month3.py
Get-Item data\processed\v1\modeling_base.parquet
Get-Item results\month3_robustness\experiment_spec.json
Get-Item reports\monthly\2026-11_progress_report.pdf
git rev-parse --show-toplevel
```

These paths must be directly inside your working folder. The original Git history remains local and unchanged.

## 2. Set up Python

The verified environment uses CPython 3.12.16, with the numerical/package versions pinned in `requirements/month3-constraints.txt`. October used 3.12.14; its saved model predictions were verified again in the November environment. The runner accepts Python 3.12 for compatibility checks, while a resumed computation must match its recorded environment fingerprint, including the patch version. Use the exact recorded version for a new computational replay of the delivered frozen run. Other Python patch versions can perform the artifact-only checks but must not be assumed checkpoint-compatible.

```powershell
py -0p
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" -c requirements\month3-constraints.txt
.\.venv\Scripts\python.exe scripts\run_month3.py --stage versions
```

If `.venv` already exists, first check `.\.venv\Scripts\python.exe --version`; reuse it only if it is an appropriate Python 3.12 environment. Keep another existing environment intact and use a new environment directory if needed. A Python 3.11 or 3.13 environment is not the verified model-loading environment.

Optional PowerShell activation:

```powershell
.\.venv\Scripts\Activate.ps1
```

If your execution policy blocks activation, the explicit `.venv\Scripts\python.exe` commands above work without changing that policy. In Command Prompt, activation is `.venv\Scripts\activate.bat`.

The constraints file includes every directly imported scientific/runtime/testing package. The project install resolves their transitive dependencies. No temporary sandbox paths or special environment variables are needed. A container core-count warning was observed during execution; it fell back to logical cores, and the runner explicitly bounds compute workers. It did not prevent verification.

## 3. Quick verification without recomputing experiments

```powershell
(Get-FileHash data\processed\v1\modeling_base.parquet -Algorithm SHA256).Hash.ToLower()
.\.venv\Scripts\python.exe scripts\run_month3.py --stage preflight
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_month3.py --stage validate --quick
```

The dataset hash must be:

`c4fc9d0c55b7e95754786ea8e06c374cd131c6d4c9591b779a7a4b5afd10dac8`

Preflight verifies preservation, dependency compatibility, the original fitted-model prediction parity, missing-input behavior, both cohorts and all event-placement months. Tests use small fixtures and do not refit or overwrite October's research models. Quick validation checks all delivered checkpoint files and shared prediction/cohort hashes, immutable truth, frozen code/models/parameters, and the required counts: 140 pilot, 4,381 holdout, 913 replay and 770 negative controls. Disk speed affects its duration because it reads many files.

For a stronger reconstruction check, run:

```powershell
.\.venv\Scripts\python.exe scripts\run_month3.py --stage validate
```

This rebuilds every metric and matched comparison from saved predictions without rerunning models. It takes longer than the quick check. The delivered `artifact_validation.json` records the completed execution of this check.

## 4. Experiment stages and validated resume

These stages have already completed and their artifacts are included. On the compatible recorded environment, use `--resume` to validate and reuse existing complete work:

```powershell
.\.venv\Scripts\python.exe scripts\run_month3.py --stage preflight
.\.venv\Scripts\python.exe scripts\run_month3.py --stage fit-supplementary
.\.venv\Scripts\python.exe scripts\run_month3.py --stage pilot --resume
.\.venv\Scripts\python.exe scripts\run_month3.py --stage freeze
.\.venv\Scripts\python.exe scripts\run_month3.py --stage run --resume
.\.venv\Scripts\python.exe scripts\run_month3.py --stage verify --resume
.\.venv\Scripts\python.exe scripts\run_month3.py --stage collect
.\.venv\Scripts\python.exe scripts\run_month3.py --stage analyze
.\.venv\Scripts\python.exe scripts\run_month3.py --stage validate
```

`fit-supplementary` verifies the included HGB-C binary and does not refit it. `pilot` is the 2022 engineering run; `run` is the complete five-seed 2023-2025 suite. `verify` runs/reuses the isolated seed-101 replay and compares it with the original run. `freeze` checks the completed pilot and final specification. `collect` rebuilds the compact result views. `analyze` rebuilds summaries and figures from saved outputs. None calls an October benchmark-writing stage.

`--resume` is a verified reuse operation, not forced recomputation. Completed stages reject an ordinary repeat without `--resume`. An incomplete scenario directory is deliberately rejected rather than guessed complete. Keep it for diagnosis and move only that incomplete directory outside `results/month3_robustness/runs`; then rerun the corresponding stage with `--resume`. Earlier complete scenarios remain valid. Do not change config, model, parameter, prediction or scientific-source files to bypass fingerprint checks.

To independently recompute the already completed replay, work in a **separate copy** of the delivered repository. Rename `results\month3_robustness\runs\replay` to `replay_saved`, then run `--stage verify` without `--resume`, followed by `--stage collect` and `--stage validate`. This recomputes 913 evaluations, while retaining the delivered replay for comparison. Keep the original delivery unchanged. The main run comprises 4,381 evaluations; recomputing it is more expensive. The actual measured durations are recorded in `run_manifest.json`, and local hardware may differ.

`--stage all --resume` executes the stages in dependency order, including final analysis and report compilation. It requires LaTeX and exact checkpoint-compatible dependencies. The explicit stage sequence is easier when you only need one part.

## 5. Compile only the November report

The compiled PDF is already included. To compile locally, install a LaTeX distribution such as MiKTeX or TeX Live with `pdflatex` available on PATH, then run:

```powershell
.\.venv\Scripts\python.exe scripts\run_month3.py --stage build-report
```

The stage runs `pdflatex` twice from `reports\monthly`, using only `2026-11_progress_report.tex`, then removes its temporary LaTeX files. It does not rebuild September or October. Figures must be present, as they are in this ZIP. The report source contains the verified result tables; if a genuinely new study changes results, review and update the scientific narrative and tables before compiling.

## 6. Review Git before your own commit

```powershell
git status --short
git diff --stat
git diff -- README.md Makefile .gitignore docs/research_protocol.md
git ls-files --others --exclude-standard
git diff --name-only --diff-filter=D
git ls-files --others --ignored --exclude-standard results/month3_robustness
```

The deletion command should print nothing. The four existing text files above are extended only; historical scientific code, reports and time-log content are unchanged.

Intended tracking includes new source/tests/config/constraints/docs, the November LaTeX/PDF report, top-level CSV/JSON results, model metadata/calibration JSON, and figures. The detailed `runs` tree, data Parquets and model binaries are ignored to keep Git manageable. They are still all included in the delivery ZIP. Existing raw/processed datasets retain their previous ignore policy. Do not use `git add -f` on all generated binary data merely because the ZIP includes it.

Inspect the file inventory in `docs/month3_delivery_inventory.json` and `docs/month3_delivery_summary.md`. Review the proposed activity allocation in `docs/month3_activity_review.md` before completing a human time log. No November administrative hours were entered in `reports/time_log.md`. No commit or push was performed.
