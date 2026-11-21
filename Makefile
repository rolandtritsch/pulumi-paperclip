.DEFAULT_GOAL := help

.PHONY: help
help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "%-15s %s\n", $$1, $$2}'

.PHONY: test
test: ## Run unit tests
	uv run python -m unittest discover -s tests -v

.PHONY: up
up: ## Deploy the stack
	pulumi up --yes
