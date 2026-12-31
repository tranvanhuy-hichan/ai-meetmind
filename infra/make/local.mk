.PHONY: verify-images api-local web-local whisper-local whisper-setup test typecheck build-web ollama db-help
api-local: setup ## Chạy API trực tiếp từ workspace
	$(UV) uvicorn meetmind.app.main:create_app --factory --host 0.0.0.0 --port 8000 --loop asyncio

web-local: ## Chạy giao diện ở cổng 3000
	npm --prefix apps/web run dev

whisper-setup: setup ## Tạo/đồng bộ token riêng cho Whisper
	@python3 infra/scripts/setup_whisper.py

whisper-local: whisper-setup ## Chạy Whisper trực tiếp ở cổng 8178
	$(UV) uvicorn meetmind_transcription.app:create_app --factory --host 0.0.0.0 --port 8178 --loop asyncio

test: ## Chạy test nghiệp vụ, tích hợp và ràng buộc kiến trúc
	$(UV) pytest -q

typecheck: ## Kiểm tra TypeScript
	npm --prefix apps/web run typecheck

build-web: ## Build Next.js standalone
	npm --prefix apps/web run build

ollama: ## Bảo đảm Ollama đang chạy và có model dịch
	@command -v ollama >/dev/null || { echo "Cần cài Ollama trước"; exit 1; }
	@curl -fs http://localhost:11434/api/version >/dev/null 2>&1 || { \
		nohup ollama serve >/tmp/meetmind-ollama.log 2>&1 & \
		for i in $$(seq 1 30); do curl -fs http://localhost:11434/api/version >/dev/null 2>&1 && break; sleep 1; done; }
	@curl -fs http://localhost:11434/api/version >/dev/null
	@ollama list | grep -q "^$(OLLAMA_MODEL)" || ollama pull $(OLLAMA_MODEL)

db-help: ## In câu lệnh tạo database PostgreSQL
	@echo "CREATE USER meetmind WITH PASSWORD 'your-password';"
	@echo "CREATE DATABASE meetmind OWNER meetmind;"

verify-images: ## Kiểm tra HTTP, quyền và LibreOffice trong image đã build
	$(UV) python infra/scripts/verify_images.py
