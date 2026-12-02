.PHONY: install test lint eval run report simulate

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check src tests tools

eval:
	codemod-eval-gate

run:
	uvicorn codemod_gateway.api.main:app --reload

simulate:
	python tools/simulate_pilot.py

report: simulate
	codemod-rollout-report --events data/simulated/events.jsonl \
		--velocity data/simulated/velocity.csv --out docs/rollout-report.md \
		--title "Pilot rollout report (simulated data)"
