"""Chạy một bước: lệnh ngoài qua ``subprocess``, hàm ``builtin`` trong tiến trình,
hoặc notebook qua ``nbclient``.

``execute_step`` nhận ``CommandRunner`` để thay được khi test; mặc định là
``run_command`` chạy trong gốc repo và đo thời gian (3B.3).
"""

from __future__ import annotations

import subprocess
import time

from ..config.settings import EXIT_SKIP, REPO_ROOT
from ..utils import child_env, module_available, step_timeout
from .context import RunContext
from .notebook import notebook_path, run_notebook
from .protocols import CommandRunner, StepOutcome
from .steps import Step

# Mã thoát khi bước bị cắt vì quá hạn (khác 0 và ``EXIT_SKIP`` để bộ chạy
# đánh dấu ``failed`` kèm lý do thay vì treo vô hạn).
_EXIT_TIMEOUT = 1


def _decode(value: bytes | str | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def run_command(command: list[str]) -> StepOutcome:
    """Chạy lệnh con trong gốc repo, gom stdout/stderr, đo số giây.

    Lệnh bị cắt nếu vượt ``PIPELINE_STEP_TIMEOUT`` (mặc định
    ``STEP_TIMEOUT_SECONDS``); khi đó trả mã khác 0 cùng lý do trong ``stderr``
    để bộ chạy ghi ``failed`` thay vì treo cả lần chạy.
    """
    timeout = step_timeout()
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=child_env(),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        seconds = round(time.monotonic() - start, 1)
        stdout = _decode(exc.stdout)
        stderr = _decode(exc.stderr)
        reason = f"quá hạn {timeout:g}s, đã cắt bước"
        stderr = f"{stderr}\n{reason}" if stderr else reason
        return StepOutcome(_EXIT_TIMEOUT, stdout, stderr, seconds)
    seconds = round(time.monotonic() - start, 1)
    return StepOutcome(
        completed.returncode, completed.stdout, completed.stderr, seconds
    )


def step_skip_reason(step: Step) -> str | None:
    """Lý do bước chưa chạy được (chưa có code); ``None`` nếu bước có thể chạy."""
    if step.notebook is not None:
        if not notebook_path(step.notebook).is_file():
            return f"chưa có notebook {step.notebook}"
        return None
    if step.module is not None and not module_available(step.module):
        return f"chưa có module {step.module}"
    return None


def execute_step(
    step: Step, ctx: RunContext, run: CommandRunner = run_command
) -> StepOutcome | None:
    """Chạy ``step``; trả ``None`` nếu bước chưa có code (để ghi ``skipped``)."""
    if step.notebook is not None:
        if not notebook_path(step.notebook).is_file():
            return None
        out_dir = ctx.workspace / (step.notebook_output or "outputs")
        return run_notebook(step.notebook, ctx.parquet, out_dir)
    if step.module is not None and not module_available(step.module):
        return None
    if step.prepare is not None:
        start = time.monotonic()
        try:
            reason = step.prepare(ctx)
        except OSError as exc:
            return StepOutcome(1, "", str(exc), round(time.monotonic() - start, 1))
        if reason:
            return StepOutcome(EXIT_SKIP, reason, "", round(time.monotonic() - start, 1))
    if step.builtin is not None:
        return step.builtin(ctx)
    outcome = run(step.command(ctx))
    for followup, allow_skip in ((step.followup, False), (step.optional_followup, True)):
        if outcome.code != 0:
            break
        if followup is None:
            continue
        result = run(followup(ctx))
        code = 0 if allow_skip and result.code == EXIT_SKIP else result.code
        outcome = StepOutcome(
            code, f"{outcome.stdout}\n{result.stdout}",
            f"{outcome.stderr}\n{result.stderr}", round(outcome.seconds + result.seconds, 1),
        )
    return outcome
