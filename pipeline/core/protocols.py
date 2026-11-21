"""Hợp đồng (``Protocol``) giữa các thành phần của pipeline.

Tách giao diện khỏi cài đặt: bộ chạy chỉ biết ``CommandRunner`` và kiểu kết quả
``StepOutcome``, không phụ thuộc trực tiếp vào ``subprocess`` (đảo ngược phụ thuộc,
có thể thay bằng bản giả khi test).
"""

from __future__ import annotations

from typing import NamedTuple, Protocol, runtime_checkable


class StepOutcome(NamedTuple):
    """Kết quả một bước: mã thoát, stdout, stderr, số giây.

    Dùng ``NamedTuple`` để vẫn so sánh/giải nén như tuple cũ mà gọi được tên
    trường, tránh nhầm thứ tự ``stdout``/``stderr`` khi đọc kết quả.
    """

    code: int
    stdout: str
    stderr: str
    seconds: float


@runtime_checkable
class CommandRunner(Protocol):
    """Chạy một lệnh và trả về ``StepOutcome``."""

    def __call__(self, command: list[str]) -> StepOutcome:
        ...
