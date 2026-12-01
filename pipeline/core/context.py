"""Ngữ cảnh một lần chạy pipeline (3B.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..config.tiers import Tier, current_tier


@dataclass
class RunContext:
    """Đầu vào cố định theo một lần chạy: thư mục data, mã chạy, workspace, mock web.

    ``tier`` để các bước dựng sẵn (``builtin``) biết nấc đang làm, ví dụ bước
    ``reload`` chỉ gọi Docker từ nấc 2B (3B.3).
    """

    data_dir: Path
    run_id: str
    workspace: Path
    mock_web_url: str
    tier: Tier = field(default_factory=current_tier)

    @property
    def raw_dir(self) -> Path:
        """Thư mục thô của riêng lần chạy: ``<D>/raw/<run_id>`` (3B.3)."""
        return self.data_dir / "raw" / self.run_id

    @property
    def parquet(self) -> Path:
        """Dữ liệu sạch trong workspace (3B.3)."""
        return self.workspace / "harmonized_traffic_data" / "traffic_clean.parquet"
