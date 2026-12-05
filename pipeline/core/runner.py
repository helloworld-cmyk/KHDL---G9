"""Bộ chạy pipeline: điều phối các bước theo bảng bước (3B.3).

Phụ thuộc vào giao diện ``CommandRunner`` và ``step_factory`` (có thể thay khi
test), không gắn cứng vào ``subprocess`` hay danh sách bước — đảo ngược phụ thuộc
và tách điều phối khỏi chi tiết từng bước.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config.settings import DEFAULT_MOCK_WEB_URL, EXIT_SKIP
from ..config.statuses import RunStatus, StepStatus
from ..config.tiers import Tier, as_tier, current_tier, is_enabled, min_tier
from ..storage import (
    RUN_FILE,
    data_object,
    detect_release_id,
    model_object,
    new_data_rows,
    push_status,
    quality_object,
    release_number,
    report_says_no_new_data,
    write_artifacts,
)
from ..utils import format_run_id, format_time, last_line, utc_now
from .context import RunContext
from .executor import execute_step, run_command, step_skip_reason
from .protocols import CommandRunner
from .steps import FETCH_STEP, PUBLISH_STEP, TRAIN_STEP, Step, build_steps
from .workspace import prepare_workspace, prune_workspaces

StepFactory = Callable[[], list[Step]]


def _print(line: str) -> None:
    """In một dòng ra stdout, chịu được console Windows không mã hoá hết chữ Việt.

    Trên Windows ``sys.stdout`` mặc định dùng cp1252 nên in chữ Việt (ví dụ
    ``chưa có module ...``) lỗi ``UnicodeEncodeError``; gặp lỗi thì thay ký tự
    không mã hoá được bằng ``?`` để không làm hỏng lần chạy.
    """
    try:
        print(line)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(line.encode(encoding, "replace").decode(encoding, "replace"))


@dataclass
class _StepRun:
    """Kết quả gom của cả vòng lặp bước (nội bộ bộ chạy)."""

    status: RunStatus = RunStatus.SUCCESS
    records: list[dict] = field(default_factory=list)
    failed_step: str | None = None
    error: str | None = None
    no_new_data: bool = False


class PipelineRunner:
    """Chạy một lần pipeline và trả về bản tóm tắt theo 3B.4."""

    def __init__(
        self,
        data_dir: str | os.PathLike,
        run_id: str | None = None,
        *,
        step_factory: StepFactory = build_steps,
        command_runner: CommandRunner = run_command,
        tier: Tier | str | None = None,
        from_step: str | None = None,
        to_step: str | None = None,
    ) -> None:
        self._data_dir = Path(data_dir)
        self._run_id = run_id
        self._step_factory = step_factory
        self._command_runner = command_runner
        self._tier = self._resolve_tier(tier)
        self._from_step = from_step
        self._to_step = to_step

    @staticmethod
    def _resolve_tier(tier: Tier | str | None) -> Tier:
        """Nấc đang làm: nhận ``Tier``/chuỗi, mặc định theo ``PIPELINE_TIER``/2A."""
        if tier is None:
            return current_tier()
        return as_tier(tier)

    def run(self) -> dict:
        start = utc_now()
        run_id = self._run_id or format_run_id(start)
        data_dir = self._data_dir
        workspace = data_dir / "workspace" / run_id
        ctx = RunContext(
            data_dir=data_dir,
            run_id=run_id,
            workspace=workspace,
            mock_web_url=os.environ.get("MOCK_WEB_URL", DEFAULT_MOCK_WEB_URL),
            tier=self._tier,
        )

        steps = self._step_factory()
        self._validate_window(steps)

        self._prepare_dirs(data_dir)
        prepare_workspace(ctx, include_harmonized=self._from_step is not None)

        step_run = self._run_steps(steps, ctx)
        if step_run.no_new_data:
            step_run.status = RunStatus.NO_NEW_DATA

        release_id = self._release_id(data_dir, run_id, step_run, start)
        # Publish chuyển workspace/<run_id> sang releases/<release_id>, nên khi đã
        # xuất bản thì đọc tạo tác (quality/data/model) từ thư mục release (3B.4).
        artifacts = data_dir / "releases" / release_id if release_id else workspace
        summary = self._build_summary(run_id, start, ctx, artifacts, step_run, release_id)

        write_artifacts(data_dir, summary)
        push_status(data_dir)
        self._report(summary, workspace, data_dir)
        removed = prune_workspaces(data_dir)
        if removed:
            _print(f"removed workspace: {', '.join(removed)}")
        return summary

    @staticmethod
    def _prepare_dirs(data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "workspace").mkdir(parents=True, exist_ok=True)
        (data_dir / "raw").mkdir(parents=True, exist_ok=True)

    def _validate_window(self, steps: list[Step]) -> None:
        """``--from-step``/``--to-step`` phải là tên bước có trong bảng bước."""
        names = [step.name for step in steps]
        for label, value in (("--from-step", self._from_step), ("--to-step", self._to_step)):
            if value is not None and value not in names:
                raise ValueError(
                    f"{label} {value!r} không có trong bảng bước (chọn: {', '.join(names)})"
                )
        if (
            self._from_step in names
            and self._to_step in names
            and names.index(self._from_step) > names.index(self._to_step)
        ):
            raise ValueError(
                f"--from-step {self._from_step!r} đứng sau --to-step {self._to_step!r}"
            )

    def _run_steps(self, steps: list[Step], ctx: RunContext) -> _StepRun:
        step_run = _StepRun()
        names = [step.name for step in steps]
        start_index = names.index(self._from_step) if self._from_step else 0
        end_index = names.index(self._to_step) if self._to_step else len(steps) - 1
        stopped = False
        for index, step in enumerate(steps):
            record = {
                "name": step.name,
                "status": StepStatus.NOT_RUN,
                "seconds": 0.0,
                "message": None,
            }
            step_run.records.append(record)
            if index < start_index:
                record["message"] = f"bắt đầu từ bước {self._from_step} (gỡ lỗi)"
                continue
            if index > end_index:
                record["message"] = f"dừng sau bước {self._to_step} (gỡ lỗi)"
                continue
            if stopped:
                continue
            stopped = self._run_one_step(step, ctx, record, step_run)
        return step_run

    def _run_one_step(
        self, step: Step, ctx: RunContext, record: dict, step_run: _StepRun
    ) -> bool:
        """Chạy một bước; trả ``True`` nếu phải dừng các bước sau."""
        if not is_enabled(self._tier, step.name):
            record["status"] = StepStatus.SKIPPED
            record["message"] = self._outside_tier_message(step.name)
            _print(f"{step.name}: skipped ({record['message']})")
            return False

        outcome = execute_step(step, ctx, self._command_runner)
        if outcome is None:
            reason = step_skip_reason(step) or "chưa có code"
            record["status"] = StepStatus.SKIPPED
            record["message"] = reason
            _print(f"{step.name}: skipped ({reason})")
            return False

        code, stdout, stderr, seconds = outcome
        record["seconds"] = seconds
        stop = False
        if code == 0:
            record["status"] = StepStatus.SUCCESS
            if step.optional_followup is not None:
                record["message"] = last_line(stdout)
        elif code == EXIT_SKIP:
            record["status"] = StepStatus.SKIPPED
            record["message"] = last_line(stdout)
        else:
            record["status"] = StepStatus.FAILED
            record["message"] = last_line(stderr) or last_line(stdout) or f"exit code {code}"
            step_run.status = RunStatus.FAILED
            step_run.failed_step = step.name
            step_run.error = record["message"]
            stop = True

        _print(self._format_record(step, record))

        if step.name == FETCH_STEP and record["status"] == StepStatus.SUCCESS:
            if report_says_no_new_data(ctx.raw_dir):
                step_run.no_new_data = True
                stop = True
        return stop

    def _outside_tier_message(self, name: str) -> str:
        """Lý do bước bị bỏ qua vì ngoài danh sách bật của nấc đang làm (Q42)."""
        first = min_tier(name)
        if first is None:
            return f"bước {name} không bật ở nấc {self._tier}"
        return f"bước {name} chỉ bật từ nấc {first}, đang ở nấc {self._tier}"

    @staticmethod
    def _format_record(step: Step, record: dict) -> str:
        line = f"{step.name}: {record['status']}"
        if record["message"]:
            line += f" - {record['message']}"
        return line

    @staticmethod
    def _release_id(
        data_dir: Path, run_id: str, step_run: _StepRun, start
    ) -> str | None:
        published = any(
            record["name"] == PUBLISH_STEP and record["status"] == StepStatus.SUCCESS
            for record in step_run.records
        )
        if step_run.status == RunStatus.SUCCESS and published:
            return detect_release_id(data_dir, run_id, since=start.timestamp())
        return None

    @staticmethod
    def _build_summary(
        run_id: str,
        start,
        ctx: RunContext,
        artifacts: Path,
        step_run: _StepRun,
        release_id: str | None,
    ) -> dict:
        parquet = artifacts / ctx.parquet.relative_to(ctx.workspace)
        # The workspace starts with outputs/ml of the last release (3B.3), so train_summary.json
        # is there even when this run never trained; `model` is null unless train ran here.
        trained = any(
            record["name"] == TRAIN_STEP and record["status"] == StepStatus.SUCCESS
            for record in step_run.records
        )
        return {
            "run_id": run_id,
            "started_at": format_time(start),
            "finished_at": format_time(utc_now()),
            "status": step_run.status,
            "release": release_number(ctx.raw_dir),
            "release_id": release_id,
            "failed_step": step_run.failed_step,
            "error": step_run.error,
            "steps": step_run.records,
            "new_data": new_data_rows(ctx.raw_dir),
            "quality": quality_object(artifacts),
            "data": data_object(parquet),
            "model": model_object(artifacts) if trained else None,
        }

    @staticmethod
    def _report(summary: dict, workspace: Path, data_dir: Path) -> None:
        release_id = summary["release_id"]
        tail = f" (release_id {release_id})" if release_id else ""
        _print(f"run {summary['run_id']}: {summary['status']}{tail}")
        _print(f"workspace: {workspace}")
        _print(f"wrote {data_dir / RUN_FILE}")
