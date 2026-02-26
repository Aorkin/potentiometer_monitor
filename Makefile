# Auto-detect Python 3.13 (Homebrew) → python3 → python
PYTHON := $(shell \
  command -v /opt/homebrew/bin/python3.13 2>/dev/null || \
  command -v python3.13 2>/dev/null || \
  command -v python3    2>/dev/null || \
  echo python)
VENV   := .venv
PY     := $(VENV)/bin/python

.PHONY: install test cov clean run mock

install:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -q -r requirements-dev.txt

test:
	$(VENV)/bin/pytest

cov:
	$(VENV)/bin/pytest --cov=app --cov-report=term-missing

clean:
	find . -name __pycache__ -exec rm -rf {} + 2>/dev/null; \
	find . -name .pytest_cache -exec rm -rf {} + 2>/dev/null; \
	find . -name "*.pyc" -delete 2>/dev/null; true

run:
	$(PY) potentiometer_monitor.py

mock:
	$(PY) tools/mock_arduino.py
