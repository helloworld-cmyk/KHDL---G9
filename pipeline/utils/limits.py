"""Trần thời gian cho lệnh ngoài (3B.3): một nơi đọc biến môi trường.

Dùng chung cho cả bước pipeline (``core.executor``) lẫn lệnh phụ trợ
(``storage.artifacts``) để mọi ``subprocess`` đều có cùng giới hạn.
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
