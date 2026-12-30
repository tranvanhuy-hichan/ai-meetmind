from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# Tài liệu tải lên trong phiên họp.
class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # thuộc phiên họp nào
    uploader_id: Mapped[str] = mapped_column(ForeignKey("users.id"))                                  # người tải lên
    name: Mapped[str] = mapped_column(String(255))                                                    # tên file
    mime: Mapped[str] = mapped_column(String(120))                                                    # loại file, ví dụ application/pdf
    size: Mapped[int] = mapped_column(Integer)                                                        # dung lượng, byte
    original_key: Mapped[str] = mapped_column(String(500))                                            # vị trí file gốc trong kho lưu
    pdf_key: Mapped[str] = mapped_column(String(500))                                                 # vị trí bản PDF để xem trên web
    page_count: Mapped[int] = mapped_column(Integer)                                                  # số trang
    allow_download: Mapped[bool] = mapped_column(Boolean, default=False)                              # người dự có được tải file gốc không
    order_idx: Mapped[int] = mapped_column(Integer, default=0)                                        # thứ tự trong danh sách
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc tải lên


# Kết quả đổi file sang PDF, chỉ dùng tạm.
@dataclass
class ProcessedDocument:
    pdf: bytes         # nội dung file PDF
    page_count: int    # số trang đếm được
