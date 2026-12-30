from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


# Tài liệu tải lên trong phiên họp.
@dataclass
class Document:
    id: str                               # mã riêng
    meeting_id: str                       # thuộc phiên họp nào
    uploader_id: str                      # người tải lên
    name: str                             # tên file
    mime: str                             # loại file, ví dụ application/pdf
    size: int                             # dung lượng, byte
    original_key: str                     # vị trí file gốc trong kho lưu
    pdf_key: str                          # vị trí bản PDF để xem trên web
    page_count: int                       # số trang
    allow_download: bool = False          # người dự có được tải file gốc không
    order_idx: int = 0                    # thứ tự trong danh sách
    created_at: datetime | None = None    # lúc tải lên


# Kết quả đổi file sang PDF, chỉ dùng tạm.
@dataclass
class ProcessedDocument:
    pdf: bytes         # nội dung file PDF
    page_count: int    # số trang đếm được
