"""Mặt tiền (facade) của gói ``pipeline``: giữ nguyên giao diện công khai cũ.

``pipeline.flow`` trước đây là một module lớn; nay phần cài đặt được tách thành
các tầng trong ``config``, ``utils``, ``storage`` và ``core``. Module này chỉ tái
xuất những tên mà các nhóm và test đang dùng, để không phải sửa nơi gọi.

``flow.run`` là điểm vào tương thích: nó truyền ``build_steps`` (tra cứu tại thời
điểm gọi nên vẫn vá được trong test) cho :class:`~pipeline.core.runner.PipelineRunner`.
"""

from __future__ import annotations

from pathlib import Path

from .config import (
    DEFAULT_DATA_DIR,
    DEFAULT_MOCK_WEB_URL,
    EXIT_SKIP,
    REPO_ROOT,
    YEAR_RE,
    TIER_STEPS,
    RunStatus,
    StepStatus,
    Tier,
    as_tier,
    current_tier,
    enabled_steps,
    is_enabled,
    min_tier,
    parse_tier,
)
from .core import (
    CommandRunner,
    PipelineRunner,
    RunContext,
    Step,
    StepOutcome,
    build_steps,
    execute_step,
    prepare_workspace,
    run_command,
    run_notebook,
    run_reload_step,
    step_skip_reason,
)
from .storage import (
    data_object,
    detect_release_id,
    latest_published_release,
    model_object,
    new_data_rows,
    push_status,
    quality_object,
    release_number,
    report_says_no_new_data,
    write_artifacts,
)
from .utils import (
    file_fingerprint,
    format_run_id,
    format_time,
    last_line,
    module_available,
    read_json,
    utc_now,
)

__all__ = [
    # Hằng số / cấu hình
    "REPO_ROOT",
    "DEFAULT_MOCK_WEB_URL",
    "DEFAULT_DATA_DIR",
    "EXIT_SKIP",
    "YEAR_RE",
    # Trạng thái và ngữ cảnh
    "RunStatus",
    "StepStatus",
    "RunContext",
    # Nấc và bước bật theo nấc (Q42)
    "Tier",
    "TIER_STEPS",
    "parse_tier",
    "as_tier",
    "current_tier",
    "enabled_steps",
    "is_enabled",
    "min_tier",
    # Bước và bộ chạy
    "Step",
    "StepOutcome",
    "CommandRunner",
    "build_steps",
    "run_reload_step",
    "run_notebook",
    "step_skip_reason",
    "PipelineRunner",
    "execute_step",
    "run_command",
    "run",
    # Đọc trạng thái
    "read_json",
    "last_line",
    "report_says_no_new_data",
    "release_number",
    "new_data_rows",
    "quality_object",
    "data_object",
    "model_object",
    "latest_published_release",
    "detect_release_id",
    # Workspace, tạo tác phẩm, tiện ích
    "prepare_workspace",
    "write_artifacts",
    "push_status",
    "utc_now",
    "format_run_id",
    "format_time",
    "file_fingerprint",
    "module_available",
]


def run(
    data_dir: str | Path,
    run_id: str | None = None,
    *,
    tier: Tier | str | None = None,
    from_step: str | None = None,
    to_step: str | None = None,
) -> dict:
    """Chạy một lần pipeline; giữ nguyên chữ ký cũ của ``flow.run``.

    ``tier`` là nấc đang làm (mặc định theo ``PIPELINE_TIER`` hoặc 2A); chỉ các
    bước bật ở nấc đó mới chạy, bước ngoài danh sách ghi ``skipped`` (Q42).

    ``from_step``/``to_step`` giới hạn khoảng bước chạy để gỡ lỗi (6.2 bước A);
    bước ngoài khoảng ghi ``not_run``.
    """
    return PipelineRunner(
        data_dir,
        run_id=run_id,
        step_factory=build_steps,
        tier=tier,
        from_step=from_step,
        to_step=to_step,
    ).run()
