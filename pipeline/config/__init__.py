"""Tầng cấu hình: hằng số và giá trị liệt kê dùng chung toàn gói.

Không phụ thuộc module nào khác trong gói, nên mọi tầng đều import được.
"""

from __future__ import annotations

from .settings import (
    DEFAULT_DATA_DIR,
    DEFAULT_MOCK_WEB_URL,
    EXIT_SKIP,
    REL_DATASETS,
    REL_ML_OUTPUT,
    REPO_ROOT,
    STEP_TIMEOUT_SECONDS,
    TRAIN_SUMMARY_FILE,
    YEAR_RE,
)
from .statuses import RunStatus, StepStatus

__all__ = [
    "REPO_ROOT",
    "DEFAULT_MOCK_WEB_URL",
    "DEFAULT_DATA_DIR",
    "EXIT_SKIP",
    "STEP_TIMEOUT_SECONDS",
    "REL_DATASETS",
    "REL_ML_OUTPUT",
    "TRAIN_SUMMARY_FILE",
    "YEAR_RE",
    "RunStatus",
    "StepStatus",
]
