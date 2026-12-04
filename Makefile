.PHONY: install test fixture verify month2 reports clean-report-build

install:
	python -m pip install -e ".[dev]"

test:
	pytest -q

fixture:
	PYTHONPATH=src python scripts/validate_pipeline_fixture.py

verify: test fixture

month2:
	python scripts/run_month2.py --stage all

reports:
	bash scripts/build_reports.sh $(MONTH)

clean-report-build:
	find reports -type f \( -name '*.aux' -o -name '*.log' -o -name '*.out' -o -name '*.toc' -o -name '*.fls' -o -name '*.fdb_latexmk' \) -delete

# November stages are additive; they do not invoke historical writing stages.
.PHONY: month3 month3-check month3-analyze month3-report
month3:
	python scripts/run_month3.py --stage all --resume

month3-check:
	python scripts/run_month3.py --stage preflight
	python -m pytest -q
	python scripts/run_month3.py --stage validate --quick

month3-analyze:
	python scripts/run_month3.py --stage analyze

month3-report:
	python scripts/run_month3.py --stage build-report
