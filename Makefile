IMAGE_TAG ?= latest
PAPERCLIP_DIR ?= ../paperclip

.PHONY: destroy
destroy: ## Tear down the stack
	pulumi destroy --yes

.PHONY: force-deploy
force-deploy: ## Force ECS to roll out the current image tag
	@aws ecs update-service \
		--cluster $$(pulumi stack output clusterName) \
		--service $$(pulumi stack output serviceName) \
		--force-new-deployment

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

.PHONY: logs
logs: ## Follow ECS server logs in CloudWatch
	@REGION=$$(pulumi config get aws:region); \
	aws logs tail /ecs/paperclip --follow --region $$REGION

.PHONY: preview
preview: ## Preview the stack
	pulumi preview

.PHONY: test
test: ## Run unit tests
	uv run python -m unittest discover -s tests -v

.PHONY: up
up: ## Deploy the stack
	pulumi up --yes
