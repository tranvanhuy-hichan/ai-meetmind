.PHONY: up up-demo start roll dev down restart logs ps status shell whisper-start network
network: setup
	@python3 scripts/runtime.py network -- $(COMPOSE)

whisper-start: whisper-setup ## Build/chạy dịch vụ transcription bằng Docker
	@$(MAKE) network
	@python3 scripts/runtime.py check-port transcription -- $(COMPOSE) --profile ai
	$(COMPOSE) --profile ai build transcription
	@python3 scripts/runtime.py prepare transcription -- $(COMPOSE) --profile ai
	$(COMPOSE) --profile ai up -d --no-build --wait --wait-timeout 900 transcription

start: check-env network ## Build/chạy API và web (không tạo lại bot)
	$(COMPOSE) build api-1 web
	@python3 scripts/runtime.py prepare api-1 -- $(COMPOSE)
	@$(MAKE) roll
	$(COMPOSE) up -d --no-build --wait --wait-timeout 180 web

# One API process at a time, so the other keeps serving. The gateway starts after both; if it is running it only reloads.
roll: ## Thay lần lượt từng bản API để không gián đoạn
	$(COMPOSE) up -d --wait --wait-timeout 60 redis
	$(COMPOSE) up -d --no-build --no-deps --wait --wait-timeout 180 api-1
	$(COMPOSE) up -d --no-build --no-deps --wait --wait-timeout 180 api-2
	$(COMPOSE) up -d --no-build --wait --wait-timeout 60 gateway
	@$(COMPOSE) exec -T gateway nginx -s reload

# Recursive commands enforce order even when make is invoked with -j.
up: check-env ## Chạy toàn bộ dịch vụ và kiểm tra sẵn sàng
	@$(MAKE) host-services
	@$(MAKE) ollama
	@$(MAKE) whisper-start
	@$(MAKE) attendee
	@$(MAKE) use-attendee
	@$(MAKE) start
	@$(MAKE) tunnel-auto
	@$(MAKE) attendee-whisper-check
	@$(MAKE) ready

up-demo: check-env ## Chạy cuộc họp mẫu, không cần bot hoặc Whisper
	@$(MAKE) ollama
	@$(MAKE) use-demo
	@$(MAKE) start

dev: check-env network ## Chạy Docker với source reload cho API/web
	$(COMPOSE) -f infra/compose/dev.yaml build api-1 web
	@python3 scripts/runtime.py prepare api-1 -- $(COMPOSE)
	$(COMPOSE) -f infra/compose/dev.yaml up -d --no-build --wait --wait-timeout 180 api-1 api-2 gateway web

down: ## Dừng dịch vụ, giữ toàn bộ volume dữ liệu
	$(COMPOSE) --profile ai --profile tunnel down --remove-orphans
	@$(MAKE) attendee-down

restart: network ## Tạo lại API để nhận thay đổi môi trường/cấu hình
	@$(MAKE) roll

logs: ## Xem log API, web và phiên âm
	$(COMPOSE) --profile ai logs -f --tail=100

ps: ## Trạng thái các container
	$(COMPOSE) --profile ai ps
	@[ ! -d $(ATTENDEE_DIR) ] || $(ATTENDEE_COMPOSE) ps

status: ## Kiểm tra các endpoint trên máy
	@python3 scripts/runtime.py status

shell: ## Shell không đặc quyền trong API container
	$(COMPOSE) exec api-1 sh

.PHONY: tunnel-start tunnel-auto tunnel-logs tunnel-stop
tunnel-start: check-env network ## Chạy Cloudflare Tunnel đã cấu hình
	@python3 scripts/runtime.py tunnel -- $(COMPOSE) --profile tunnel

tunnel-auto: check-env network
	@python3 scripts/runtime.py tunnel --optional -- $(COMPOSE) --profile tunnel

tunnel-logs: ## Xem log Cloudflare Tunnel
	$(COMPOSE) --profile tunnel logs -f --tail=50 cloudflared

tunnel-stop: ## Dừng Cloudflare Tunnel
	$(COMPOSE) --profile tunnel stop cloudflared

.PHONY: host-services ready
host-services: setup ## Bật Docker, PostgreSQL và MinIO đã cài nếu đang tắt
	@$(UV) python scripts/host_services.py --mode $(DEPLOY_MODE)

ready: ## Kiểm tra toàn bộ dịch vụ sau khi khởi động
	@python3 scripts/runtime.py ready -- $(COMPOSE) --profile ai --profile tunnel
