"""Tầng truy cập file: đọc trạng thái (``readers``) và ghi tạo tác phẩm (``artifacts``).

Chỉ phụ thuộc tầng ``config`` và ``utils``; là hàm thuần trên đường dẫn nên test
riêng được và không dính tới điều phối.
"""

from __future__ import annotations

from .artifacts import HISTORY_FILE, RUN_FILE, push_status, write_artifacts
from .readers import (
    data_object,
    detect_release_id,
    latest_published_release,
    model_object,
    new_data_rows,
    quality_object,
    release_number,
    report_says_no_new_data,
)

__all__ = [
    "RUN_FILE",
    "HISTORY_FILE",
    "report_says_no_new_data",
    "release_number",
    "new_data_rows",
    "quality_object",
    "data_object",
    "model_object",
    "latest_published_release",
    "detect_release_id",
    "write_artifacts",
    "push_status",
]
