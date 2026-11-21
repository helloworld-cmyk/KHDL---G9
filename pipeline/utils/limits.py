"""Trần thời gian và môi trường cho lệnh ngoài (3B.3): một nơi đọc biến môi trường.

Dùng chung cho cả bước pipeline (``core.executor``) lẫn lệnh phụ trợ
(``storage.artifacts``) để mọi ``subprocess`` đều có cùng giới hạn và cùng cách
mã hoá đầu ra.
"""

from __future__ import annotations

import os

from ..config.settings import STEP_TIMEOUT_SECONDS


def step_timeout() -> float | None:
    """Trần thời gian một lệnh (giây); ``0``/rỗng nghĩa là không giới hạn."""
    raw = os.environ.get("PIPELINE_STEP_TIMEOUT")
    if raw is None:
        return float(STEP_TIMEOUT_SECONDS)
    try:
        value = float(raw)
    except ValueError:
        return float(STEP_TIMEOUT_SECONDS)
    return value if value > 0 else None


def child_env() -> dict[str, str]:
    """Môi trường hiện tại, buộc tiến trình con in stdout/stderr bằng UTF-8.

    Trên Windows ``sys.stdout``/``sys.stderr`` của tiến trình con mặc định dùng
    bảng mã hệ (cp1252), nên in chữ Việt sẽ lỗi ``UnicodeEncodeError`` và bước
    trả mã 10 bị ghi thành ``failed``. Đặt ``PYTHONIOENCODING=utf-8`` để con in
    ra đúng UTF-8, khớp với cách cha giải mã ở ``subprocess.run(encoding="utf-8")``.
    """
    return {**os.environ, "PYTHONIOENCODING": "utf-8"}
