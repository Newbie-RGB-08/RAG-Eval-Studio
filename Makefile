.PHONY: dev reset lint test test-integration migrate

dev:
	docker compose up -d

reset:
	docker compose down -v && docker compose up -d

lint:
	ruff check .
	ruff format --check .

test: lint
	pytest tests/unit tests/api --cov=app/core --cov=app/services --cov-fail-under=70

test-integration:
	pytest tests/integration

migrate:
	alembic upgrade head
