# Docker và triển khai

## Các image

| Image | Dockerfile | Nội dung runtime |
|---|---|---|
| `meetmind/api:local` | `infra/docker/api.Dockerfile` | API + dependencies khóa trong uv.lock + LibreOffice |
| `meetmind/web:local` | `infra/docker/web.Dockerfile` | Next.js standalone + static/public; không mang source hoặc dev node_modules |
| `meetmind/transcription:local` | `infra/docker/transcription.Dockerfile` | service phiên âm + speech engine; không cài API nghiệp vụ |
| `nginxinc/nginx-unprivileged` | có sẵn | `gateway`: cân bằng tải trước API, cấu hình ở `infra/nginx` |
| `redis` | có sẵn | trạng thái chung của các bản API, không ghi xuống đĩa |
| `meetmind/attendee:local` | Dockerfile upstream đã ghim | một image chung cho ba process Attendee |

Python image dùng wheel không editable và venv cùng đường dẫn `/app/.venv` ở build/runtime để giữ đúng shebang. Build context ở root; `.dockerignore` loại secrets, vendor checkout, dữ liệu, venv và node_modules. Runtime dùng user không đặc quyền, healthcheck, graceful stop và log rotation. Web/phiên âm dùng root filesystem chỉ đọc với tmpfs riêng.

## Hai chế độ mạng

`compose.yaml` là cấu hình bridge chuẩn: API gọi `transcription` và `attendee` bằng DNS trên network `meetmind-runtime`. Attendee giữ database/Redis trong network riêng, và nối API/worker/scheduler vào runtime network để truyền audio. Network runtime là external network dùng chung giữa hai project, được `make network` tạo và không bị `compose down` của một project xóa. Các lệnh Make chạy dịch vụ đều bảo đảm network đã tồn tại.

```bash
make check DEPLOY_MODE=bridge
make up DEPLOY_MODE=bridge
```

Bridge mode cần `DATABASE_URL` hoặc `DOCKER_DATABASE_URL` là địa chỉ Postgres mà container truy cập được; tương tự với `DOCKER_MINIO_ENDPOINT`/`MINIO_ENDPOINT` và `LLM_BASE_URL`. Một dịch vụ chỉ bind `127.0.0.1` trên host không tự truy cập được qua host gateway.

Máy hiện tại dùng các dịch vụ host đã cài sẵn nên Make mặc định `DEPLOY_MODE=host`:

```bash
make up
# Tương đương:
docker compose --env-file infra/config/env/main/main.env -f compose.yaml -f infra/compose/host.yaml --profile ai config -q
```

Overlay host chỉ đưa gateway, API (và tunnel nếu bật) lên host network: gateway ở cổng 8000, `api-1` ở `127.0.0.1:8001`, Redis ở `127.0.0.1:6380`. Web và transcription vẫn chạy bridge. Transcription publish cổng 8178 trên host để worker ở project Attendee truy cập bằng `host.docker.internal`; token bắt buộc cho phiên âm và từng audio socket.

## Cấu hình và profile

- `infra/config/api/docker.yaml`: template container, không chứa secret.
- `infra/config/api/runtime.yaml`: bản override local được tạo khi setup và mount `/config/api.yaml:ro`.
- `infra/config/api/local.yaml`: chạy API trực tiếp; `infra/config/api/example.yaml`: các adapter tùy chọn.
- `infra/config/env/main/main.env`: giá trị Compose/chung. `infra/config/env/*/*.env`: override cho process chạy trực tiếp, không đi vào image.
- Profile `ai`: dịch vụ transcription. Profile `tunnel`: cloudflared. `make up` tự bật tunnel khi đã có `CLOUDFLARE_TUNNEL_TOKEN`; có thể dùng riêng `make tunnel-start`, `make tunnel-stop`, `make tunnel-logs`. `make start` chỉ chạy API/web; `make whisper-start` bật AI.
- `PUBLIC_API_BASE`: địa chỉ **trình duyệt** gọi API, gắn lúc build web. `MEETMIND_APP_URL`, `PUBLIC_API_URL` và CORS phải khớp hostname thực tế.

Để source reload trong Docker: `make dev` (hoặc `make dev DEPLOY_MODE=bridge`). Overlay nằm ở `infra/compose/dev.yaml`, không làm thay đổi image runtime mặc định.

## Dữ liệu và quyền

Project Compose mặc định vẫn là `ai-meeting`. Volume API và cache model giữ tên `ai-meeting_backend-data`, `ai-meeting_whisper-models`; có thể chọn tên khác qua `API_DATA_VOLUME`, `WHISPER_MODELS_VOLUME`. Project/volume Postgres và Redis của Attendee vẫn là `meetmind-attendee_*`.

`make start`/`make whisper-start` chạy một container init ngắn để sửa owner volume từ phiên bản root trước đây sang APP_UID/APP_GID (mặc định 1000). Các volume được khai báo external vì do bước init này tạo/quản lý, nên Compose không cảnh báo volume tạo từ ngoài. Đây chỉ là sửa owner trong named volume, không xóa nội dung hoặc mount thư mục host. Các container ứng dụng vẫn chạy không đặc quyền. Không dùng `down -v` trong các lệnh thông thường.

Postgres, MinIO và Ollama là dịch vụ ngoài stack ứng dụng; refactor này không dựng database mới, di chuyển database hay reset bucket. `.local/api` dành cho chạy trực tiếp, không phải named volume Docker.

## Vận hành

```bash
make check
make logs
make ps
make status
make restart   # như make roll
make roll      # thay API đang chạy, gián đoạn vài giây
make down
```

Đổi biến môi trường thì cần tạo lại container; `make restart` thực hiện việc đó cho API. Cấu hình tunnel hiện tại trên máy trỏ về `localhost:8000` nên dùng host overlay; bridge mode cần sửa origin tunnel thành địa chỉ mà container tunnel thấy, chẳng hạn `http://gateway:8000`.

## Cân bằng tải

Mặc định chỉ chạy **một bản API** (`api-1`) cho nhẹ máy. `gateway` (nginx) vẫn đứng trước và chia theo `least_conn` khi có thêm bản. Kiểm tra nhanh: `curl localhost:8000/api/health`, `shared_state` phải là `true`; khi có nhiều bản, trường `node` đổi giữa các lần gọi.

`make roll` thay API: với một bản, API ngừng vài giây rồi WebSocket tự nối lại; có từ hai bản thì thay lần lượt, không gián đoạn. Cuộc họp mà bản bị thay đang nghe sẽ được đóng và soạn biên bản từ phần đã ghi, nên tránh chạy `make roll` khi có người đang họp.

Thêm máy khác để chia tải, tự nhận không cần khởi động lại: xem [thêm máy worker](workers.md).

Thêm một bản API ngay trên máy này (ví dụ `api-2`, cổng 8002): thêm service trong `compose.yaml` và `infra/compose/host.yaml`, thêm dòng `server` trong `infra/nginx/*/upstream.conf`, thêm tên vào `API_SERVICES` ở `infra/scripts/runtime.py` và vào lệnh `roll` ở `infra/make/runtime.mk`.
