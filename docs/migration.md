# Ánh xạ cấu trúc cũ → mới

| Cũ | Mới |
|---|---|
| `backend/app` | `apps/api/src/meetmind/api` |
| `backend/core/{models,errors,languages,platforms}.py` | `apps/api/src/meetmind/domain` |
| `backend/core/{ports,services}` | `apps/api/src/meetmind/application` |
| `backend/adapters` | `apps/api/src/meetmind/infrastructure` |
| `backend/core/prompts.py` | `meetmind/infrastructure/llm/prompts.py` |
| `backend/prompts` | `apps/api/src/meetmind/prompts` (package data) |
| `backend/app/whisper_server.py` | `apps/transcription/src/meetmind_transcription/app.py` |
| `backend/adapters/asr/realtime.py` | `apps/transcription/src/meetmind_transcription/realtime.py` |
| engine faster-whisper | `packages/speech/src/meetmind_speech` |
| `frontend` | `apps/web` |
| `backend/tests` | `tests/api`, `tests/integration`, fixtures ở `tests/conftest.py` |
| `backend/config` | `infra/config/api` |
| `backend/.env` | `infra/config/env/api/api.env` |
| `backend/data` | `.local/api` |
| `deploy` | `infra/scripts` (vận hành), `infra` (cấu hình container) |
| `attendee-src` | `infra/attendee/upstream` |
| `docker-compose.yml` | `compose.yaml` + overlay trong `infra/compose` |

Các bước di chuyển đã giữ các thay đổi Whisper/phụ đề đang có, local credentials, dữ liệu local và checkout Attendee đã patch. Dependency Python được cài lại ở `.venv` root từ `uv.lock`; các artifact backend cũ được giữ trong `.local/legacy-backend` để có thể đối chiếu, không dùng làm môi trường chạy nữa.

Sau khi nhận source mới trên máy khác:

```bash
python3 infra/scripts/migrate_legacy.py --apply
make setup
make install
make check
make test
```

`make setup` cũng chạy bước migration state còn sót, chỉ khi đích chưa tồn tại; gặp xung đột sẽ dừng để không ghi đè. Máy có dữ liệu từ phiên bản cũ cần di chuyển local config/data theo bảng trên trước khi chạy `make api-local`; không copy đè `.env` hoặc xóa named volume. Không có migration schema database trong thay đổi này. Project và tên volume Docker hiện có được giữ; chạy `make start` sẽ chuẩn bị quyền cho user runtime mới.

Attendee được quản lý bằng project name cố định `meetmind-attendee`; sau khi đổi đường dẫn checkout, tạo lại container để bind mount trỏ vào `infra/attendee/upstream`, không khởi động lại container còn mount đường dẫn cũ. `make attendee` thực hiện việc này và tái dùng Postgres/Redis volume hiện có.
