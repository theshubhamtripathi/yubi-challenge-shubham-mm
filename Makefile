# Market-making agent — build and run entry points.
# `make run` is the single command the graders use: it builds the Docker image
# and runs the demo profile end to end. Target < 150 s cold (3 min hard limit).

SHELL := bash
.ONESHELL:
.SHELLFLAGS := -eu -o pipefail -c

IMAGE := mm-agent:demo
PY := python
VENV := .venv
VPY := $(VENV)/bin/python
# Windows virtualenvs put the interpreter under Scripts/ instead of bin/.
ifeq ($(wildcard $(VENV)/bin/python),)
VPY := $(VENV)/Scripts/python
endif

.PHONY: run run-local test lint typecheck bench report check clean venv demo-data

run: ## Build the image and run the demo profile (the one grading command).
	docker build -t $(IMAGE) .
	docker run --rm -v "$(CURDIR)/reports:/app/reports" $(IMAGE) run --profile demo

run-local: venv demo-data ## Same demo pipeline in a local venv, no Docker.
	$(VPY) -m mm_agent.cli run --profile demo

venv: ## Create the venv and install pinned deps (idempotent).
	test -d $(VENV) || $(PY) -m venv $(VENV)
	$(VPY) -m pip install --quiet --upgrade pip
	$(VPY) -m pip install --quiet -r requirements.lock
	$(VPY) -m pip install --quiet --no-deps -e .

demo-data: ## Regenerate the committed sample episodes.
	$(VPY) -m mm_agent.cli gen-sample --out data/sample

test: venv ## Full fast test suite with the coverage gate.
	$(VPY) -m pytest --cov=mm_agent --cov-report=term-missing

lint: venv ## Ruff lint.
	$(VPY) -m ruff check src tests

typecheck: venv ## Mypy (strict on book/risk/accounting).
	$(VPY) -m mypy src/mm_agent

bench: venv ## Full statistical study; writes reports/summary.md + report.html.
	$(VPY) -m mm_agent.cli bench --profile full
	$(VPY) -m mm_agent.cli report

report: venv ## Rebuild the HTML report from the latest bench results.
	$(VPY) -m mm_agent.cli report

check: lint typecheck test ## Everything CI runs, plus the submission check.
	$(VPY) scripts/check_submission.py

clean: ## Remove caches and generated reports (keeps committed final artifacts).
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	find reports -type f ! -name summary.md ! -name report.html ! -name .gitkeep -delete 2>/dev/null || true
