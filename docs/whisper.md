# Phụ đề trực tiếp bằng Whisper

Luồng mặc định: **Meet/Zoom → audio từng người từ Attendee → WebSocket PCM16/16 kHz → Whisper → bản tạm/bản cuối → MeetMind → phụ đề trên vùng Zoom/tài liệu và khung transcript**.

Chữ được nhận dạng từ audio đang tích lũy khi người nói chưa dừng. Không dùng hiệu ứng chạy chữ từ một câu đã phiên âm xong. Whisper có thể sửa các từ tạm khi có thêm ngữ cảnh; không bảo đảm mỗi từ đều đúng hoặc xuất hiện ngay lập tức.

## Cách hoạt động

- Model `base` tạo bản tạm, mặc định kiểm tra audio mới mỗi 0,35 giây. Nếu một lần giải mã chưa xong, audio vẫn được nhận và gộp vào lần kế tiếp; không xếp hàng mọi bản tạm.
- Sau khoảng 0,6 giây không có giọng nói, model `small` xử lý bản cuối. Người nói liên tục được chia tối đa 12 giây mỗi câu để giới hạn bộ nhớ và thời gian xử lý.
- Cùng một câu giữ nguyên mã định danh qua các lần sửa. Chỉ bản cuối được lưu và dùng làm biên bản. Bản tạm vẫn xuất hiện khi bản dịch chưa sẵn sàng; bản dịch lỗi thời bị bỏ qua.
- Nút **CC** bật/tắt phụ đề trên vùng nội dung. Ngôn ngữ dùng chung với lựa chọn ở khung transcript. Trên điện thoại, phụ đề luôn nằm trong vùng màn hình đang xem khi mở tab tài liệu/video; chữ tự ẩn sau 8 giây không cập nhật.
- Phụ đề thuộc giao diện MeetMind. Cửa sổ Google Meet/Zoom mở riêng và chế độ toàn màn hình của ứng dụng bên ngoài không nhận được lớp phụ đề này.

## Chạy

```bash
make up
```

Lệnh này dựng dịch vụ Whisper, tạo token riêng và áp dụng patch vào bản Attendee đã ghim. Lần đầu tải hai model `base` và `small`. Không cần tài khoản OpenAI hoặc Deepgram; tên `openai` còn trong cấu hình Attendee để hỗ trợ đường HTTP theo đoạn khi cần.

Nếu Whisper chạy trực tiếp trên máy:

```bash
make whisper-local
# Terminal khác:
make attendee
make use-attendee
make ollama start
```

Không chạy `make whisper-local` cùng `make whisper-start`/`make up`, vì cùng dùng cổng 8178. Nếu cần tạo môi trường Python từ đầu:

```bash
make install
```

Cấu hình bot trong `infra/config/api/runtime.yaml` hoặc `infra/config/api/local.yaml`:

```yaml
bot:
  adapter: ${BOT_ADAPTER:-attendee}
  base_url: ${ATTENDEE_URL:-http://localhost:8010}
  api_key: ${ATTENDEE_API_KEY:-}
  transcript_source: whisper
  whisper_health_url: ${WHISPER_HEALTH_URL:-http://localhost:8178/health}
  whisper_api_key: ${WHISPER_API_KEY:-}
  whisper_ws_base_url: ${WHISPER_WS_BASE_URL:-ws://host.docker.internal:8178}
  # whisper_language: vi  # bỏ trống: chọn trong WHISPER_LANGUAGES; vi: cố định tiếng Việt
```

Giữ các phần `llm`, `storage`, `translator` hiện có. `whisper_ws_base_url` là địa chỉ nhìn từ **container Attendee**. `whisper_health_url` là địa chỉ nhìn từ backend. Token chung được `make whisper-setup` tạo và đồng bộ vào `infra/config/env/main/main.env`, `infra/config/env/api/api.env`; từng socket audio dùng token riêng cho phiên, không đưa token chung vào URL.

