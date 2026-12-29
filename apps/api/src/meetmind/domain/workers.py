"""Other machines that take work off this one."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import StrEnum

from meetmind.domain.errors import Invalid

_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")


class WorkerKind(StrEnum):
    API = "api"
    TRANSCRIPTION = "transcription"


@dataclass(frozen=True)
class Worker:
    name: str
    address: str  # "192.168.1.20:8001"


def parse_worker(name: str, address: str) -> Worker:
    """The address ends up in the nginx configuration and receives the audio of meetings, so it has to be a plain
    IPv4 address of a private network."""
    if _NAME.fullmatch(name) is None:
        raise Invalid("Tên worker chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang, tối đa 64 ký tự")
    host, _, port = address.partition(":")
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError as exc:
        raise Invalid("Địa chỉ worker phải có dạng IP:cổng, ví dụ 192.168.1.20:8178") from exc
    if ip.is_global or ip.is_multicast or ip.is_unspecified or ip.is_link_local:
        raise Invalid("Địa chỉ worker phải nằm trong mạng riêng (LAN hoặc VPN)")
    if not (port.isascii() and port.isdigit() and 0 < int(port) < 65536):
        raise Invalid("Cổng của worker không hợp lệ")
    return Worker(name, f"{ip}:{int(port)}")
