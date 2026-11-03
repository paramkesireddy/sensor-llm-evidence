.PHONY: setup test lint data

setup:
	uv sync

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

data:
	uv run python scripts/download_data.py
