IMAGE_TAG ?= latest
PAPERCLIP_DIR ?= ../paperclip
.DEFAULT_GOAL := help

.PHONY: help
help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "%-15s %s\n", $$1, $$2}'

.PHONY: image-push
image-push: ## Build and push the paperclip server image to ECR
	@REPO=$$(pulumi stack output ecrRepositoryUrl); \
	REGION=$$(pulumi config get aws:region); \
	aws ecr get-login-password --region $$REGION | docker login --username AWS --password-stdin $${REPO%/*}; \
	docker build -t paperclip-server:$(IMAGE_TAG) $(PAPERCLIP_DIR); \
	docker tag paperclip-server:$(IMAGE_TAG) $$REPO:$(IMAGE_TAG); \
	docker push $$REPO:$(IMAGE_TAG)

.PHONY: test
test: ## Run unit tests
	uv run python -m unittest discover -s tests -v

.PHONY: up
up: ## Deploy the stack
	pulumi up --yes
