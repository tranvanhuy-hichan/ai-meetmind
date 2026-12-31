# Kiến trúc hiện tại

Repo dùng monorepo với ba thành phần triển khai độc lập: API nghiệp vụ, web và phiên âm. Phần xử lý ASR nằm trong package riêng để API không cần cài model/runtime Whisper khi chỉ sử dụng dịch vụ từ xa.

```mermaid
flowchart LR
    Web[apps/web] <-->|REST + WebSocket| LB[nginx: least_conn]
    LB <--> API[apps/api: api-1]
    API <-->|sự kiện, presence, lease| Redis[(Redis)]
    Web <-->|WebRTC| SFU[LiveKit Cloud]
    API <-->|nghe micro, cấp vé vào phòng| SFU
    API --> DB[(PostgreSQL)]
    API --> Store[(MinIO)]
    API --> LLM[Ollama / LLM API]
    API -->|join / leave / status| Bot[Attendee]
    Bot -->|PCM theo người nói| ASR[apps/transcription]
    API <-->|phiên audio + bản tạm / bản cuối| ASR
    ASR --> Speech[packages/speech]
```

## Python API

Code chia theo tính năng trước, rồi theo tầng, theo kiểu FastAPI thông thường.

| Thư mục | Chứa gì | Được phụ thuộc vào |
|---|---|---|
| `meetmind.modules.<tính năng>` | một tính năng: `router`, `service`, `repository`, `model`, `schema`, `ports` | `common`, `integrations` (chỉ router), module khác |
| `meetmind.common` | lỗi, ngày giờ, chữ, email, phần dùng chung của repository | thư viện |
| `meetmind.integrations` | nói chuyện với bên ngoài: bot, LLM, LiveKit, Zoom, Google, MinIO, Redis, export, email | `common`, `modules` |
| `meetmind.app` | khởi động, lắp ghép, xác thực, cấu hình, database | tất cả |

Module: `auth`, `organization`, `meeting`, `room` (ai đang trong phòng, giơ tay, trình bày, socket), `video_room` (Meet, Zoom, LiveKit), `live` (bot, phiên âm, dịch, máy worker), `recording`, `minutes`, `question`, `document`, `chat`, `poll`, `task`, `guest`, `reminder`.

Trong mỗi module, tầng nào cũng là một thư mục:

| Thư mục | Vai trò |
|---|---|
| `models` | class SQLAlchemy, mỗi bảng một class, dùng chung cho mọi tầng |
| `schemas` | dữ liệu vào (Pydantic) và hàm `*_view` dựng dữ liệu trả ra |
| `repositories` | câu truy vấn database (CRUD) |
| `services` | quy tắc nghiệp vụ |
| `routers` | API (`APIRouter`), giữ vai trò controller |
| `ports` | interface cho dịch vụ bên ngoài, chỉ khi cần |

Luồng gọi: `router` → `service` → `repository` → `model`. Tên file là tên việc (`poll/services/poll.py`, `meeting/services/access.py`). Test trong `tests/architecture` kiểm cách đặt file và chặn import sai tầng.

`AccessService` trả lời ai được làm gì trong một phiên họp. Thành viên tổ chức thấy phiên **đang diễn ra** của tổ chức và tự vào không cần mã (`POST /api/meetings/{id}/join`), trừ phiên `invite_only`. API mặc định `invite_only = true`, phiên tạo trước khi có lựa chọn này cũng vậy; web gửi lựa chọn của người tạo.

`MeetingDirectory` trả mọi danh sách phiên họp: phân trang ở server, đếm theo trạng thái, tìm trong tên phiên, tên tổ chức, lời nói và biên bản. Tìm kiếm không phân biệt dấu nhờ các cột `search_text` lưu sẵn chữ đã bỏ dấu (`meetmind.common.text.fold`). Người chưa tham gia chỉ tìm được theo tên phiên và tổ chức. Phòng LiveKit có người bên trong được tính là đang diễn ra, kể cả khi chưa bấm ghi.

Mỗi lần lưu biên bản, `MinutesService` ghép từng công việc với bản ghi trong bảng `tasks` (theo id, rồi theo nội dung), nên sửa hay tạo lại biên bản không làm mất trạng thái đã xong. Biên bản cũ được chuyển một lần khi API khởi động.

