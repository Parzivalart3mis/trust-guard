.PHONY: help up down build test test-unit test-integration lint seed demo eval migrate

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

up: ## Start all services (docker-compose up -d)
	docker-compose up -d

down: ## Stop all services
	docker-compose down

build: ## Build all Docker images
	docker-compose build

test: ## Run all tests with coverage
	cd backend && python -m pytest --cov=app --cov-report=term-missing --cov-report=html

test-unit: ## Run unit tests only
	cd backend && python -m pytest tests/unit -v

test-integration: ## Run integration tests only
	cd backend && python -m pytest tests/integration -v

lint: ## Run ruff + mypy on backend
	cd backend && ruff check . && ruff format . && mypy app

migrate: ## Run database migrations (Alembic)
	cd backend && alembic upgrade head

seed: ## Seed policies + sample reports
	cd backend && python scripts/seed_policies.py && python scripts/seed_reports.py

seed-policies: ## Seed only policy documents (chunk + embed)
	cd backend && python scripts/seed_policies.py

seed-reports: ## Seed sample reports
	cd backend && python scripts/seed_reports.py

demo: ## Run automated demo (submit report, show triage)
	cd backend && python scripts/demo.py

eval: ## Run evaluation against labeled dataset
	cd evaluation && python run_eval.py

coverage: ## Generate HTML coverage report
	cd backend && python -m pytest --cov=app --cov-report=html && echo "Open backend/htmlcov/index.html"

logs: ## Tail backend logs
	docker-compose logs -f backend

db-shell: ## Open psql shell to the database
	docker-compose exec db psql -U tsagent -d trust_safety

reset-db: ## Drop and recreate database
	docker-compose down -v
	docker-compose up -d db
	sleep 3
	cd backend && alembic upgrade head

format: ## Auto-format code with ruff
	cd backend && ruff format .
	cd backend && ruff check . --fix
