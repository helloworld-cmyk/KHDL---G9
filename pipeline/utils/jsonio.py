"""Đọc an toàn một tài liệu JSON và lấy dòng cuối có nội dung của văn bản.

``read_json`` đọc trọn một file JSON (không phải JSONL); file JSONL như
``pipeline_history.jsonl`` được đọc từng dòng ở nơi dùng.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    """Đọc JSON; trả ``None`` nếu file thiếu hoặc hỏng (không ném ra ngoài)."""
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return None


def last_line(text: str) -> str | None:
    """Dòng cuối cùng có nội dung (đã bỏ khoảng trắng); ``None`` nếu rỗng."""
    for line in reversed(text.splitlines()):
        stripped = line.strip()
        if stripped:
            return stripped
    return None
