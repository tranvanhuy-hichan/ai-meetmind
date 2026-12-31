DOCKER_COMPOSE ?= docker compose
DEPLOY_MODE ?= host
API_URL ?= http://localhost:8000
WEB_URL ?= http://localhost:3000
OLLAMA_MODEL ?= qwen2.5:3b
ENV_FILE := infra/config/env/main/main.env
CONFIG := infra/config/api/runtime.yaml
COMPOSE_FILES := -f compose.yaml
ifeq ($(DEPLOY_MODE),host)
COMPOSE_FILES += -f infra/compose/host.yaml
else ifneq ($(DEPLOY_MODE),bridge)
$(error DEPLOY_MODE must be host or bridge)
endif
COMPOSE = $(DOCKER_COMPOSE) --env-file $(ENV_FILE) $(COMPOSE_FILES)
UV = uv run --locked --all-packages --extra postgres --extra whisper

define dotenv_get
$$(grep -E '^$(1)=' $(ENV_FILE) | head -1 | cut -d= -f2-)
endef

.PHONY: help setup check check-env install
help: ## Danh sách lệnh
	@echo "MeetMind — DEPLOY_MODE=host (máy hiện tại) hoặc bridge (mạng container)"
	@grep -hE '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  make %-24s %s\n", $$1, $$2}'

setup: ## Tạo cấu hình còn thiếu; giữ nguyên khóa và tùy chỉnh đã có
	@python3 infra/scripts/bootstrap.py

check-env: setup
	@if grep -q '^DATABASE_URL=.*CHANGE_ME' $(ENV_FILE) && [ -z "$${DATABASE_URL:-}" ]; then echo "Điền DATABASE_URL trong $(ENV_FILE)"; exit 1; fi
	@$(COMPOSE) --profile ai config -q

check: check-env ## Kiểm tra cấu hình Docker theo DEPLOY_MODE
	@echo "Compose hợp lệ ($(DEPLOY_MODE))"

install: setup ## Cài môi trường phát triển từ uv.lock và package-lock.json
	uv sync --locked --all-packages --extra postgres --extra whisper
	npm ci --prefix apps/web --no-audit --no-fund
