.PHONY: setup lint format test test-all check refresh validate-quick all clean

setup: ## install the locked environment and git hooks
	uv sync --all-extras
	uv run pre-commit install

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test: ## fast tests (what CI runs)
	uv run pytest -m "not slow and not network and not db"

test-all:
	uv run pytest

check: lint test
	uv run mw config check

refresh: ## pull every source again and rebuild data/interim (safe to repeat)
	uv run mw refresh

validate-quick: ## 20-replicate synthetic coverage check
	uv run mw validate synthetic --quick

# Rebuild the site and pass tables from what is on disk, then fit each named model run again
# and require its stored figures back exactly (decision record 0045). The Gate 1 report is not
# part of this: its output lists counts that stay out of the repository.
all:
	uv run mw sites build
	uv run mw coverage build
	uv run mw validate reproduce --allow-unconfirmed

clean:
	rm -rf .pytest_cache .ruff_cache .hypothesis htmlcov
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
