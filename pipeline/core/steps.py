"""Bảng bước của pipeline (3B.3), gồm bước ``reload`` dựng sẵn.

Bảng bước là *dữ liệu* (danh sách ``Step``); thêm, bớt hay đổi bước chỉ sửa ở đây,
bộ chạy (``runner``) không phải đổi — đóng với sửa đổi, mở với mở rộng.

Một bước chạy được theo ba cách: lệnh ngoài (``module`` + ``command``), hàm trong
tiến trình (``builtin``), hoặc notebook (``notebook`` + ``notebook_output``) chạy
bằng ``nbclient`` với ``PIPELINE_INPUT``/``PIPELINE_OUTPUT`` (6.2 bước A.6).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Callable

from ..config.settings import EXIT_SKIP, REL_DATASETS, REL_ML_OUTPUT, REPO_ROOT
from ..config.tiers import Tier
from ..utils import child_env, file_fingerprint, last_line, read_json, step_timeout
from .context import RunContext
from .protocols import StepOutcome

# Hàm dựng danh sách tham số dòng lệnh từ ngữ cảnh lần chạy.
CommandFactory = Callable[[RunContext], list[str]]
StepPreparation = Callable[[RunContext], str | None]
# Hàm chạy ngay trong tiến trình (không qua lệnh ngoài).
BuiltinStep = Callable[[RunContext], StepOutcome]

# Tên bước mà bộ chạy cần nhận diện: định nghĩa cùng bảng bước để không trôi lệch.
FETCH_STEP = "fetch"
PUBLISH_STEP = "publish"
TRAIN_STEP = "train"

# Lệnh khởi động lại backend nấc 2A (in ra) và lệnh Docker nấc 2B (gọi thật).
BACKEND_2A_COMMAND = "python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
DOCKER_RESTART_COMMAND = ["docker", "compose", "restart", "backend"]

# Bước phân tích có thể thay bằng notebook: biến môi trường trỏ tới notebook và
# thư mục đầu ra trong workspace (6.2 bước A.6, phương án dự phòng Team 2/Team 3).
NOTEBOOK_ENV = {
    "eda": "PIPELINE_NOTEBOOK_EDA",
    "temporal": "PIPELINE_NOTEBOOK_TEMPORAL",
}
NOTEBOOK_OUTPUT = {
    "eda": "outputs/eda",
    "temporal": "outputs/temporal",
}

FIRST_WAVE_CITIES = ("Vienna", "Zurich", "Hamburg", "Oslo")
F1_CITIES = (*FIRST_WAVE_CITIES, "Paris", "Madrid", "Rennes", "London")
F8_M3_F1_CITIES = (*FIRST_WAVE_CITIES, "Madrid", "London", "Rennes")
BOTTLENECK_HOURLY = {
    "--hourly-oslo": "Norway/Oslo/raw/hourly_sample.csv",
    "--oslo-stations": "Norway/Oslo/raw/annual_traffic_latest.csv",
    "--hourly-zurich": "Switzerland/Zurich/raw/traffic_all_years.parquet",
}


@dataclass
class Step:
    """Một bước: lệnh ngoài (``module`` + ``command``), ``builtin``, hoặc notebook.

    ``notebook`` là đường dẫn notebook (tương đối gốc repo) chạy bằng ``nbclient``;
    ``notebook_output`` là thư mục đầu ra trong workspace truyền qua
    ``PIPELINE_OUTPUT``.
    """

    name: str
    module: str | None
    command: CommandFactory | None = None
    builtin: BuiltinStep | None = None
    notebook: str | None = None
    notebook_output: str | None = None
    prepare: StepPreparation | None = None
    followup: CommandFactory | None = None
    optional_followup: CommandFactory | None = None  # Mã 10 giữ bước ở trạng thái success.


def _decode(value) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def _reload_skip(reason: str, stdout: str, stderr: str, seconds: float) -> StepOutcome:
    """Reload không chạy được: ghi ``skipped`` kèm lý do, không làm hỏng lần chạy.

    ``reload`` là bước cuối, chạy **sau** khi ``publish`` đã chốt release bất biến
    (3B.3), nên Docker trục trặc (không có daemon/socket, stack chưa chạy, quá hạn)
    là lỗi môi trường chứ không phải lỗi dữ liệu. Bỏ qua bước này để giữ nguyên
    ``release_id`` của lần chạy đã xuất bản; lần chạy sau vẫn chép được
    ``datasets/`` và ``outputs/ml/`` từ release đó.

    Bộ chạy lấy dòng cuối của ``stdout`` làm lý do hiển thị, nên lý do được nối vào
    cuối ``stdout``.
    """
    print(reason)
    line = f"{stdout.rstrip()}\n{reason}\n" if stdout.strip() else reason + "\n"
    return StepOutcome(EXIT_SKIP, line, stderr, seconds)


def _restart_backend_docker() -> StepOutcome:
    """Gọi ``docker compose restart backend`` (nấc 2B, 3B.3).

    Chỉ trả mã 0 khi Docker khởi động lại backend thành công. Mọi trục trặc khác
    (thiếu Docker, không tới được daemon/socket, stack chưa chạy, quá hạn) trả
    ``EXIT_SKIP`` kèm lý do: đây là bước cuối sau khi release đã bất biến, không
    được làm lần chạy đã publish bị đánh ``failed`` và mất ``release_id``.
    """
    start = time.monotonic()
    try:
        completed = subprocess.run(
            DOCKER_RESTART_COMMAND,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=child_env(),
            timeout=step_timeout(),
        )
    except FileNotFoundError:
        # Không có Docker (chạy ngoài Compose, hoặc trong container pipeline): backend
        # đọc bucket serve tự nạp release mới khi current.json đổi
        # (TEAM7_RELEASE_POLL_SECONDS); backend đọc thư mục thì phải khởi động lại.
        reason = ("không có docker; backend đọc bucket serve tự nạp release mới, "
                  f"backend đọc thư mục thì khởi động lại: {BACKEND_2A_COMMAND}")
        return _reload_skip(reason, "", "", round(time.monotonic() - start, 1))
    except subprocess.TimeoutExpired as exc:
        timeout = step_timeout()
        reason = f"docker quá hạn {timeout:g}s, bỏ qua reload (release đã xuất bản)"
        return _reload_skip(
            reason,
            _decode(exc.stdout),
            _decode(exc.stderr),
            round(time.monotonic() - start, 1),
        )

    seconds = round(time.monotonic() - start, 1)
    if completed.returncode != 0:
        # Docker có trên máy nhưng daemon/socket không tới được, hoặc stack chưa
        # chạy: backend chưa nạp release mới nhưng release đã bất biến trên đĩa và
        # bucket. Bỏ qua thay vì đánh ``failed`` (xem docstring).
        last = last_line(completed.stderr) or last_line(completed.stdout)
        detail = f": {last}" if last else ""
        reason = (
            f"docker compose restart backend trả mã {completed.returncode}"
            f"{detail}, bỏ qua reload (release đã xuất bản)"
        )
        return _reload_skip(reason, completed.stdout, completed.stderr, seconds)
    return StepOutcome(completed.returncode, completed.stdout, completed.stderr, seconds)


def run_reload_step(ctx: RunContext) -> StepOutcome:
    """Bước reload: 2A in lệnh khởi động lại backend và trả mã 10; từ 2B gọi Docker."""
    if ctx.tier in (Tier.B2, Tier.C2):
        return _restart_backend_docker()
    line = f"restart backend: {BACKEND_2A_COMMAND}"
    print(line)
    return EXIT_SKIP, line + "\n", "", 0.0


def _graph_command(py: str) -> CommandFactory:
    """Đọc bảng GD2 đã tính sẵn từ thư mục dữ liệu của lần chạy."""

    def command(c: RunContext) -> list[str]:
        source = os.environ.get("PIPELINE_GRAPH_SOURCE") or str(c.data_dir / "network" / "graph")
        return [
            py, "-m", "assets.graph_features",
            "--input", str(c.parquet),
            "--output", str(c.workspace / "outputs" / "graph"),
            "--graph-source", source,
        ]

    return command


def _analysis_step(name: str, module: str, input_arg: str, output_rel: str) -> Step:
    """Bước phân tích: dùng notebook nếu có biến môi trường, không thì chạy module."""
    notebook = os.environ.get(NOTEBOOK_ENV[name]) if name in NOTEBOOK_ENV else None
    if notebook:
        return Step(name, None, notebook=notebook, notebook_output=NOTEBOOK_OUTPUT[name])
    return Step(
        name,
        module,
        command=lambda c: [sys.executable, "-m", module, input_arg, str(c.parquet),
                           "--output", str(c.workspace / output_rel)],
    )


def _missing_network(ctx: RunContext, cities: tuple[str, ...], kinds: tuple[str, ...]) -> str | None:
    network = ctx.data_dir / "network"
    if not network.is_dir():
        return f"missing N0 directory {network}"
    required = [f"{city.lower()}_{kind}.parquet" for city in cities for kind in kinds]
    missing = [name for name in required if not (network / name).is_file()]
    if missing:
        return f"missing N0 files under {network}: {', '.join(missing)}"
    return None


def _prepare_bottleneck(ctx: RunContext) -> str | None:
    if reason := _missing_network(ctx, FIRST_WAVE_CITIES, ("edges", "nodes")):
        return reason

    # The initial crawl only stages treated records. Seed the hourly files from
    # the local snapshots when they have not been carried forward from a release.
    staging = [
        (REPO_ROOT / REL_DATASETS / name, ctx.workspace / REL_DATASETS / name)
        for name in BOTTLENECK_HOURLY.values()
        if not (ctx.workspace / REL_DATASETS / name).is_file()
    ]
    reference = REPO_ROOT / "outputs" / "bottleneck"
    required = [source for source, _ in staging] + [
        reference / "capacity_table.csv", reference / "sources" / "osm_rivers.geojson",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        return f"missing bottleneck inputs: {', '.join(missing)}"
    for source, target in staging:
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.part")
        shutil.copyfile(source, partial)
        partial.replace(target)
    return None


def _bottleneck_command(ctx: RunContext) -> list[str]:
    reference = REPO_ROOT / "outputs" / "bottleneck"
    command = [
        sys.executable, "-m", "assets.bottleneck",
        "--input", str(ctx.parquet),
        "--network", str(ctx.data_dir / "network"),
        "--output", str(ctx.workspace / "outputs" / "bottleneck"),
        "--capacity-table", str(reference / "capacity_table.csv"),
        "--rivers", str(reference / "sources" / "osm_rivers.geojson"),
        "--metadata", str(ctx.workspace / "assets" / "cities_metadata.csv"),
    ]
    for flag, name in BOTTLENECK_HOURLY.items():
        command.extend([flag, str(ctx.workspace / REL_DATASETS / name)])
    return command


def _prepare_network_aadt(ctx: RunContext) -> str | None:
    if reason := _missing_network(ctx, F1_CITIES, ("edges",)):
        return reason

    ml_dir = ctx.workspace / REL_ML_OUTPUT
    required = ("model_pipeline.joblib", "model_schema.json", "train_summary.json", "test_locations.csv")
    missing = [name for name in required if not (ml_dir / name).is_file()]
    if missing:
        return f"missing trained model inputs under {ml_dir}: {', '.join(missing)}"

    schema = read_json(ml_dir / "model_schema.json")
    summary = read_json(ml_dir / "train_summary.json")
    if isinstance(schema, dict) and isinstance(summary, dict) and summary.get("promoted") is False:
        model_data_version = schema.get("data_version")
        input_version = file_fingerprint(ctx.parquet)
        if (model_data_version and model_data_version != input_version
                and schema.get("model_version") == summary.get("model_version")
                and summary.get("data_version") == input_version):
            return f"train kept a model from data_version {model_data_version}; F1 needs {input_version}"
    return None


def _f1_cqr_command(ctx: RunContext) -> list[str]:
    ml_dir = ctx.workspace / REL_ML_OUTPUT
    return [
        sys.executable, "-m", "assets.f1_cqr",
        "--data", str(ctx.parquet),
        "--ml-dir", str(ml_dir),
        "--output-dir", str(ml_dir / "network_aadt"),
        "--seed", "42",
    ]


def _f1_network_command(ctx: RunContext) -> list[str]:
    return [
        sys.executable, "-m", "assets.f1_network",
        "--cities", *F1_CITIES,
        "--network-dir", str(ctx.data_dir / "network"),
        "--output-dir", str(ctx.workspace / "outputs" / "network_aadt"),
        "--bundle", str(ctx.workspace / REL_ML_OUTPUT / "network_aadt" / "cqr_model.joblib"),
    ]


def _f8_m3_command(ctx: RunContext) -> list[str]:
    output = ctx.workspace / "outputs" / "bottleneck"
    return [
        sys.executable, "-m", "assets.f8_m3",
        "--flows", str(ctx.data_dir / "bottleneck" / "paris_node_flows.parquet"),
        "--f1-dir", str(ctx.workspace / "outputs" / "network_aadt"),
        "--k-factor", str(output / "k_factor.csv"),
        "--cities", *F8_M3_F1_CITIES,
        "--network", str(ctx.data_dir / "network"),
        "--capacity", str(REPO_ROOT / "outputs" / "bottleneck" / "capacity_table.csv"),
        "--input", str(ctx.parquet),
        "--output", str(output),
    ]


# Thành phố có chuỗi lưu lượng nhiều năm, để G1 của D3, D4, D1b, D5 tính trên đúng tập đó.
CITY_INDEX = REPO_ROOT / "outputs" / "drivers" / "chi_so_thanh_pho_nam.csv"


def _city_context_command(ctx: RunContext) -> list[str]:
    command = [
        sys.executable, "-m", "context_crawl", "build",
        "--external", str(ctx.data_dir / "external"),
        "--input", str(ctx.parquet),
        "--output", str(ctx.workspace / "outputs" / "context" / "city_year_context.csv"),
    ]
    if CITY_INDEX.is_file():
        command.extend(["--series", str(CITY_INDEX)])
    return command


def build_steps() -> list[Step]:
    """Các bước theo thứ tự ở 3B.3 (bước 0 ``init`` là lệnh riêng)."""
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
        Step("city_context", "context_crawl", command=_city_context_command),
        _analysis_step("station_review", "assets.station_review", "--input", "outputs/quality"),
        _analysis_step("eda", "assets.eda", "--input", "outputs/eda"),
        _analysis_step("temporal", "assets.temporal", "--input", "outputs/temporal"),
        Step("graph", "assets.graph_features", command=_graph_command(py)),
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
            "bottleneck", "assets.bottleneck", command=_bottleneck_command, prepare=_prepare_bottleneck,
        ),
        Step(
            "network_aadt", "assets.f1_cqr", command=_f1_cqr_command,
            prepare=_prepare_network_aadt, followup=_f1_network_command,
            optional_followup=_f8_m3_command,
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
