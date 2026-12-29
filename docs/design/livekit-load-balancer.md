# Thiết kế: phòng họp LiveKit và cân bằng tải API

> Mặc định hiện chỉ chạy một bản API cho nhẹ máy. Phần nhiều bản dưới đây áp dụng khi thêm bản; cách thêm ở [Docker và mạng](../deployment.md#cân-bằng-tải).

## Mục tiêu

1. Thêm **LiveKit** (SFU cloud) làm nền tảng họp thứ ba, chọn được như Google Meet và Zoom, có đủ phụ đề, bản dịch và biên bản.
2. Chạy **nhiều bản API** sau **nginx**, chia tải theo **least connections**.
3. Trạng thái dùng chung đồng bộ qua **Redis**; một bản API dừng không làm hỏng cuộc họp của bản khác.

## Sơ đồ

```mermaid
flowchart LR
    B[Trình duyệt] -->|HTTPS + WSS| G[nginx gateway<br/>least_conn]
    G --> A1[api-1]
    G --> A2[api-2]
    A1 <-->|sự kiện, trạng thái, lease| R[(Redis)]
    A2 <--> R
    A1 & A2 --> DB[(PostgreSQL)] & S[(MinIO)]
    B <-->|WebRTC: hình, tiếng| L[LiveKit Cloud SFU]
    A1 & A2 -.->|bot ghi lời: chỉ nhận tiếng| L
    A1 & A2 -->|PCM theo người nói| W[transcription]
```

Hình và tiếng đi thẳng giữa trình duyệt và LiveKit, **không** qua nginx hay API. nginx chỉ chia tải REST và WebSocket.

## Vì sao least_conn

Mỗi người trong phòng giữ một WebSocket suốt cuộc họp. Chia vòng tròn chỉ đếm số request nên dễ dồn kết nối dài vào một bản; `least_conn` chọn bản đang có ít kết nối nhất. Không cần sticky session vì trạng thái nằm ở Redis: hai người cùng phòng có thể ở hai bản API khác nhau.

## Trạng thái chuyển sang Redis

| Trạng thái | Cổng (application) | Khóa Redis | Vòng đời |
|---|---|---|---|
| Sự kiện phòng họp | `EventBus` | kênh `meetmind:events:<topic>` | pub/sub, không lưu |
| Ai đang trực tuyến, đọc ngôn ngữ nào | `PresenceStore` | hash `meetmind:presence:<meeting>` | mỗi kết nối tự gia hạn; quá hạn thì bị bỏ qua |
| Người trình bày và vị trí | `PresenterStore` | hash `meetmind:presenter:<meeting>` | 24 giờ |
| Bản API nào đang giữ bot | `MeetingLeases` | chuỗi `meetmind:lease:<meeting>` | 30 giây, gia hạn mỗi 10 giây |

Mỗi cổng có hai adapter: `memory` (chạy một tiến trình, dùng cho test và chế độ demo) và `redis`. Có `MEETMIND_REDIS_URL` thì dùng Redis, để trống thì dùng bộ nhớ.

Dữ liệu cần giữ lâu (lời nói, biên bản, tài liệu) vẫn ở PostgreSQL và MinIO. Redis mất dữ liệu thì người dùng kết nối lại, không mất nội dung họp.

## Quyền sở hữu bot (lease)

Luồng nhận lời nói từ bot phải nằm ở đúng một bản API.

- **Bắt đầu:** bản nhận request xin lease (`SET NX`). Không xin được nghĩa là bot đã được gọi.
- **Kết thúc:** request có thể rơi vào bản khác. Bản đó phát lệnh `stop` qua Redis, bản giữ lease thực hiện.
- **Bản API chết:** lease hết hạn sau 30 giây. Bản còn sống quét định kỳ, thấy cuộc họp đang diễn ra mà không ai giữ lease thì đóng lại và soạn biên bản từ phần đã ghi.
- **Bot mồ côi:** chỉ cho rời phòng những bot Attendee mà cuộc họp của nó không còn lease. Bot mang `metadata.meetmind_meeting_id` để nhận biết.

## Phòng họp LiveKit

- Phòng có tên `meetmind-<id phiên họp>`; không có link ngoài, chỉ thành viên phiên họp vào được.
- `POST /api/meetings/{id}/video-token` kiểm tra quyền rồi cấp token ngắn hạn cho đúng một phòng. API secret không bao giờ xuống trình duyệt.
- Bot ghi lời (`LiveKitBot`) là một adapter của cổng `MeetingBot`, vào phòng ở chế độ ẩn, chỉ đăng ký track micro, đưa PCM 16 kHz tới dịch vụ phiên âm sẵn có. Mỗi người có track riêng nên tên người nói luôn đúng. Giao diện báo rõ khi đang ghi.
- Sau đó mọi thứ đi chung đường với Meet và Zoom: phụ đề, dịch, lưu, biên bản.
- Chủ trì bấm Kết thúc thì phòng bị đóng cho mọi người. Phòng trống 5 phút thì tự kết thúc.

## Cấu trúc thư mục

```text
apps/api/src/meetmind/
  domain/platforms.py                     thêm nền tảng livekit
  application/ports.py                    PresenceStore, PresenterStore, MeetingLeases, VideoRooms
  application/services/live_pipeline.py   giữ lease, nhận lệnh stop từ bản khác
  application/services/video_rooms.py     kiểm tra quyền, cấp token
  infrastructure/bus/redis.py             pub/sub
  infrastructure/state/memory.py          trạng thái trong tiến trình
  infrastructure/state/redis.py           trạng thái dùng chung
  infrastructure/meet/livekit.py          token, đóng phòng
  infrastructure/bot/livekit.py           bot ghi lời
  infrastructure/speech/whisper_stream.py phiên âm trực tiếp
  api/shared_state.py                     chọn memory hoặc redis
  api/routes/video.py                     endpoint cấp token
apps/web/src/features/livekit/            phòng video
infra/nginx/                              cấu hình cân bằng tải
```

## Khi có sự cố

| Sự cố | Điều xảy ra |
|---|---|
| Một bản API dừng | nginx bỏ qua bản đó; trình duyệt tự kết nối lại sang bản còn lại và tải phần lời nói bị lỡ |
| Bản đang giữ bot dừng | Cuộc họp được đóng và soạn biên bản từ phần đã ghi, chậm nhất khoảng một phút |
| Redis mất kết nối | Sự kiện chỉ tới người cùng bản API cho tới khi Redis trở lại; lời nói vẫn được lưu |
| LiveKit không vào được | Phiên về trạng thái "Bot không vào được", gọi lại được |

## Giới hạn

- Hai bản API chạy trên **cùng một máy**: chịu được lỗi tiến trình và cập nhật không gián đoạn, không chịu được hỏng máy.
- Phiên âm, PostgreSQL, MinIO và Redis vẫn là một bản. Phiên âm trên CPU là nút thắt khi nhiều phòng họp cùng lúc.
- Mọi bản API nhận mọi sự kiện rồi tự lọc. Đơn giản và đủ cho vài bản; hàng chục bản thì nên đăng ký theo từng phòng.
