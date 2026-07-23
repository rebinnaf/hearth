# hearth — common developer tasks. Run `make help` for the list.
.DEFAULT_GOAL := help
.PHONY: help install lint format test check viewer-install viewer-dev viewer-build viewer-lint docs

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install:  ## Install the package + dev tools (ruff, pre-commit, pytest)
	pip install -e ".[dev]"

lint:  ## Lint Python with ruff
	ruff check .

format:  ## Auto-format Python with ruff
	ruff format .

test:  ## Run the pytest suite (GPU-free)
	pytest tests/

check: lint test  ## Lint + test (the local CI gate)

viewer-install:  ## Install viewer deps (pnpm)
	cd viewer && pnpm install

viewer-dev:  ## Run the viewer dev server
	cd viewer && pnpm dev

viewer-build:  ## Production-build the viewer
	cd viewer && pnpm build

viewer-lint:  ## Lint the viewer (eslint)
	cd viewer && pnpm lint

docs:  ## Print where to start reading
	@echo "Start: markdowns/status/STATUS.md   Map: markdowns/README.md"
