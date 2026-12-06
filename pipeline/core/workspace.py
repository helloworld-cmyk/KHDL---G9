"""Chuẩn bị workspace đầu mỗi lần chạy (3B.3).

Mỗi lần chạy ghi vào ``<W>`` có cùng cấu trúc với gốc repo; ở đây chỉ *chép* dữ
liệu nền vào, không đọc hay sửa ``harmonized_traffic_data/`` của repo.
"""

from __future__ import annotations

import shutil
import time

from ..config.settings import REL_DATASETS, REL_HARMONIZED, REL_ML_OUTPUT, REPO_ROOT
from ..config.statuses import RunStatus
from ..storage.readers import latest_published_release, run_history
from .context import RunContext

# Thư mục chép từ release mới nhất đã xuất bản vào workspace (3B.3).
_RELEASE_INPUTS = (REL_DATASETS, REL_ML_OUTPUT)
# Thêm khi chạy từ một bước bất kỳ để gỡ lỗi (6.2 bước A): bước phân tích cần sẵn
# ``traffic_clean.parquet`` của release mới nhất, vì ``build`` đã bị bỏ qua.
_RELEASE_INPUTS_RESUME = _RELEASE_INPUTS + (REL_HARMONIZED,)


def prepare_workspace(ctx: RunContext, *, include_harmonized: bool = False) -> None:
    """Tạo ``<W>``; chép ``cities_metadata.csv`` và đầu vào của release mới nhất (3B.3).

    ``include_harmonized=True`` (khi ``pipeline run --from-step``) chép thêm
    ``harmonized_traffic_data/`` của release mới nhất, để chạy được các bước phân
    tích khi bước ``build`` đã bị bỏ qua.
    """
    ctx.workspace.mkdir(parents=True, exist_ok=True)

    metadata = REPO_ROOT / "assets" / "cities_metadata.csv"
    if metadata.is_file():
        target = ctx.workspace / "assets"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(metadata, target / "cities_metadata.csv")

    release_id = latest_published_release(ctx.data_dir)
    if release_id:
        release_dir = ctx.data_dir / "releases" / release_id
        inputs = _RELEASE_INPUTS_RESUME if include_harmonized else _RELEASE_INPUTS
        for relative in inputs:
            source = release_dir / relative
            if source.is_dir():
                destination = ctx.workspace / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(source, destination, dirs_exist_ok=True)


# Workspace không có trong lịch sử (lần chạy bị dừng giữa chừng) chỉ bị xóa khi đã cũ
# hơn mức này, để không đụng tới một lần chạy khác đang chạy.
ORPHAN_AGE_SECONDS = 24 * 3600


def prune_workspaces(data_dir, *, now: float | None = None) -> list[str]:
    """Xóa workspace không còn ai đọc (3B.1); trả về các ``run_id`` đã xóa.

    Gọi sau khi lịch sử đã ghi lần chạy hiện tại. Xóa workspace của lần đã xuất
    bản, lần ``no_new_data`` và các lần lỗi trước lần lỗi gần nhất. Giữ workspace
    của lần lỗi gần nhất (gỡ lỗi), của lần ``success`` chưa xuất bản (``--to-step``)
    và của lần chưa có trong lịch sử, trừ khi nó đã cũ hơn ``ORPHAN_AGE_SECONDS``.
    """
    root = data_dir / "workspace"
    if not root.is_dir():
        return []
    entries = {entry["run_id"]: entry for entry in run_history(data_dir)}
    failed = [run_id for run_id, entry in entries.items() if entry.get("status") == RunStatus.FAILED]
    latest_failed = failed[-1] if failed else None
    now = time.time() if now is None else now
    removed = []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir():
            continue
        entry = entries.get(folder.name)
        if entry is None:
            stale = now - folder.stat().st_mtime > ORPHAN_AGE_SECONDS
        else:
            status = entry.get("status")
            stale = (
                (status == RunStatus.SUCCESS and bool(entry.get("release_id")))
                or status == RunStatus.NO_NEW_DATA
                or (status == RunStatus.FAILED and folder.name != latest_failed)
            )
        if stale:
            shutil.rmtree(folder, ignore_errors=True)
            removed.append(folder.name)
    return removed
