# Thêm máy worker

Worker là máy khác nhận bớt việc của **máy chính** (máy chạy nginx, database và API đầu tiên). Bật worker lên là máy chính tự nhận, không cần khởi động lại gì. Tắt đi thì tự bị bỏ ra.

| | Worker API | Worker phiên âm |
|---|---|---|
| Thêm khi | Nhiều người cùng mở web, vào phòng | Nhiều phiên họp cùng ghi, hoặc có máy GPU |
| Ai chia việc | nginx, theo máy đang ít kết nối nhất | API, theo máy đang ít phiên họp nhất |
| Env | `infra/config/env/worker-api/worker-api.env` | `infra/config/env/worker-transcription/worker-transcription.env` |
| Bí mật cần có | Gần như cả `infra/config/env/main/main.env` của máy chính | Chỉ `WHISPER_API_KEY` |

Hai máy phải chung **mạng riêng** (LAN hoặc VPN như Tailscale, WireGuard). Âm thanh, database và Redis đi giữa hai máy không mã hóa, nên mạng không tin cậy thì dùng VPN. Đặt IP cố định cho cả hai máy. Mọi máy phải cùng phiên bản code.

## Worker phiên âm

Trên máy worker, cần Docker và bản sao của repo:

```bash
cp infra/config/env/worker-transcription/worker-transcription.env.example infra/config/env/worker-transcription/worker-transcription.env
# điền SERVER_URL, WORKER_IP, WORKER_NAME, WHISPER_API_KEY
make worker-transcription          # CPU
make worker-transcription GPU=1    # NVIDIA, cần driver và NVIDIA Container Toolkit
```

Tường lửa của máy worker phải cho máy chính vào cổng 8178. Dòng log cuối cho biết kết quả: đã kết nối, sai khóa, hay máy chính không kết nối ngược lại được.

Phiên họp mới vào worker rảnh nhất. Khi không có worker, hoặc worker đều đầy, máy chính tự phiên âm như trước. Một phiên họp ở nguyên trên máy đã nhận nó: **worker tắt giữa buổi thì phiên âm của buổi đó dừng**, chủ trì phải gọi lại.

## Worker API

Trên **máy chính**, thêm vào `infra/config/env/main/main.env` rồi mở các dịch vụ cho đúng dải mạng đó:

```bash
SERVER_IP=192.168.1.10
WORKER_NETWORK=192.168.1.0/24
```

```bash
make attendee-start    # để Attendee nhận địa chỉ mới
make worker-access     # đóng lại: make worker-access-stop
```

Lệnh này mở PostgreSQL (5432), Redis (6380), Attendee (8010) và Ollama (11434) trên `SERVER_IP`. MinIO (9000) và phiên âm (8178) đã nghe sẵn trên mọi địa chỉ. **Không mở các cổng này ra internet.** `make worker-access` chỉ dùng ở `DEPLOY_MODE=host`.

Trên **máy worker**:

```bash
cp infra/config/env/worker-api/worker-api.env.example infra/config/env/worker-api/worker-api.env    # điền theo ghi chú trong file
make worker-api
```

Tường lửa của máy worker phải cho máy chính vào cổng 8001. Worker tắt đột ngột thì người đang nối vào nó tự nối lại sang máy khác. Phiên họp mà nó đang ghi được đóng và soạn biên bản từ phần đã có.

## Xem worker đang kết nối

```bash
make workers    # trên máy chính
```

## Cách hoạt động

- Worker báo danh mỗi 10 giây; quá 30 giây không thấy thì bị quên. Worker API ghi thẳng vào Redis. Worker phiên âm gọi `POST /api/workers/transcription` nên không cần mật khẩu Redis.
- `api-1` kiểm tra worker API có trả lời thật không, rồi ghi danh sách cho nginx. nginx nạp lại khi danh sách đổi và không ngắt kết nối đang mở.
- Chỉ nhận địa chỉ IPv4 trong mạng riêng.

## Giới hạn

- Hệ thống nhận máy **đã bật**, không tự bật thêm máy khi tải tăng.
- Database, Redis và nginx vẫn chỉ có một, trên máy chính.

## Số đo

Đo ngày 29/12/2026 trên một laptop 16 luồng, máy tạo tải nằm chung. Mỗi người giữ một WebSocket và tải lại danh sách mỗi 15 giây, mỗi phòng 25 người có một tin nhắn mỗi 2 giây; chưa có phụ đề và bản dịch.

| Số người | 1 bản API: danh sách chậm nhất (p95) | 2 bản API |
|---|---|---|
| 400 | 0,07 giây | 0,08 giây |
| 800 | 0,25 giây | 0,12 giây |
| 1.200 | 4,8 giây | 0,06 giây |

Phiên âm 8 giây tiếng nói bằng model `small`: 2,3 giây trên CPU, 0,35 giây trên RTX 3050 Laptop.
