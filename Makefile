.PHONY: install test fixture verify reports clean-report-build

install:
	python -m pip install -e ".[dev]"

test:
	pytest -q

fixture:
	PYTHONPATH=src python scripts/validate_pipeline_fixture.py

verify: test fixture

reports:
	bash scripts/build_reports.sh

clean-report-build:
	find reports -type f \( -name '*.aux' -o -name '*.log' -o -name '*.out' -o -name '*.toc' -o -name '*.fls' -o -name '*.fdb_latexmk' \) -delete
