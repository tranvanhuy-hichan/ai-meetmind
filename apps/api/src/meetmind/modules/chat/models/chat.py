from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# Một tin nhắn chat trong phiên họp.
class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # thuộc phiên họp nào
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))                                      # người gửi
    name: Mapped[str] = mapped_column(String(120))                                                    # tên người gửi lúc gửi
    text: Mapped[str] = mapped_column(Text)                                                           # nội dung
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc gửi
