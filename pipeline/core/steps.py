"""Bảng 12 bước của pipeline (3B.3) và bước ``reload`` dựng sẵn.

Bảng bước là *dữ liệu* (danh sách ``Step``); thêm, bớt hay đổi bước chỉ sửa ở đây,
bộ chạy (``runner``) không phải đổi — đóng với sửa đổi, mở với mở rộng.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from ..config.settings import EXIT_SKIP, REL_DATASETS, REL_ML_OUTPUT
from .context import RunContext
from .protocols import StepOutcome

# Hàm dựng danh sách tham số dòng lệnh từ ngữ cảnh lần chạy.
CommandFactory = Callable[[RunContext], list[str]]
# Hàm chạy ngay trong tiến trình (không qua lệnh ngoài).
BuiltinStep = Callable[[RunContext], StepOutcome]

# Tên bước mà bộ chạy cần nhận diện: định nghĩa cùng bảng bước để không trôi lệch.
FETCH_STEP = "fetch"
PUBLISH_STEP = "publish"


@dataclass
class Step:
    """Một bước: hoặc lệnh ngoài (``module`` + ``command``) hoặc ``builtin``."""

    name: str
    module: str | None
    command: CommandFactory | None = None
    builtin: BuiltinStep | None = None


def run_reload_step(ctx: RunContext) -> StepOutcome:
    """Bước reload nấc 2A: in lệnh khởi động lại backend rồi trả mã 10 (3B.3)."""
    command = "python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
    line = f"restart backend: {command}"
    print(line)
    return EXIT_SKIP, line + "\n", "", 0.0


def build_steps() -> list[Step]:
    """12 bước theo đúng thứ tự và lệnh ở 3B.3 (bước 0 ``init`` là lệnh riêng)."""
    py = sys.executable
    return [
        Step(
            FETCH_STEP,
            "traffic_crawl",
            command=lambda c: [
                py, "-m", "traffic_crawl", "crawl",
                "--base-url", c.mock_web_url,
                "--output", str(c.raw_dir),
                "--state-dir", str(c.data_dir / "crawl"),
                "--origin", "mock-web",
                "--all-years", "--delay", "0",
            ],
        ),
        Step(
            "lake_push",
            "pipeline.lake",
            command=lambda c: [
                py, "-m", "pipeline.lake", "push",
                "--data-dir", str(c.data_dir),
                "--run-id", c.run_id,
            ],
        ),
        Step(
            "parse",
            "traffic_crawl",
            command=lambda c: [
                py, "-m", "traffic_crawl", "parse",
                "--input", str(c.raw_dir),
                "--output", str(c.workspace / REL_DATASETS),
                "--no-ack",
            ],
        ),
        Step(
            "quality_gate",
            "pipeline.quality_gate",
            command=lambda c: [
                py, "-m", "pipeline.quality_gate",
                "--data-dir", str(c.data_dir),
                "--run-id", c.run_id,
            ],
        ),
        Step(
            "build",
            "pipeline.build",
            command=lambda c: [
                py, "-m", "pipeline.build",
                "--data-dir", str(c.data_dir),
                "--run-id", c.run_id,
            ],
        ),
        Step(
            "eda",
            "assets.eda",
            command=lambda c: [
                py, "-m", "assets.eda",
                "--input", str(c.parquet),
                "--output", str(c.workspace / "outputs" / "eda"),
            ],
        ),
        Step(
            "temporal",
            "assets.temporal",
            command=lambda c: [
                py, "-m", "assets.temporal",
                "--input", str(c.parquet),
                "--output", str(c.workspace / "outputs" / "temporal"),
            ],
        ),
        Step(
            "graph",
            "assets.graph_features",
            command=lambda c: [
                py, "-m", "assets.graph_features",
                "--input", str(c.parquet),
                "--output", str(c.workspace / "outputs" / "graph"),
            ],
        ),
        Step(
            "spatial",
            "assets.spatial_analysis",
            command=lambda c: [
                py, "-m", "assets.spatial_analysis",
                "--input", str(c.parquet),
                "--output", str(c.workspace / "outputs" / "2025"),
                "--cities", "London", "Madrid",
                "--year", "2025",
            ],
        ),
        Step(
            "train",
            "assets.train_traffic_model",
            command=lambda c: [
                py, "-m", "assets.train_traffic_model",
                "--data", str(c.parquet),
                "--output-dir", str(c.workspace / REL_ML_OUTPUT),
                "--run-id", c.run_id,
            ],
        ),
        Step(
            PUBLISH_STEP,
            "pipeline.release",
            command=lambda c: [
                py, "-m", "pipeline.release", "publish",
                "--data-dir", str(c.data_dir),
                "--run-id", c.run_id,
            ],
        ),
        Step("reload", None, builtin=run_reload_step),
    ]
