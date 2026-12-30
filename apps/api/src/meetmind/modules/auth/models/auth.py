from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


# Người dùng đã đăng nhập.
@dataclass
class User:
    id: str       # mã riêng
    email: str    # email đăng nhập, không trùng
    name: str     # tên hiển thị


# Mã đăng nhập gửi qua email.
@dataclass
class LoginCode:
    email: str              # gửi cho email nào
    code_hash: str          # bản băm của mã, không lưu mã thật
    expires_at: datetime    # lúc mã hết hạn
    created_at: datetime    # lúc tạo mã
    attempts: int = 0       # số lần đã nhập sai


# Thông tin Google xác nhận sau khi đăng nhập.
@dataclass
class VerifiedIdentity:
    email: str        # email đã được xác minh
    name: str = ""    # tên trong tài khoản Google