`ReminderService` chạy trong mọi bản API: email trước giờ họp 15 phút và một ngày trước hạn công việc (8 giờ đến 20 giờ, giờ Việt Nam). Mỗi việc được "nhận" trong database trước khi gửi nên không gửi trùng. Email chỉ đi thật khi đặt `EMAIL_ADAPTER=smtp`, `SMTP_USERNAME`, `SMTP_PASSWORD` trong `infra/config/env/main/main.env`; mặc định `console` không gửi đi đâu.

Socket phòng họp nhận token qua subprotocol (`meetmind`, token), không qua địa chỉ, để token không nằm trong log.

`meetmind.app.container` là composition root: lựa chọn adapter từ cấu hình và gắn vào các use case. Service không import FastAPI, SQLAlchemy, HTTP client hoặc adapter. Model là class SQLAlchemy. Dịch vụ bên ngoài (bot, lưu file, AI, email, trạng thái dùng chung) đứng sau interface trong `ports` vì có nhiều cách cài đặt. Database thì không: mỗi module có repository riêng và service gọi thẳng class đó, chỉ nhận những cái nó dùng.

Prompt nằm trong package API để wheel và Docker image có cùng tài nguyên, không phụ thuộc thư mục làm việc. Config triển khai nằm ngoài package trong `config/`, được truyền qua biến môi trường và mount chỉ đọc.

## Speech và phiên âm

`meetmind_speech.engine.FasterWhisperEngine` chỉ trả `RecognitionSpan` gồm timestamp, text và ngôn ngữ. Không biết meeting, database hay FastAPI. Adapter ASR tùy chọn của API chuyển span thành domain `Segment` khi xử lý recording.

`meetmind_transcription` quản lý phiên audio, tên người nói, bản tạm, bản cuối, coalescing, giới hạn hàng đợi và TTL. Giao thức JSON được chuyển thành domain `Segment` tại adapter Attendee của API. Phiên âm không import package nghiệp vụ `meetmind`.

Bản tạm giữ cùng mã câu qua các lần sửa; chỉ bản cuối vào database và biên bản. Token audio được cấp theo phiên. Khi đóng cuộc họp, API đợi audio cuối được xử lý trước khi tạo biên bản.

## Web

Next.js `app/` chứa route và ghép các feature. `features/meetings` sở hữu phòng họp, transcript, subtitle overlay và hook socket. `features/livekit` sở hữu phòng họp LiveKit (phòng chờ, lưới video, nút micro/camera/màn hình) và chỉ được tải khi phiên dùng LiveKit. `features/documents` sở hữu viewer và document state. UI/layout chung không chứa logic nghiệp vụ của feature.

`lib/api.ts`, `lib/types.ts`, auth và format vẫn là hợp đồng chung của client. Khi thêm tính năng lớn, mở rộng trong feature tương ứng thay vì dồn vào thư mục components toàn cục. Style riêng của phụ đề nằm cùng feature; stylesheet cũ còn chứa các quy tắc dùng chung và layout hiện tại.

## Các ràng buộc vận hành

- API đứng sau nginx, mặc định chạy một bản và có thể thêm bản; trạng thái chung nằm trong Redis; xem [thiết kế](design/livekit-load-balancer.md). Khi không đặt `MEETMIND_REDIS_URL`, trạng thái nằm trong bộ nhớ và chỉ được chạy một process.
- Với một bản API, khi process hỏng hoặc đang thay thì API ngừng vài giây tới khi khởi động lại.
- Database vẫn dùng cơ chế tạo/bổ sung bảng hiện có. Việc sắp xếp repo không thay schema hoặc chuyển dữ liệu sang database mới.
- Attendee là upstream riêng. Các patch được quản lý bằng script idempotent, có kiểm tra vị trí mã nguồn trước khi sửa; không chỉnh vendor làm nguồn chân lý.
- Chưa kiểm chứng cuộc họp Meet/Zoom đầu cuối trong đợt refactor; test giao thức audio và luồng ứng dụng không thay cho kiểm thử provider thật.
