"""Chuẩn bị workspace đầu mỗi lần chạy (3B.3).

Mỗi lần chạy ghi vào ``<W>`` có cùng cấu trúc với gốc repo; ở đây chỉ *chép* dữ
liệu nền vào, không đọc hay sửa ``harmonized_traffic_data/`` của repo.
"""

from __future__ import annotations

import shutil

from ..config.settings import REL_DATASETS, REL_ML_OUTPUT, REPO_ROOT
from ..storage.readers import latest_published_release
from .context import RunContext

# Thư mục chép từ release mới nhất đã xuất bản vào workspace (3B.3).
_RELEASE_INPUTS = (REL_DATASETS, REL_ML_OUTPUT)


def prepare_workspace(ctx: RunContext) -> None:
    """Tạo ``<W>``; chép ``cities_metadata.csv`` và đầu vào của release mới nhất (3B.3)."""
    ctx.workspace.mkdir(parents=True, exist_ok=True)

    metadata = REPO_ROOT / "assets" / "cities_metadata.csv"
    if metadata.is_file():
        target = ctx.workspace / "assets"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(metadata, target / "cities_metadata.csv")

    release_id = latest_published_release(ctx.data_dir)
    if release_id:
        release_dir = ctx.data_dir / "releases" / release_id
        for relative in _RELEASE_INPUTS:
            source = release_dir / relative
            if source.is_dir():
                destination = ctx.workspace / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(source, destination, dirs_exist_ok=True)
