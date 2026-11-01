# CityRisk — one readable line per target. Targets for later phases print
# "not implemented until P<n>" and exit 2 until that phase lands.
PYTHON   ?= python3.11
VENV     ?= .venv
PY       := $(VENV)/bin/python
PROFILE  ?= demo
SCENARIO ?= baseline
DROP     ?= .
DROP_ZIP ?= cityrisk_ml_drop.zip

.PHONY: setup lint test seed feeds run web precompute bench bench-city smoke ml-verify replay-data dashboard-bundle

setup:      ; $(PYTHON) -m venv $(VENV) && $(PY) -m pip install -q --upgrade pip && $(PY) -m pip install -q -e '.[dev]' && cd web && npm ci
lint:       ; $(PY) -m ruff check . && $(PY) -m mypy engine api llm
test:       ; $(PY) -m pytest -q -m "not docker"
seed:       ; $(PY) -m generator.build_city --profile $(PROFILE) --scenario $(SCENARIO) --out data/city/$(SCENARIO)/
feeds:      ; $(PY) -m feeds.fetch_all
run:        ; $(PY) -m api.openapi_export && $(PY) -m uvicorn api.main:app --reload --port 8000 --no-access-log --timeout-graceful-shutdown 3
web:        ; cd web && npm run dev
precompute: ; $(PY) -m engine.precompute
bench:      ; $(PY) -m engine.bench
bench-city: ; $(PY) -m generator.build_city --profile city --out build/bench_city/ && $(PY) -m engine.bench --city build/bench_city --startup-target-s 0
smoke:      ; @if [ -f tests/test_api_smoke.py ]; then $(PY) -m pytest -q -m smoke; else echo "make smoke: not implemented until P4" >&2; exit 2; fi
ml-verify:  ; $(PY) scripts/verify_ml_artifacts.py $(DROP)
replay-data: ; @if [ -f $(DROP_ZIP) ]; then unzip -o -q $(DROP_ZIP) 'data/city/replay/*' && ls data/city/replay; else echo "make replay-data: put the P3 drop archive at $(DROP_ZIP) (it is not in git, D-033)" >&2; exit 2; fi
dashboard-bundle: ; cd web && npx tsc -b && npx vite build --mode deploy --outDir ../deploy/dashboard-build --emptyOutDir  # Gradio Space (D-802)
