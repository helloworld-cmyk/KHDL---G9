"""Giá trị liệt kê cho trạng thái lần chạy và trạng thái từng bước (3B.4).

Dùng ``StrEnum`` nên so sánh được với chuỗi và ghi thẳng ra JSON.
"""

from __future__ import annotations

from enum import StrEnum


class RunStatus(StrEnum):
    """Trạng thái một lần chạy (3B.4)."""

    SUCCESS = "success"
    FAILED = "failed"
    NO_NEW_DATA = "no_new_data"


class StepStatus(StrEnum):
    """Trạng thái một bước (3B.4)."""

    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_RUN = "not_run"
