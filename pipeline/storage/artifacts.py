"""Ghi ``pipeline_run.json``/``pipeline_history.jsonl`` và đẩy trạng thái (3B.4).

``pipeline_history.jsonl`` chỉ nối thêm, không ghi đè. ``push_status`` gọi
``pipeline.release push-status`` nếu module đã có, sai thì chỉ cảnh báo.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from ..config.settings import REPO_ROOT
from ..utils import child_env, last_line, module_available, step_timeout

RUN_FILE = "pipeline_run.json"
HISTORY_FILE = "pipeline_history.jsonl"


def write_artifacts(data_dir: Path, summary: dict) -> None:
    """Ghi đè ``pipeline_run.json`` và nối một dòng vào ``pipeline_history.jsonl``."""
    run_file = data_dir / RUN_FILE
    with open(run_file, "w", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

    history_file = data_dir / HISTORY_FILE
    with open(history_file, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(summary, ensure_ascii=False) + "\n")


def push_status(data_dir: Path) -> None:
    """Gọi ``pipeline.release push-status`` nếu module đã có (3B.3)."""
    if not module_available("pipeline.release"):
        return
    command = [
        sys.executable, "-m", "pipeline.release", "push-status",
        "--data-dir", str(data_dir),
    ]
    timeout = step_timeout()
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
    except subprocess.TimeoutExpired:
        print(f"push-status timed out after {timeout:g}s", file=sys.stderr)
        return
    if completed.returncode != 0:
        reason = (
            last_line(completed.stderr)
            or last_line(completed.stdout)
            or f"exit {completed.returncode}"
        )
        print(f"push-status failed: {reason}", file=sys.stderr)
