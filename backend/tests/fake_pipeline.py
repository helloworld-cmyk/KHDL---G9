"""LẦN CHẠY PIPELINE GIẢ (FAKE) cho test /health và /pipeline/runs, theo khung của plan 3B.4.

Không phải lần chạy thật: run_id, thời gian, số dòng đều bịa; thành phố là FakeCityA/FakeCityB.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

STEPS = ("fetch", "lake_push", "parse", "quality_gate", "build", "eda", "temporal", "graph", "spatial", "train",
         "reload")


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def fake_run(run_id: str, status: str, *, new_data=(), failed_step: str | None = None) -> dict:
    """One run object of plan 3B.4. run_id is YYYYMMDDTHHMMSSZ; the run lasts five minutes."""
    started = datetime.strptime(run_id, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    steps = []
    for name in STEPS:
        if status == "success":
            state = "success"
        elif status == "no_new_data":
            state = "success" if name == "fetch" else "not_run"
        else:
            position, failed_at = STEPS.index(name), STEPS.index(failed_step)
            state = "success" if position < failed_at else ("failed" if position == failed_at else "not_run")
        steps.append({"name": name, "status": state, "seconds": 1.5 if state != "not_run" else 0.0, "message": None})
    success = status == "success"
    return {
        "run_id": run_id, "started_at": _iso(started), "finished_at": _iso(started + timedelta(minutes=5)),
        "status": status, "release": 1, "failed_step": failed_step,
        "error": f"{failed_step} failed" if failed_step else None, "steps": steps,
        "new_data": [{"city": city, "year": year, "layer1_rows": rows} for city, year, rows in new_data],
        "quality": {"files_checked": len(new_data), "files_rejected": 0, "problems": []},
        "data": {"fingerprint": "fake00000000", "rows_clean": 10, "cities": 2, "year_max": 2025} if success else None,
        # "reason" is not in 3B.4 (it comes from train_summary.json): kept and served as written
        "model": {"trained": True, "promoted": True, "model_version": f"hgb-{run_id}", "mae_new": 900.5,
                  "mae_current": None, "reason": "first_model"} if success else None,
    }


def history_runs() -> list[dict]:
    """success, no_new_data, success, then a failed run (the latest)."""
    return [fake_run("20261116T031500Z", "success", new_data=[("FakeCityA", 2025, 70)]),
            fake_run("20261116T034000Z", "no_new_data"),
            fake_run("20261117T031500Z", "success", new_data=[("FakeCityB", 2025, 12)]),
            fake_run("20261117T035000Z", "failed", failed_step="quality_gate")]


def status_files(latest: dict | None, history: list[dict] | None) -> dict[str, bytes]:
    files = {}
    if latest is not None:
        files["pipeline_run.json"] = json.dumps(latest).encode("utf-8")
    if history is not None:
        files["pipeline_history.jsonl"] = "".join(json.dumps(run) + "\n" for run in history).encode("utf-8")
    return files


def write_status(root: Path, latest: dict | None, history: list[dict] | None) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, content in status_files(latest, history).items():
        (root / name).write_bytes(content)
