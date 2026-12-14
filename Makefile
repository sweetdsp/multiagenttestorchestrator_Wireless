.PHONY: install data data-check test eval eval-live lint demo ci clean-runs

export LLM_MODE ?= offline
PY ?= python

install:
	$(PY) -m pip install -e ".[dev]"

# Regenerate every deterministic data file (fixed seeds -> identical bytes).
data:
	$(PY) -m scripts.generate_all

# Fails if regenerating data would change any committed file.
data-check:
	$(PY) -m scripts.generate_all --check

# Unit tests + dashboard smoke test. Always offline.
test:
	LLM_MODE=offline $(PY) -m pytest tests/unit; rc=$$?; [ $$rc -eq 0 ] || [ $$rc -eq 5 ]

# 60-case golden evaluation; fails the build if any gate misses (Offline mode).
eval:
	LLM_MODE=offline $(PY) -m pytest tests/eval
	LLM_MODE=offline $(PY) -m src.evaluation --report runs/eval_report.md

# Informational only: same cases through OpenAI/Gemini. Never gates the build.
eval-live:
	LLM_MODE=live $(PY) -m scripts.eval_live

lint:
	ruff check .

demo:
	$(PY) -m streamlit run app/Home.py

ci: lint test data-check eval

clean-runs:
	rm -rf runs
