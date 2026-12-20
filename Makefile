.PHONY: install test lint build-ui build-dmg

PYTHON ?= .venv/bin/python
PIP ?= $(PYTHON) -m pip

install:
	$(PIP) install -e ".[vision,office,dev]"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src tests
	$(PYTHON) -m ruff format --check src tests

build-ui:
	cd ui && npm run build

build-dmg:
	cd ui && npx @tauri-apps/cli build --bundles dmg
