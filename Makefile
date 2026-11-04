.PHONY: setup test lint data paper figures

setup:
	uv sync

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

data:
	uv run python scripts/download_data.py

figures:
	uv run python scripts/make_figures.py

paper: figures
	uv run python scripts/check_paper_numbers.py paper/main.tex paper/numbers.json
	cd paper && if command -v latexmk >/dev/null 2>&1; then \
	  latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex; \
	else \
	  $${TECTONIC:-$$(command -v tectonic || echo $$HOME/.local/bin/tectonic)} --keep-logs main.tex; \
	fi
