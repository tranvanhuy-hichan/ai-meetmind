# Kiến trúc hiện tại

Repo dùng monorepo với ba thành phần triển khai độc lập: API nghiệp vụ, web và phiên âm. Phần xử lý ASR nằm trong package riêng để API không cần cài model/runtime Whisper khi chỉ sử dụng dịch vụ từ xa.

```mermaid
flowchart LR
    Web[apps/web] <-->|REST + WebSocket| API[apps/api]
    API --> DB[(PostgreSQL)]
    API --> Store[(MinIO)]
    API --> LLM[Ollama / LLM API]
    API -->|join / leave / status| Bot[Attendee]
    Bot -->|PCM theo người nói| ASR[services/transcription]
    API <-->|phiên audio + bản tạm / bản cuối| ASR
    ASR --> Speech[packages/speech]
```

## Python API

| Lớp | Trách nhiệm | Được phụ thuộc vào |
|---|---|---|
| `meetmind.domain` | dataclass, lỗi nghiệp vụ, ngôn ngữ, nhận diện nền tảng | thư viện chuẩn |
| `meetmind.application` | use case/services và các interface ports | domain |
| `meetmind.infrastructure` | SQL, Attendee, LLM, MinIO, export, email | application, domain, thư viện tích hợp |
| `meetmind.api` | HTTP, socket, xác thực request, wiring và lifecycle | các lớp trên |

`meetmind.api.container` là composition root: lựa chọn adapter từ cấu hình và gắn vào các use case. Domain không import FastAPI, SQLAlchemy, HTTP client hoặc adapter. Test kiến trúc chặn các phụ thuộc đi ngược hướng này.

Prompt nằm trong package API để wheel và Docker image có cùng tài nguyên, không phụ thuộc thư mục làm việc. Config triển khai nằm ngoài package trong `config/`, được truyền qua biến môi trường và mount chỉ đọc.

## Speech và phiên âm

`meetmind_speech.engine.FasterWhisperEngine` chỉ trả `RecognitionSpan` gồm timestamp, text và ngôn ngữ. Không biết meeting, database hay FastAPI. Adapter ASR tùy chọn của API chuyển span thành domain `Segment` khi xử lý recording.

`meetmind_transcription` quản lý phiên audio, tên người nói, bản tạm, bản cuối, coalescing, giới hạn hàng đợi và TTL. Giao thức JSON được chuyển thành domain `Segment` tại adapter Attendee của API. Phiên âm không import package nghiệp vụ `meetmind`.

Bản tạm giữ cùng mã câu qua các lần sửa; chỉ bản cuối vào database và biên bản. Token audio được cấp theo phiên. Khi đóng cuộc họp, API đợi audio cuối được xử lý trước khi tạo biên bản.

## Web

Next.js `app/` chứa route và ghép các feature. `features/meetings` sở hữu phòng họp, transcript, subtitle overlay và hook socket. `features/documents` sở hữu viewer và document state. UI/layout chung không chứa logic nghiệp vụ của feature.

`lib/api.ts`, `lib/types.ts`, auth và format vẫn là hợp đồng chung của client. Khi thêm tính năng lớn, mở rộng trong feature tương ứng thay vì dồn vào thư mục components toàn cục. Style riêng của phụ đề nằm cùng feature; stylesheet cũ còn chứa các quy tắc dùng chung và layout hiện tại.

## Các ràng buộc vận hành

- API hiện chạy một process vì event bus/presence nằm trong bộ nhớ; chưa scale nhiều API worker khi chưa bổ sung bus/trạng thái dùng chung.
- Database vẫn dùng cơ chế tạo/bổ sung bảng hiện có. Việc sắp xếp repo không thay schema hoặc chuyển dữ liệu sang database mới.
- Attendee là upstream riêng. Các patch được quản lý bằng script idempotent, có kiểm tra vị trí mã nguồn trước khi sửa; không chỉnh vendor làm nguồn chân lý.
- Chưa kiểm chứng cuộc họp Meet/Zoom đầu cuối trong đợt refactor; test giao thức audio và luồng ứng dụng không thay cho kiểm thử provider thật.
