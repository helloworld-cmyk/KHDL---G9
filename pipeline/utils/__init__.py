"""Tiện ích dùng chung cho gói pipeline.

Gom các hàm thuần, không phụ thuộc nghiệp vụ, để tái dùng ở nhiều module:
thời gian (``clock``), băm file (``fingerprint``), đọc JSON/văn bản (``jsonio``),
kiểm tra module đã có code (``imports``).
"""

from __future__ import annotations

from .clock import format_run_id, format_time, utc_now
from .fingerprint import file_fingerprint
from .imports import module_available
from .jsonio import last_line, read_json
from .limits import child_env, step_timeout

__all__ = [
    "format_run_id",
    "format_time",
    "utc_now",
    "file_fingerprint",
    "module_available",
    "read_json",
    "last_line",
    "step_timeout",
    "child_env",
]