Attendee được patch để gửi tên người nói, nhận WebSocket nội bộ `ws://` chỉ với localhost/127.0.0.1/host.docker.internal DNS nội bộ transcription hoặc IP trong mạng riêng ([worker phiên âm](workers.md)), giữ audio đầu khi đang kết nối và không chạy đồng thời phiên âm HTTP theo đoạn khi đã bật raw streaming. Các địa chỉ khác vẫn cần `wss://`.

## Tinh chỉnh

| Biến Whisper | Mặc định | Ý nghĩa |
|---|---|---|
| `WHISPER_REALTIME_MODEL` | `base` | Model tạo chữ tạm |
| `WHISPER_MODEL` | `small` | Model sửa bản cuối và phiên âm file |
| `WHISPER_DEVICE` | `cpu` | Thiết bị khi chạy trực tiếp |
| `WHISPER_COMPUTE_TYPE` | `int8` | Cách tính khi chạy trực tiếp |
| `WHISPER_LANGUAGES` | `vi,en` | Ngôn ngữ có thể được nói, tiếng chính đứng đầu. Để trống thì Whisper tự đoán trong mọi ngôn ngữ và dễ nhận nhầm khi ồn |
| `WHISPER_PARTIAL_INTERVAL` | `0.35` | Thời gian tối thiểu giữa các lần giải mã tạm |
| `WHISPER_SILENCE_SECONDS` | `0.6` | Khoảng im lặng để chốt câu |

Chạy trực tiếp: đặt các biến trong `infra/config/env/transcription/transcription.env`, rồi khởi động lại Whisper. Docker: đặt trong `infra/config/env/main/main.env`, tạo lại service Whisper; compose hiện dùng CPU/int8. Model lưu trong cache Hugging Face khi chạy trực tiếp, volume model do `compose.yaml` khai báo khi chạy Docker. Có thể dùng đường dẫn model CTranslate2 đã có; file `.pt` của `openai-whisper` không dùng trực tiếp được.

CPU được giữ làm mặc định để dành GPU 4 GB cho Ollama. Model chạy tuần tự; nhiều người nói đồng thời hoặc nhiều cuộc họp sẽ tăng độ trễ. Số phiên, người nói, audio mỗi câu, hàng đợi câu cuối và lịch sử sự kiện đều có giới hạn; nếu quá tải sẽ báo lỗi thay vì âm thầm bỏ câu cuối.

`bot.whisper_streaming: false` dùng lại đường HTTP theo đoạn trước đây. Khi đó `WHISPER_CHUNK_SECONDS` và giới hạn silence của worker mới có tác dụng. `asr.adapter: faster_whisper` là fallback file sau họp riêng; không cần bật cho realtime. Adapter Attendee hiện chưa tải recording về để dùng fallback đó.

## Kiểm tra

```bash
curl http://localhost:8178/health
make attendee-whisper-check
make test
make typecheck build-web
```

`make attendee-whisper-check` gửi một giây PCM qua WebSocket thật từ worker và xác nhận server nhận đủ audio. Các test kiểm tra bản tạm trước khi hết câu, sửa cùng mã câu, bản cuối, xác thực socket, audio đến trong lúc model bận và đóng phiên.

Đã thử audio giọng nói tiếng Anh qua đúng `BotController`/WebSocket client của worker (48 kHz → 16 kHz), giữ tên người nói và có bản tạm trước khi audio kết thúc. Bài thử trên CPU/int8: chữ đầu khoảng 0,85 giây, cập nhật khoảng 0,7–0,9 giây/lần; đây là số đo trên audio mẫu, chưa gồm độ trễ lấy audio từ một cuộc họp thật hoặc dịch bằng Qwen. Giao diện desktop/điện thoại, CC và chữ tạm trong cả hai vùng hiển thị đã được kiểm tra bằng trình duyệt. Chưa kiểm chứng đầu cuối trong cuộc họp Meet/Zoom thật.
