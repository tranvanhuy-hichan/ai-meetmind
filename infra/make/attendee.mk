ATTENDEE_DIR ?= infra/attendee/upstream
ATTENDEE_REPO ?= https://github.com/attendee-labs/attendee
ATTENDEE_REF ?= eaacec16f2939b595f196b3957a717bbb0ed23e9
ATTENDEE_FILES = -f $(ATTENDEE_DIR)/dev.docker-compose.yaml -f infra/attendee/compose.override.yaml
ifeq ($(DEPLOY_MODE),host)
ATTENDEE_FILES += -f infra/attendee/host.yaml
endif
ATTENDEE_COMPOSE = $(DOCKER_COMPOSE) --env-file $(ENV_FILE) -p meetmind-attendee --project-directory $(ATTENDEE_DIR) $(ATTENDEE_FILES)

.PHONY: attendee attendee-setup attendee-start attendee-key attendee-rekey attendee-whisper attendee-whisper-check attendee-zoom attendee-logs attendee-down use-attendee use-demo
attendee-setup: check-env ## Chuẩn bị source Attendee đã ghim và patch realtime
	@if [ ! -d $(ATTENDEE_DIR)/.git ]; then \
		mkdir -p $(ATTENDEE_DIR) && git -C $(ATTENDEE_DIR) init -q && \
		git -C $(ATTENDEE_DIR) remote add origin $(ATTENDEE_REPO) && \
		git -C $(ATTENDEE_DIR) fetch -q --depth 1 origin $(ATTENDEE_REF) && git -C $(ATTENDEE_DIR) checkout -q FETCH_HEAD; fi
	@python3 infra/scripts/attendee/patch_whisper.py $(ATTENDEE_DIR)
	@$(UV) python infra/scripts/attendee/bootstrap.py $(ATTENDEE_DIR)

attendee-start: network ## Build image Attendee một lần rồi chạy API/worker/scheduler
	$(ATTENDEE_COMPOSE) build attendee-app-local
	$(ATTENDEE_COMPOSE) up -d --no-build
	@ok=""; for i in $$(seq 1 60); do \
		$(ATTENDEE_COMPOSE) exec -T attendee-app-local python manage.py migrate >/dev/null 2>&1 && ok=1 && break; sleep 2; done; \
	[ -n "$$ok" ] || { echo "Attendee chưa sẵn sàng; xem make attendee-logs"; exit 1; }

attendee-key: ## Tạo API key khi chưa có (không in khóa ra log)
	@if grep -Eq '^ATTENDEE_API_KEY=.+' $(ENV_FILE); then echo "Giữ API key Attendee hiện có"; else \
		key=$$($(ATTENDEE_COMPOSE) exec -T attendee-app-local python manage.py shell < infra/scripts/attendee/create_api_key.py 2>/dev/null | grep '^API_KEY=' | cut -d= -f2); \
		[ -n "$$key" ] || exit 1; \
		python3 infra/scripts/set_env.py $(ENV_FILE) ATTENDEE_API_KEY "$$key"; \
		python3 infra/scripts/set_env.py infra/config/env/api/api.env ATTENDEE_API_KEY "$$key"; fi

attendee-rekey: ## Tạo lại API key Attendee khi khóa cũ không còn hợp lệ
	@python3 infra/scripts/set_env.py $(ENV_FILE) ATTENDEE_API_KEY ""
	@$(MAKE) attendee-key

attendee: attendee-setup ## Dựng và nối Attendee hoàn chỉnh
	@$(MAKE) attendee-start
	@$(MAKE) attendee-key
	@$(MAKE) attendee-whisper
	@$(MAKE) attendee-zoom-auto

attendee-whisper: whisper-setup ## Nạp token Whisper vào project Attendee
	@WHISPER_API_KEY="$(call dotenv_get,WHISPER_API_KEY)" $(ATTENDEE_COMPOSE) exec -T -e WHISPER_API_KEY attendee-app-local python manage.py shell < infra/scripts/attendee/set_whisper_credentials.py

attendee-whisper-check: ## Kiểm tra audio WebSocket thực từ worker
	$(ATTENDEE_COMPOSE) exec -T attendee-worker-local python manage.py shell < infra/scripts/attendee/check_whisper.py

attendee-zoom: ## Nạp khóa Zoom vào project Attendee
	@ZC_ID="$(call dotenv_get,ZOOM_CLIENT_ID)" ZC_SECRET="$(call dotenv_get,ZOOM_CLIENT_SECRET)" $(ATTENDEE_COMPOSE) exec -T -e ZC_ID -e ZC_SECRET attendee-app-local python manage.py shell < infra/scripts/attendee/set_zoom_credentials.py

attendee-logs: ## Log Attendee
	$(ATTENDEE_COMPOSE) logs -f --tail=100 attendee-app-local attendee-worker-local

attendee-down: ## Dừng Attendee, giữ database và Redis
	@[ ! -f $(ATTENDEE_DIR)/dev.docker-compose.yaml ] || $(ATTENDEE_COMPOSE) down

use-attendee: setup ## Chọn bot họp thật
	@python3 infra/scripts/set_env.py $(ENV_FILE) BOT_ADAPTER attendee
	@python3 infra/scripts/set_env.py infra/config/env/api/api.env BOT_ADAPTER attendee

use-demo: setup ## Chọn bot giả lập
	@python3 infra/scripts/set_env.py $(ENV_FILE) BOT_ADAPTER fake
	@python3 infra/scripts/set_env.py infra/config/env/api/api.env BOT_ADAPTER fake

.PHONY: attendee-zoom-auto
attendee-zoom-auto:
	@id="$(call dotenv_get,ZOOM_CLIENT_ID)"; secret="$(call dotenv_get,ZOOM_CLIENT_SECRET)"; \
	if [ -n "$$id" ] && [ -n "$$secret" ]; then \
		ZC_ID="$$id" ZC_SECRET="$$secret" $(ATTENDEE_COMPOSE) exec -T -e ZC_ID -e ZC_SECRET attendee-app-local python manage.py shell < infra/scripts/attendee/set_zoom_credentials.py; \
	else echo "Zoom chưa cấu hình; bỏ qua nạp khóa Zoom"; fi
