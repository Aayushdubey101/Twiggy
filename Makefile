.PHONY: help infra-up infra-down infra-logs backend-dev worker-dev frontend-dev backend-lint backend-type backend-test frontend-lint frontend-type

help:
	@echo "Twiggy V1 commands:"
	@echo "  make infra-up        Start PostgreSQL, Redis, Typesense, and Kafka"
	@echo "  make infra-down      Stop infrastructure containers"
	@echo "  make infra-logs      Tail infrastructure logs"
	@echo "  make backend-dev     Run FastAPI backend in reload mode"
	@echo "  make worker-dev      Run Kafka background worker"
	@echo "  make frontend-dev    Run Next.js frontend dev server"
	@echo "  make backend-lint    Run Ruff linter on backend"
	@echo "  make backend-type    Run MyPy type checks on backend"
	@echo "  make backend-test    Run Pytest suite on backend"
	@echo "  make frontend-lint   Run ESLint on frontend"
	@echo "  make frontend-type   Run TypeScript type check on frontend"

infra-up:
	docker compose up -d postgres redis typesense kafka

infra-down:
	docker compose down

infra-logs:
	docker compose logs -f

backend-dev:
	cd backend && uv run uvicorn twiggy.main:app --reload --host 0.0.0.0 --port 8000

worker-dev:
	cd worker && uv run python -m twiggy_worker.main

frontend-dev:
	cd frontend && npm run dev

backend-lint:
	cd backend && uv run ruff check src tests

backend-type:
	cd backend && uv run mypy src

backend-test:
	cd backend && uv run pytest

frontend-lint:
	cd frontend && npm run lint

frontend-type:
	cd frontend && npx tsc --noEmit
