"""Chạy notebook trong pipeline bằng ``nbclient`` (kế hoạch 6.2 bước A.6).

Phương án dự phòng cho Team 2 và Team 3: thay lệnh module của một bước phân tích
(``eda``, ``temporal``) bằng notebook. Đường dẫn vào/ra truyền qua biến môi trường
``PIPELINE_INPUT`` và ``PIPELINE_OUTPUT`` để notebook không ghi cứng đường dẫn.

``nbclient``/``nbformat`` đã có trong ``requirements.txt``. Notebook lỗi thì bước
trả mã 1 kèm lý do để bộ chạy ghi ``failed`` và dừng các bước sau.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path

from ..config.settings import REPO_ROOT
from ..utils import step_timeout
from .protocols import StepOutcome


@contextmanager
def _temporary_env(values: dict[str, str]):
    """Đặt tạm một số biến môi trường quanh lúc chạy kernel, rồi trả lại như cũ."""
    saved = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, previous in saved.items():
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous


def notebook_path(notebook: str) -> Path:
    """Đường dẫn tuyệt đối tới notebook, tính từ gốc repo khi là đường dẫn tương đối."""
    path = Path(notebook)
    return path if path.is_absolute() else (REPO_ROOT / path)


def _cell_text(cell) -> tuple[str, str]:
    """Gom text stdout/stderr và lý do lỗi từ các output của một cell."""
    stdout, stderr = [], []
    for output in cell.get("outputs", []):
        kind = output.get("output_type")
        if kind == "stream":
            (stderr if output.get("name") == "stderr" else stdout).append(
                output.get("text", "")
            )
        elif kind == "error":
            stderr.append("\n".join(output.get("traceback", [])))
    return "".join(stdout), "".join(stderr)


def run_notebook(notebook: str, input_path: Path, output_path: Path) -> StepOutcome:
    """Chạy ``notebook`` với ``PIPELINE_INPUT``/``PIPELINE_OUTPUT`` đã đặt."""
    try:
        import nbformat
        from nbclient import NotebookClient
        from nbclient.exceptions import CellExecutionError
    except ImportError as exc:  # pragma: no cover - thiếu phụ thuộc môi trường
        return StepOutcome(1, "", f"thiếu nbclient/nbformat: {exc}", 0.0)

    path = notebook_path(notebook)
    if not path.is_file():
        return StepOutcome(1, "", f"không thấy notebook {path}", 0.0)

    output_path.mkdir(parents=True, exist_ok=True)
    # ``PIPELINE_*`` cho đường dẫn vào/ra; ``PYTHONIOENCODING`` để kernel in UTF-8
    # như tiến trình con của ``run_command`` (``child_env``).
    overrides = {
        "PIPELINE_INPUT": str(input_path),
        "PIPELINE_OUTPUT": str(output_path),
        "PYTHONIOENCODING": "utf-8",
    }
    # ``nbclient`` 0.11.0 khai báo ``timeout`` bằng traitlets ``Int``; ``step_timeout``
    # trả ``float`` nên truyền thẳng làm ``NotebookClient`` báo ``TraitError`` khiến
    # bước ``eda`` luôn lỗi. Ép về ``int``; ``None`` giữ nguyên nghĩa "không giới hạn".
    raw_timeout = step_timeout()
    timeout = None if raw_timeout is None else int(raw_timeout)
    start = time.monotonic()
    try:
        with _temporary_env(overrides):
            notebook_node = nbformat.read(path, as_version=4)
            client = NotebookClient(
                notebook_node,
                timeout=timeout,
                resources={"metadata": {"path": str(path.parent)}},
            )
            client.execute()
        seconds = round(time.monotonic() - start, 1)
        stdout = "".join(_cell_text(cell)[0] for cell in notebook_node.cells)
        return StepOutcome(0, stdout, "", seconds)
    except CellExecutionError as exc:
        seconds = round(time.monotonic() - start, 1)
        text = str(exc)
        return StepOutcome(1, "", text, seconds)
    except Exception as exc:  # noqa: BLE001 - kernel/đọc notebook lỗi đều thành bước lỗi
        seconds = round(time.monotonic() - start, 1)
        return StepOutcome(1, "", f"{type(exc).__name__}: {exc}", seconds)
