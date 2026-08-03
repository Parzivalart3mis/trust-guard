.PHONY: help install up down build logs test test-unit test-integration coverage lint format migrate seed seed-policies seed-reports demo dev-api dev-web reset-db

PY := backend/.venv/bin/python

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## Create the venv and install backend + frontend dependencies
	python3 -m venv backend/.venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r backend/requirements-dev.txt
	cd frontend && npm install

up: ## Start Postgres, the API and the dashboard (docker compose)
	docker compose up -d

down: ## Stop all services
	docker compose down

build: ## Rebuild the Docker images
	docker compose build

logs: ## Tail the backend logs
	docker compose logs -f backend

dev-api: ## Run the API locally with reload
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web: ## Run the dashboard dev server
	cd frontend && npm run dev

test: ## Run the whole test suite
	$(PY) -m pytest backend/tests

test-unit: ## Run unit tests only
	$(PY) -m pytest backend/tests/unit

test-integration: ## Run integration tests only
	$(PY) -m pytest backend/tests/integration

coverage: ## Run tests with a coverage report
	$(PY) -m pytest backend/tests --cov=backend/app --cov-report=term-missing --cov-report=html
	@echo "HTML report: htmlcov/index.html"

lint: ## Lint the backend and typecheck the frontend
	$(PY) -m ruff check backend/app backend/tests
	cd frontend && npm run lint

format: ## Auto-format and fix lint issues
	$(PY) -m ruff format backend/app backend/tests
	$(PY) -m ruff check --fix backend/app backend/tests

migrate: ## Apply database migrations
	cd backend && ../$(PY) -m alembic upgrade head

reset-db: ## Drop the database volume and re-migrate
	docker compose down -v
	docker compose up -d db
	sleep 5
	$(MAKE) migrate

seed: seed-policies seed-reports ## Seed policies and sample reports

seed-policies: ## Chunk, embed and index the policy documents
	cd backend && ../$(PY) scripts/seed_policies.py

seed-reports: ## Create sample reports (add ARGS=--triage to triage them)
	cd backend && ../$(PY) scripts/seed_reports.py $(ARGS)

demo: ## Run one report through the full pipeline and print the result
	cd backend && ../$(PY) scripts/run_demo.py
