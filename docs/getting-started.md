# Bắt đầu từ repository root

## Chuẩn bị

Dùng Python 3.12 (đã khai báo trong `.python-version`), uv, Node.js 24 và Docker Compose >= 2.24.4. Host mode cần Linux. MinIO và PostgreSQL của máy tiếp tục được sử dụng; Ollama phục vụ dịch/biên bản.

```bash
make setup
# Điền infra/config/env/main/main.env: DATABASE_URL, MINIO_ACCESS_KEY, MINIO_SECRET_KEY
make install
make check
```

`uv.lock` khóa dependency cho toàn bộ Python workspace. Một `.venv` ở root phục vụ phát triển và test; không tạo venv trong từng ứng dụng. `apps/web/package-lock.json` khóa dependency web.

## Chạy Docker trên máy hiện tại

```bash
make
```

Lệnh `make` (hoặc `make up`) thực hiện: bật dịch vụ host đã cài nếu cần → Ollama → transcription → chuẩn bị Attendee → nạp khóa bot/Zoom → API/web → tunnel → kiểm tra sẵn sàng. Attendee chỉ build một image dùng chung cho API, worker và scheduler. Lần đầu có thể cần tải image và model.

Nếu Whisper đang chạy bằng `make whisper-local`, dừng terminal đó trước khi dùng container transcription. Để chỉ dựng phần ứng dụng khi các dịch vụ AI đã có: `make start`.

## Chạy trực tiếp để phát triển

Tất cả lệnh dưới đây chạy từ root, mỗi dịch vụ một terminal:

```bash
make whisper-local
make api-local
make web-local
```

`make attendee` chuẩn bị bot (Docker). `infra/config/api/local.yaml` là cấu hình adapter local, root `infra/config/env/main/main.env` chứa khóa dùng chung; `infra/config/env/api/api.env` và `infra/config/env/transcription/transcription.env` là local override không commit. Nếu muốn dùng template override: sao chép file `*.env.example` tương ứng thành `*.env`.

Dữ liệu local nằm trong `.local/api`. Prompt đóng gói cùng API. Không chạy lệnh `cd backend`, không dùng các import `app.*`, `core.*` hoặc `adapters.*` cũ.

## Kiểm tra

```bash
make test
make typecheck build-web
make attendee-whisper-check
make status
```

Hướng dẫn khóa Google/Zoom: [providers.md](providers.md). Các lựa chọn mạng và migration: [deployment.md](deployment.md), [migration.md](migration.md).

Dịch vụ host được tái sử dụng, không tạo lại dữ liệu. MinIO user service có thể khởi động với quyền người dùng; Docker/PostgreSQL system service cần quyền quản lý systemd đã thiết lập một lần trên máy. Lệnh không tự cài hệ điều hành, database hoặc tạo khóa Google/Zoom/Cloudflare.
