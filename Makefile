.DEFAULT_GOAL := help
PYTHON ?= python3

.PHONY: help install dev lint format typecheck test coverage check serve demo assets docker clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[1m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Install Amplora
	$(PYTHON) -m pip install .

dev: ## Install with development tools and pre-commit hooks
	$(PYTHON) -m pip install -e ".[dev]"
	pre-commit install

lint: ## Lint with ruff
	ruff check src tests scripts
	ruff format --check src tests scripts

format: ## Auto-format and fix lint issues
	ruff format src tests scripts
	ruff check --fix src tests scripts

typecheck: ## Static type checks with mypy
	mypy

test: ## Run the test suite
	pytest

coverage: ## Run tests with a coverage report
	pytest --cov=amplora --cov-report=term-missing --cov-report=xml

check: lint typecheck test ## Everything CI runs

serve: ## Start the API and dashboard on http://127.0.0.1:8000
	amplora serve

demo: ## Seed demo data and serve the dashboard on http://127.0.0.1:8765
	$(PYTHON) scripts/demo_server.py 8765 .amplora_demo

assets: ## Regenerate README images (needs Playwright and a running demo server)
	$(PYTHON) scripts/generate_sample_data.py
	$(PYTHON) scripts/render_readme_assets.py
	$(PYTHON) scripts/capture_screenshots.py http://127.0.0.1:8765

docker: ## Build the container image
	docker build -t amplora:latest .

clean: ## Remove caches and build output
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml .coverage
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
