ifeq ($(OS),Windows_NT)
  PY ?= .venv/Scripts/python.exe
  BOOTSTRAP_PY ?= python
else
  PY ?= .venv/bin/python
  BOOTSTRAP_PY ?= python3
endif
SERIES ?=

.PHONY: setup test probe ingest api web web-build app demo-export demo-view guard guard-all lint check

setup:
	$(BOOTSTRAP_PY) -m venv .venv
	$(PY) -m pip install -U pip
	$(PY) -m pip install -e ".[dev]"
	sh scripts/install_git_hooks.sh
	@test -f .env || cp .env.example .env
	@echo "Setup done. Edit .env if your data clone is not at ../stl-hackathon-2026-grid-starter"

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests scripts

probe:
	@test -n "$(SERIES)" || (echo "usage: make probe SERIES=<series_id>" && exit 1)
	$(PY) scripts/probe_schema.py $(SERIES)

ingest:
	$(PY) -m utilitylens.ingest $(ARGS)

# Loopback only: utilitylens.api.serve() refuses any non-loopback host.
api:
	$(PY) -m utilitylens.api --reload

web:
	cd web && npm install && npm run dev

# Build the web app once; the API then serves it at http://127.0.0.1:8000/
web-build:
	cd web && npm ci && npm run build

# One command for judges: build the UI and start the API that serves it (loopback only).
app: web-build
	$(PY) -m utilitylens.api

# Hosted demo: finished results for a few teams as static files in .cache/demo. Uploads nothing.
DEMO_TEAMS ?= --team "SEN Otters" --team "FlyQuest Red" --team "Sentinels"
demo-export:
	cd web && npm ci && npm run build:demo
	$(PY) -m utilitylens.demo $(DEMO_TEAMS) --web web/dist-demo

demo-view:
	$(PY) -m http.server 8080 --bind 127.0.0.1 --directory .cache/demo

# Staged files (paths + content). Runs automatically as the pre-commit hook.
guard:
	$(PY) scripts/guard_no_data.py --staged

# Every tracked file (paths + content) and every path in history. Same as CI.
guard-all:
	$(PY) scripts/guard_no_data.py --tracked
	$(PY) scripts/guard_no_data.py --history

check: lint test guard-all
