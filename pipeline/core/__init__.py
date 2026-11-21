"""Tầng lõi: mô hình miền, bảng bước và bộ chạy điều phối pipeline.

Phụ thuộc tầng ``config``, ``utils`` và ``storage``; không bị tầng nào import
ngược lại (trừ ``flow`` facade).
"""

from __future__ import annotations

from .context import RunContext
from .executor import execute_step, run_command
from .protocols import CommandRunner, StepOutcome
from .runner import PipelineRunner
from .steps import Step, build_steps, run_reload_step
from .workspace import prepare_workspace

__all__ = [
    "RunContext",
    "Step",
    "StepOutcome",
    "CommandRunner",
    "build_steps",
    "run_reload_step",
    "execute_step",
    "run_command",
    "prepare_workspace",
    "PipelineRunner",
]
