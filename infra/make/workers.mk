# Extra machines that take over work. See docs/workers.md.
WORKER_API_ENV := infra/config/env/worker-api/worker-api.env
WORKER_TRANSCRIPTION_ENV := infra/config/env/worker-transcription/worker-transcription.env
WORKER_API = $(DOCKER_COMPOSE) --env-file $(WORKER_API_ENV) -f compose.yaml -f infra/compose/worker-api.yaml
WORKER_TRANSCRIPTION = $(DOCKER_COMPOSE) --env-file $(WORKER_TRANSCRIPTION_ENV) -f infra/compose/worker-transcription.yaml $(if $(GPU),-f infra/compose/worker-transcription.gpu.yaml)

.PHONY: workers worker-access worker-access-stop worker-api worker-api-stop worker-transcription worker-transcription-stop
workers: ## Máy chính: liệt kê worker đang kết nối
	@$(COMPOSE) exec -T api-1 python -m meetmind.app.list_workers

worker-access: check-env ## Máy chính: mở database, Redis cho worker API trong mạng riêng
	$(COMPOSE) --profile workers up -d worker-access

worker-access-stop: ## Máy chính: đóng lại
	$(COMPOSE) --profile workers rm -sf worker-access

worker-api: ## Máy worker: chạy API, máy chính tự nhận
	@test -f $(WORKER_API_ENV) || { echo "Chép $(WORKER_API_ENV).example thành $(WORKER_API_ENV) và điền trước"; exit 1; }
	$(WORKER_API) build api-1
	$(WORKER_API) up -d --no-build --wait --wait-timeout 180 api-1

worker-api-stop: ## Máy worker: dừng API
	$(WORKER_API) rm -sf api-1

worker-transcription: ## Máy worker: chạy phiên âm (GPU=1 nếu có NVIDIA), máy chính tự nhận
	@test -f $(WORKER_TRANSCRIPTION_ENV) || { echo "Chép $(WORKER_TRANSCRIPTION_ENV).example thành $(WORKER_TRANSCRIPTION_ENV) và điền trước"; exit 1; }
	$(WORKER_TRANSCRIPTION) up -d --build --wait --wait-timeout 900
	$(WORKER_TRANSCRIPTION) logs --tail=5 transcription

worker-transcription-stop: ## Máy worker: dừng phiên âm
	$(WORKER_TRANSCRIPTION) down
