.PHONY: sync test lint fmt type check run

sync:
	uv sync

test:
	uv run pytest

lint:
	uv run ruff check src tests

fmt:
	uv run ruff format src tests

type:
	uv run ty check src tests

check: lint type test

run:
	uv run dojo
