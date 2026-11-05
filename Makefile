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
