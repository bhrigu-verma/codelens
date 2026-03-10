# CodeLens Makefile
# Usage: make <target>

.PHONY: help up down build dev db-migrate seed logs ps clean lint test

COMPOSE = docker compose -f docker-compose.yml
API_DIR = apps/api
WEB_DIR = apps/web

help:   ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ─── Infrastructure ──────────────────────────────────────────────────────────

up: ## Start all services (detached)
	$(COMPOSE) up -d

down: ## Stop all services
	$(COMPOSE) down

build: ## Build all Docker images
	$(COMPOSE) build

restart: ## Restart all services
	$(COMPOSE) restart

ps: ## Show running containers
	$(COMPOSE) ps

logs: ## Tail all logs
	$(COMPOSE) logs -f

logs-api: ## Tail API logs
	$(COMPOSE) logs -f api

logs-worker: ## Tail worker logs
	$(COMPOSE) logs -f worker

# ─── Database ────────────────────────────────────────────────────────────────

db-migrate: ## Run Alembic migrations
	cd $(API_DIR) && alembic upgrade head

db-downgrade: ## Downgrade last migration
	cd $(API_DIR) && alembic downgrade -1

db-new-migration: ## Create new migration (usage: make db-new-migration MSG="description")
	cd $(API_DIR) && alembic revision --autogenerate -m "$(MSG)"

db-shell: ## Open psql shell
	$(COMPOSE) exec postgres psql -U codelens -d codelens

# ─── Development ─────────────────────────────────────────────────────────────

dev: ## Start infra only (postgres, redis, qdrant, neo4j, minio)
	$(COMPOSE) up -d postgres redis qdrant neo4j minio
	@echo "✓ Infrastructure running. Start API/Web separately for hot-reload."

dev-api: ## Start FastAPI with hot-reload
	cd $(API_DIR) && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-worker: ## Start Celery worker with hot-reload
	cd $(API_DIR) && watchmedo auto-restart --directory ./app --pattern="*.py" --recursive -- \
		celery -A app.core.celery_app:celery_app worker --loglevel=debug -Q ingestion,analysis,migration,monitoring

dev-web: ## Start Next.js dev server
	cd $(WEB_DIR) && npm run dev

# ─── Testing ─────────────────────────────────────────────────────────────────

test: ## Run all tests
	cd $(API_DIR) && pytest tests/ -v

test-fast: ## Run tests without slow integration tests
	cd $(API_DIR) && pytest tests/ -v -m "not integration"

test-cov: ## Run tests with coverage report
	cd $(API_DIR) && pytest tests/ --cov=app --cov-report=term-missing

# ─── Code quality ────────────────────────────────────────────────────────────

lint: ## Run ruff + mypy
	cd $(API_DIR) && ruff check app/ && mypy app/

fmt: ## Format code with ruff + black
	cd $(API_DIR) && ruff format app/ && black app/

# ─── Cleanup ─────────────────────────────────────────────────────────────────

clean: ## Remove all containers and volumes (destructive!)
	$(COMPOSE) down -v --remove-orphans

clean-clones: ## Remove all cloned repos from /tmp
	rm -rf /tmp/codelens_clones

# ─── Shortcuts ───────────────────────────────────────────────────────────────

setup: ## First-time setup: start infra + run migrations
	@cp -n .env.example .env || true
	@echo "→ Starting infrastructure..."
	$(COMPOSE) up -d postgres redis qdrant neo4j minio
	@echo "→ Waiting 10s for services..."
	@sleep 10
	@echo "→ Running migrations..."
	cd $(API_DIR) && alembic upgrade head
	@echo "✓ Setup complete! Run 'make dev-api' and 'make dev-web' in separate terminals."
