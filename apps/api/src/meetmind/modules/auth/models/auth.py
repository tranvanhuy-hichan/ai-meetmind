from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base


# Người dùng đã đăng nhập.
class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)               # mã riêng
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)    # email đăng nhập, không trùng
    name: Mapped[str] = mapped_column(String(120))                              # tên hiển thị


# Mã đăng nhập gửi qua email.
class LoginCode(Base):
    __tablename__ = "login_codes"
    email: Mapped[str] = mapped_column(String(255), primary_key=True)        # gửi cho email nào
    code_hash: Mapped[str] = mapped_column(String(128))                      # bản băm của mã, không lưu mã thật
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))    # lúc mã hết hạn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))    # lúc tạo mã
    attempts: Mapped[int] = mapped_column(Integer, default=0)                # số lần đã nhập sai


# Thông tin Google xác nhận sau khi đăng nhập.
@dataclass
class VerifiedIdentity:
    email: str        # email đã được xác minh
    name: str = ""    # tên trong tài khoản Google
