.PHONY: help install install-dev build serve dev test smoke clean

PY := .venv/bin/python
PIP := .venv/bin/pip

help:
	@echo "MYOrchard development commands"
	@echo "  make install      create .venv and install backend dependencies"
	@echo "  make install-dev  install backend + test dependencies, and frontend packages"
	@echo "  make build        build the React frontend into frontend/dist"
	@echo "  make serve        run the full application (API + built UI) on port 3000"
	@echo "  make dev          run the API with reload on port 8000"
	@echo "  make test         run the pytest suite"
	@echo "  make smoke        run the end-to-end API smoke workflow"
	@echo "  make clean        remove storage, caches and the frontend build"

install:
	python3 -m venv .venv && $(PIP) install --upgrade pip && $(PIP) install -r requirements.txt

install-dev: install
	$(PIP) install -r requirements-dev.txt
	cd frontend && npm install

build:
	cd frontend && npm install && npm run build

serve:
	$(PY) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 3000

dev:
	$(PY) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload

test:
	$(PY) -m pytest

smoke:
	$(PY) -m scripts.smoke

clean:
	rm -rf storage .pytest_cache frontend/dist
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
