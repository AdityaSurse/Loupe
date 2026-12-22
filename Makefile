.PHONY: install test lint ui

PYTHON ?= .venv/bin/python
PIP ?= $(PYTHON) -m pip

install:
	$(PIP) install -e ".[vision,office,dev]"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src tests
	$(PYTHON) -m ruff format --check src tests

ui:
	cd ui && npm run build
	rm -rf src/loupe/server/static
	mkdir -p src/loupe/server/static
	cp -R ui/dist/. src/loupe/server/static/
