# Thiết kế 5 tính năng: nghe lại, hỏi đáp, cửa sổ nổi, khách, họp cùng phòng

Trạng thái: **đã làm cả năm**, ngày 30/12/2026. Còn phải thử trên máy thật: cửa sổ nổi tự bật khi đổi tab, điện thoại, và chế độ cùng phòng với nhiều micro.

| Đợt | Tính năng | Công sức | Phụ thuộc |
|---|---|---|---|
| 1 | Bấm vào câu để nghe lại | Nhỏ đến vừa | không |
| 2 | Hỏi đáp về cuộc họp | Vừa | dùng lại nút nghe của đợt 1 |
| 3 | Cửa sổ nổi | Nhỏ đến vừa | không |
| 4 | Mã QR cho khách | Vừa | không |
| 5 | Họp cùng phòng: chỉ nghe micro to nhất | Vừa, rủi ro cao | cần thử trên điện thoại thật |

## 1. Bấm vào câu để nghe lại

**Người dùng thấy:** ở biên bản, dòng "Lan nói lúc 12:30" có nút nghe. Bấm là nghe đúng đoạn đó ngay tại chỗ, không chuyển thẻ. Câu không nằm trong lúc ghi âm thì không có nút.

**Vướng mắc:** `start_ms` của một câu tính từ mẩu tiếng đầu tiên của phiên phiên âm (`base_ts` trong `services/transcription/.../realtime.py`), không tính từ lúc bấm ghi âm. Hai mốc này hiện không đổi qua lại được.

**Cách làm:**
- Dịch vụ phiên âm trả thêm `spoken_at_ms = base_ts + start_ms` (giờ thật).
- Thêm trường `spoken_at_ms` vào `Segment` và một cột trong database.
- Vị trí trong bản ghi = `spoken_at_ms - recording.started_at`. Lùi 1 giây cho đỡ mất đầu câu.

**Giới hạn:** chỉ áp dụng cho cuộc họp sau khi cập nhật, và chỉ phòng LiveKit có ghi âm.

## 2. Hỏi đáp về cuộc họp

**Người dùng thấy:** thẻ "Hỏi đáp" cạnh Hội thoại. Gõ câu hỏi, nhận câu trả lời kèm các câu đã nói (người nói, giờ, nút nghe). Không tìm thấy thì trả lời "Không thấy trong cuộc họp này". Câu hỏi của ai người đó thấy, bản đầu chưa lưu lại.

**Cách làm:**
- `application/services/questions.py`, `POST /api/meetings/{id}/questions`, prompt `answer.v1.md`. Quyền: `AccessService.member`.
- Bản ghi lời ngắn (đến 5000 ký tự) thì đưa cả vào model. Dài hơn thì tìm đoạn liên quan bằng embedding đa ngôn ngữ chạy trên Ollama (đề xuất `bge-m3`, tải thêm khoảng 1,2 GB). Lấy 10 câu gần nghĩa nhất kèm câu trước và sau.
- Lưu vector vào một bảng riêng, so sánh trong Python. Một cuộc họp chỉ có vài nghìn câu nên chưa cần pgvector.
- Gắn nhãn câu (L1, L2…) như khi tạo biên bản, và bỏ mọi nhãn model tự bịa. Câu trả lời không còn dẫn chứng nào thì coi là không tìm thấy. Một lượt gọi model thứ hai (`answer_check.v1.md`) kiểm câu trả lời có nằm trong các câu dẫn hay không.

**Vì sao không tìm theo từ khóa:** "chốt giá bao nhiêu" sẽ trượt câu "mình lấy 20 triệu nhé", và trượt cả những câu nói bằng tiếng Anh.

**Đã đo:** trả lời dưới 1 giây trên cuộc họp ngắn. Thử với `qwen2.5:3b` đúng 8/9 câu; câu sai là trả lời "không thấy" dù có.

**Để sau:** hỏi trên nhiều cuộc họp của một tổ chức.

## 3. Cửa sổ nổi

**Người dùng thấy:** nút "Cửa sổ nổi" trên thanh điều khiển. Cửa sổ nằm trên mọi ứng dụng, gồm người đang nói hoặc màn hình đang chia sẻ, nút micro, camera, rời phòng.

**Cách làm:**
- Document Picture-in-Picture, dựng lại `MiniCall` trong cửa sổ đó bằng React portal và chép CSS sang.
- Đăng ký `mediaSession` `enterpictureinpicture` để Chrome tự bật khi đổi tab.

**Giới hạn:** Chrome và Edge trên máy tính. Tài liệu của Chrome chỉ mô tả tự bật khi đổi tab, không nói về chuyển sang ứng dụng khác. Trình duyệt không hỗ trợ thì ẩn nút.

## 4. Mã QR cho khách không cần tài khoản

**Người dùng thấy:** chủ trì bật "Cho khách vào" và chiếu mã QR. Khách quét, gõ tên, chờ chủ trì đồng ý, rồi vào.

**Cách làm:**
- Mã trong QR là chuỗi ngẫu nhiên riêng của cuộc họp, tắt được, hết hiệu lực khi họp xong. Không dùng `invite_code` hiện có.
- Khách là một user đánh dấu `is_guest` với email giả, vai trò `guest`.
- Token của khách chỉ dùng được cho đúng một cuộc họp. Kiểm tra ở chỗ xác thực chung, mặc định từ chối, chỉ mở các đường cần thiết.
- Khách được: nghe nói, phụ đề, chat, bỏ phiếu, giơ tay, xem tài liệu đang trình bày. Khách không được: xem biên bản, bản ghi, danh sách phiên, tổ chức.
- Giới hạn số khách và số lần thử, vì domain mở ra Internet.

## 5. Họp cùng phòng: chỉ nghe micro to nhất

**Người dùng thấy:** khi tạo phiên có thêm lựa chọn "Cùng một phòng". Một người nói thì chỉ có một dòng phụ đề, đúng tên.

**Cách làm:**
- Trong `LiveKitBot`, so độ to của các micro trong khoảng nửa giây. Micro nhỏ hơn hẳn micro to nhất thì gửi khoảng lặng cho phiên âm và bản ghi.
- Ở chế độ này, web tắt `autoGainControl`. Nếu để bật, điện thoại tự khuếch đại tiếng vọng từ xa và phép so độ to mất ý nghĩa.

**Rủi ro:** micro mỗi máy nhạy khác nhau, và hai người nói cùng lúc thì người nói nhỏ bị mất. Ngưỡng hiện tại (micro nhỏ hơn một nửa micro to nhất trong 0,5 giây thì bị bỏ) chưa được thử với máy thật. "Nhấn để nói" đã giải quyết được một phần.

## Kiểm thử chung

- Đơn vị: đổi mốc thời gian (1), lọc nhãn bịa (2), quyền của khách (4), bộ chọn micro với tiếng giả lập (5).
- Thật: 1, 3 và 5 phải thử trên máy thật. Trình duyệt giả lập không đủ.
