# MeetMind

Phòng họp và trợ lý họp AI. Họp ngay trên trình duyệt (LiveKit), qua Google Meet hoặc Zoom, có phụ đề trực tiếp kèm tên người nói, dịch sang ngôn ngữ riêng của từng người, và biên bản do LLM tự chạy soạn sau họp.

> **Mã nguồn công khai để tham khảo, không được dùng cho mục đích thương mại.** Xem [Giấy phép](#giấy-phép).

![Phòng họp đang mở tài liệu chung, phụ đề tiếng Anh ở bên phải](docs/images/01-tai-lieu-phu-de.webp)

## Tính năng

**Trong cuộc họp**

- Phụ đề trực tiếp theo từng người nói, mỗi người chọn ngôn ngữ mình muốn đọc.
- Phòng video LiveKit, hoặc bot vào Google Meet và Zoom.
- Tài liệu chung nhiều tab, có chế độ trình bày để cả phòng xem cùng trang.
- Chat, bỏ phiếu, giơ tay xin phát biểu theo hàng chờ.
- Phòng chỉ âm thanh và nhấn để nói (giữ nút hoặc phím cách) cho nhiều người ngồi chung một phòng.
- Ghi âm cuộc họp LiveKit, nghe lại bằng trình phát có sóng âm.
- Mở trang khác thì cuộc gọi thu vào cửa sổ nhỏ ở góc.

**Sau cuộc họp**

- Biên bản gồm tóm tắt, quyết định và công việc; mỗi mục dẫn về câu đã nói. Xuất Word hoặc Markdown.
- Theo dõi công việc của mọi cuộc họp trên một trang.
- Tổ chức, vai trò, lời mời qua email, đặt lịch, tìm trong tên phiên, lời nói và biên bản (gõ có dấu hay không đều được).

Giao diện dùng được trên máy tính và điện thoại.

## Hình ảnh

Chụp với dữ liệu mẫu.

| Phòng họp và hội thoại | Chat và bỏ phiếu |
|---|---|
| ![Phòng họp và hội thoại](docs/images/02-phong-hop.webp) | ![Chat và bỏ phiếu](docs/images/03-bo-phieu.webp) |

| Biên bản | Nghe lại bản ghi |
|---|---|
| ![Biên bản](docs/images/04-bien-ban.webp) | ![Nghe lại bản ghi](docs/images/10-ghi-am.webp) |

| Tạo phiên chỉ âm thanh, nhấn để nói | Cửa sổ gọi ở góc |
|---|---|
| ![Tạo phiên chỉ âm thanh, nhấn để nói](docs/images/11-tao-phien.webp) | ![Cửa sổ gọi ở góc](docs/images/12-cua-so-goc.webp) |

| Trang chủ | Phiên họp |
|---|---|
| ![Trang chủ](docs/images/05-trang-chu.webp) | ![Phiên họp](docs/images/06-phien-hop.webp) |

| Công việc | Tổ chức |
|---|---|
| ![Công việc](docs/images/07-cong-viec.webp) | ![Tổ chức](docs/images/08-to-chuc.webp) |

### Trên điện thoại

![Ba màn hình điện thoại: phòng nhấn để nói, chat, danh sách phiên họp](docs/images/09-dien-thoai.webp)

## Công nghệ

| Phần | Dùng |
|---|---|
| Web | Next.js 14, React 18, TypeScript |
| API | FastAPI, WebSocket, kiến trúc ports and adapters |
| Phiên âm | dịch vụ faster-whisper riêng |
| Dịch và biên bản | LLM tự chạy trên Ollama, giao diện tương thích OpenAI |
| Họp | LiveKit, Attendee (bot Meet/Zoom) |
| Dữ liệu | PostgreSQL, Redis, MinIO |
| Triển khai | Docker Compose, nginx, thêm máy worker khi đang chạy |

## Ghi chú về phụ đề và ghi âm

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

Đã có test cho luồng họp, phụ đề tạm/bản cuối, dịch, tổ chức, tài liệu, presenter, hàng chờ phát biểu, ghi âm và biên bản; đã thử audio qua WebSocket thực từ worker Attendee và kiểm tra phụ đề desktop/điện thoại. Độ trễ trên audio mẫu không phải cam kết cho cuộc họp thật. Quyền Google/Zoom, cuộc họp thật nhiều người (kể cả nhấn để nói và ghi âm trên điện thoại), tài khoản ngoài và chất lượng dịch cần kiểm chứng trên môi trường sử dụng.

## Giấy phép

[PolyForm Noncommercial 1.0.0](LICENSE). Đây là mã nguồn công khai, không phải mã nguồn mở theo định nghĩa của OSI.

- **Được:** đọc, học, chạy thử, sửa và chia sẻ lại cho mục đích phi thương mại (cá nhân, học tập, nghiên cứu, tổ chức phi lợi nhuận, giáo dục, cơ quan nhà nước), kèm giấy phép và dòng `Required Notice`.
- **Không được:** dùng cho mục đích thương mại, gồm bán, cung cấp như một dịch vụ có thu phí hoặc đưa vào sản phẩm kinh doanh.

Muốn dùng cho thương mại, liên hệ tác giả qua [GitHub](https://github.com/tranvanhuy-hichan).

Thành phần của bên thứ ba giữ giấy phép riêng. [Attendee](third_party/README.md) (bot Meet/Zoom, không nằm trong repo này) theo Elastic License 2.0.

*English: source-available for reference and noncommercial use only, under PolyForm Noncommercial 1.0.0. Commercial use requires the author's permission.*
