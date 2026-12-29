# MeetMind

Ứng dụng hỗ trợ họp qua Google Meet, Zoom hoặc LiveKit (ngay trong trang): phụ đề và dịch trực tiếp, tài liệu đồng bộ, quản lý thành viên và biên bản sau họp.

Audio theo người nói từ Attendee được gửi tới dịch vụ phiên âm riêng. Whisper `base` tạo chữ tạm khi đang nói, `small` sửa bản cuối. Phụ đề hiện trên vùng Zoom/tài liệu và trong khung transcript, có nút **CC**.

Trong phòng LiveKit, chủ trì bấm **Ghi âm** khi đang họp: tiếng các micro được trộn thành một file `.m4a` lưu trên MinIO, xem ở thẻ **Bản ghi** sau khi họp xong (cần `ffmpeg`, đã có trong image API; chạy API trực tiếp trên máy thì cài riêng). Video và cuộc họp Meet/Zoom chưa ghi được.

## Chạy hằng ngày

Sau khi đã cấu hình `.env`, từ thư mục gốc chỉ cần:

```bash
make
```

Lệnh mặc định tương đương `make up`: bảo đảm Docker/PostgreSQL/MinIO cài sẵn đang chạy, khởi động Ollama, Whisper, Attendee (API/worker/scheduler + Postgres/Redis), API, web và tunnel đã cấu hình; tự nạp khóa Zoom nếu có, kiểm tra audio worker và chờ dịch vụ sẵn sàng. `make help` xem các lệnh thành phần.

## Bắt đầu

Cần Python 3.12, uv, Node.js 24, Docker Engine và Docker Compose hỗ trợ `!reset`/`!override` (2.24.4 trở lên). Postgres, MinIO và Ollama hiện là dịch vụ ngoài stack ứng dụng.

```bash
make setup                  # tạo file còn thiếu, không ghi đè cấu hình có sẵn
# Điền .env: DATABASE_URL, MINIO_ACCESS_KEY, MINIO_SECRET_KEY.
make install                # cài từ uv.lock và package-lock.json
make up                     # chế độ host cho máy Linux đang dùng dịch vụ cài sẵn
```

Mở http://localhost:3000. Chạy trực tiếp: `make api-local`, `make web-local`, `make whisper-local` ở các terminal riêng. Không chạy Whisper trực tiếp và container phiên âm cùng cổng 8178.

Hướng dẫn: [cài đặt](docs/getting-started.md), [Docker và mạng](docs/deployment.md), [Google/Zoom/LiveKit](docs/providers.md), [cân bằng tải](docs/design/livekit-load-balancer.md), [thêm máy worker](docs/workers.md), [Whisper realtime](docs/whisper.md).

## Cấu trúc

```text
apps/
  api/src/meetmind/
    domain/                 # mô hình và quy tắc thuần Python
    application/            # use case, services và ports
    infrastructure/         # database, bot, LLM, storage, email, ASR adapters
    api/                    # FastAPI, WebSocket, routes và composition root
    prompts/                # prompt có phiên bản, đóng gói cùng wheel
  web/src/
    app/                    # Next.js routes
    features/meetings/      # phụ đề, phòng họp, thành viên, hooks và styles
    features/documents/     # tài liệu và PDF viewer
    components/layout/      # khung giao diện
    components/ui/          # thành phần dùng chung
services/transcription/     # HTTP/WebSocket service, không phụ thuộc API nghiệp vụ
packages/speech/            # engine và kết quả ASR dùng chung
config/                    # template và local overrides
infra/                     # Dockerfile, Compose overlays và Make modules
scripts/                   # bootstrap, vận hành và tích hợp Attendee
third_party/attendee/       # upstream đã ghim, không commit source vendor vào repo này
tests/                     # API, realtime integration và dependency boundaries
docs/                      # kiến trúc, vận hành và migration
.local/                    # dữ liệu/chế độ chạy cục bộ; không phải mã nguồn
```

Hướng phụ thuộc và giao thức giữa dịch vụ: [architecture.md](docs/architecture.md). Ánh xạ từ cấu trúc cũ: [migration.md](docs/migration.md).

## Lệnh thường dùng

```bash
make check                  # Compose host mode
make check DEPLOY_MODE=bridge
make test                   # nghiệp vụ, API, realtime và ràng buộc kiến trúc
make typecheck build-web
make attendee-whisper-check # worker gửi PCM qua WebSocket thật
make logs
make down                   # giữ nguyên volume dữ liệu
```

`make help` liệt kê các lệnh. CI kiểm tra Python, TypeScript/build web, hai cấu hình Compose và build cả ba image.

Chế độ `bridge` dùng DNS container và cần địa chỉ Postgres/MinIO/Ollama mà container truy cập được. Chế độ `host` giữ tương thích với Postgres/MinIO/Ollama đang chỉ nghe trên loopback của máy Linux; chỉ API dùng host network. Không thay hostname trình duyệt bằng tên container: `PUBLIC_API_BASE` là URL công khai được gắn khi build web.

## Phạm vi đã kiểm tra

Đã có test cho luồng họp, phụ đề tạm/bản cuối, dịch, tổ chức, tài liệu, presenter và biên bản; đã thử audio qua WebSocket thực từ worker Attendee và kiểm tra phụ đề desktop/điện thoại. Độ trễ trên audio mẫu không phải cam kết cho cuộc họp thật. Quyền Google/Zoom, cuộc họp thật, tài khoản ngoài và chất lượng dịch cần kiểm chứng trên môi trường sử dụng.
