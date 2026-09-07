.PHONY: help install dev docker-up docker-down test lint format migrate

help:
	@echo "OBSEDIAN Development Makefile"
	@echo "------------------------------"
	@echo "make install      - Install local python dependencies"
	@echo "make dev          - Run backend locally with uvicorn"
	@echo "make docker-up    - Start full stack in Docker Compose"
	@echo "make docker-down  - Stop all running containers"
	@echo "make test         - Run backend automated pytest suite"
	@echo "make lint         - Run code linting"
	@echo "make format       - Format code"
	@echo "make migrate      - Run database migrations with Alembic"

install:
	python3 -m pip install --upgrade pip
	pip install -e ./backend[dev]

dev:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

docker-up:
	docker compose up --build

docker-down:
	docker compose down

test:
	cd backend && pytest tests/ -v

lint:
	cd backend && flake8 app tests || true

format:
	cd backend && black app tests || true

migrate:
	cd backend && alembic upgrade head
