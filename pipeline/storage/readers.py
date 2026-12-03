"""Đọc file trạng thái do các bước ghi ra và lắp các đối tượng của 3B.4.

Toàn bộ là hàm thuần trên đường dẫn: không tác dụng phụ, dễ test riêng và không
phụ thuộc vào bộ chạy.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..config.settings import REL_ML_OUTPUT, TRAIN_SUMMARY_FILE, YEAR_RE
from ..config.statuses import RunStatus
from ..utils import file_fingerprint, read_json
from .artifacts import HISTORY_FILE

__all__ = [
    "report_says_no_new_data",
    "release_number",
    "new_data_rows",
    "quality_object",
    "data_object",
    "model_object",
    "latest_published_release",
    "run_history",
    "detect_release_id",
]


def _as_year(value: object) -> int | None:
    """Ép ``year`` về ``int``; trả ``None`` nếu thiếu hoặc không hợp lệ.

    ``bool`` là ``int`` trong Python nên bị loại riêng để tránh ``True`` thành 1.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def report_says_no_new_data(raw_dir: Path) -> bool:
    """``crawl_report.json`` có ``no_new_data: true`` thì dừng, không xuất bản (3B.3)."""
    report = read_json(raw_dir / "crawl_report.json")
    return bool(isinstance(report, dict) and report.get("no_new_data") is True)


def release_number(raw_dir: Path) -> int | None:
    """``release.release`` trong ``crawl_report.json`` (3B.4)."""
    report = read_json(raw_dir / "crawl_report.json")
    if not isinstance(report, dict):
        return None
    release = report.get("release")
    if isinstance(release, dict):
        release = release.get("release")
    return release if isinstance(release, int) and not isinstance(release, bool) else None


def new_data_rows(raw_dir: Path) -> list[dict]:
    """``new_data`` đếm từ ``<D>/raw/<run_id>/sources.json`` (3B.4)."""
    document = read_json(raw_dir / "sources.json")
    if isinstance(document, dict):
        sources = document.get("sources", [])
    elif isinstance(document, list):
        sources = document
    else:
        return []

    rows = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        city = source.get("city") or source.get("city_name")
        year = _as_year(source.get("year"))
        if year is None:
            name = source.get("file") or source.get("path") or source.get("filename") or ""
            match = YEAR_RE.search(str(name))
            year = int(match.group(1)) if match else None
        if city is None or year is None:
            continue
        count = source.get("layer1_rows")
        if count is None:
            count = source.get("records")
        if count is None:
            count = source.get("n_records")
        if count is None:
            count = source.get("rows")
        rows.append({"city": city, "year": int(year), "layer1_rows": count})
    return rows


def quality_object(workspace: Path) -> dict | None:
    """Phần ``quality`` của lần chạy, lấy từ ``<W>/quality_report.json`` (3B.4).

    Trả ``None`` khi lần chạy chưa tới bước ``quality_gate`` (chưa có file), cho
    khớp hợp đồng — giống ``data``/``model``, ``null`` khi chưa tới bước đó.
    """
    report = read_json(workspace / "quality_report.json")
    if not isinstance(report, dict):
        return None
    quality = {"files_checked": 0, "files_rejected": 0, "problems": []}
    for key in ("files_checked", "files_rejected", "problems"):
        if key in report:
            quality[key] = report[key]
    return quality


def data_object(parquet: Path) -> dict | None:
    """Phần ``data``: fingerprint và vài số đếm từ ``traffic_clean.parquet`` (3B.4)."""
    if not parquet.is_file():
        return None
    result = {
        "fingerprint": file_fingerprint(parquet),
        "rows_clean": None,
        "cities": None,
        "year_max": None,
    }
    try:
        import pandas as pd

        frame = pd.read_parquet(parquet, columns=["city", "year"])
        result["rows_clean"] = int(len(frame))
        result["cities"] = int(frame["city"].nunique())
        years = pd.to_numeric(frame["year"], errors="coerce").dropna()
        result["year_max"] = int(years.max()) if not years.empty else None
    except Exception:
        pass
    return result


def model_object(workspace: Path) -> dict | None:
    """Phần ``model``, chép từ ``train_summary.json`` (3B.4, 3B.5)."""
    summary = read_json(workspace / REL_ML_OUTPUT / TRAIN_SUMMARY_FILE)
    if not isinstance(summary, dict):
        return None
    return {
        "trained": True,
        "promoted": summary.get("promoted"),
        "model_version": summary.get("model_version"),
        "mae_new": summary.get("mae_new"),
        "mae_current": summary.get("mae_current"),
    }


def latest_published_release(data_dir: Path) -> str | None:
    """``release_id`` của dòng ``success`` cuối cùng có release trong ``pipeline_history.jsonl``."""
    history = data_dir / HISTORY_FILE
    if not history.is_file():
        return None
    latest = None
    with open(history, encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("status") == RunStatus.SUCCESS and entry.get("release_id"):
                latest = entry["release_id"]
    return latest


def run_history(data_dir: Path) -> list[dict]:
    """Các dòng hợp lệ của ``pipeline_history.jsonl``, theo thứ tự ghi."""
    history = data_dir / HISTORY_FILE
    if not history.is_file():
        return []
    entries = []
    with open(history, encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("run_id"):
                entries.append(entry)
    return entries


def detect_release_id(
    data_dir: Path, run_id: str, since: float | None = None
) -> str:
    """``release_id`` = ``run_id``, trùng thì thêm hậu tố ``-2``, ``-3`` (3B.1).

    ``since`` (epoch giây) bỏ qua thư mục cũ hơn thời điểm bắt đầu lần chạy, để
    không nhặt nhầm ``<run_id>-2`` còn lại từ lần chạy trước khi trùng ``run_id``.
    """
    releases = data_dir / "releases"
    best = None
    if releases.is_dir():
        for path in releases.iterdir():
            if not path.is_dir():
                continue
            name = path.name
            if name == run_id:
                suffix = 1
            elif name.startswith(run_id + "-") and name[len(run_id) + 1:].isdigit():
                suffix = int(name[len(run_id) + 1:])
            else:
                continue
            if since is not None:
                try:
                    if path.stat().st_mtime < since:
                        continue
                except OSError:
                    continue
            if best is None or suffix > best[0]:
                best = (suffix, name)
    return best[1] if best else run_id
