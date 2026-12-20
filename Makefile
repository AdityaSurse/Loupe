.PHONY: install test lint

PYTHON ?= .venv/bin/python
PIP ?= $(PYTHON) -m pip

install:
	$(PIP) install -e ".[dev]"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src tests
	$(PYTHON) -m ruff format --check src tests
