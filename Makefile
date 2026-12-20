.PHONY: install lint format typecheck test check thesis slides

install:
	uv sync

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

format:
	uv run ruff format src tests
	uv run ruff check --fix src tests

typecheck:
	uv run mypy

test:
	uv run pytest --cov --cov-report=term-missing

check: lint typecheck test

thesis:
	$(MAKE) -C docs

slides:
	$(MAKE) -C docs slides
