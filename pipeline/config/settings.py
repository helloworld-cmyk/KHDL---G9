"""Hằng số và đường dẫn dùng chung của gói pipeline.

Tập trung mọi giá trị cố định (giá trị mặc định, mã thoát, gốc repo) vào một nơi
để các tầng khác không phải biết chi tiết và chỉ cần đổi ở đây.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_MOCK_WEB_URL = "http://localhost:8765"
DEFAULT_DATA_DIR = "data"

EXIT_SKIP = 10


STEP_TIMEOUT_SECONDS = 3600


REL_DATASETS = "datasets"
REL_ML_OUTPUT = "outputs/ml"
REL_HARMONIZED = "harmonized_traffic_data"
TRAIN_SUMMARY_FILE = "train_summary.json"

# Bắt năm 4 chữ số trong tên file nguồn (để suy ra ``new_data``).
YEAR_RE = re.compile(r"(\d{4})")
