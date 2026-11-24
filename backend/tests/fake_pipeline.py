"""LẦN CHẠY PIPELINE GIẢ (FAKE) cho test /health và /pipeline/runs, theo khung của plan 3B.4.

Không phải lần chạy thật: run_id, thời gian, số dòng đều bịa; thành phố là FakeCityA/FakeCityB.
pipeline_run_history() dùng code `pipeline run` thật (pipeline.flow) nhưng mọi bước là bước giả.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from backend.config import PIPELINE_STEPS as STEPS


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
        "status": status, "release": 1, "release_id": run_id if success else None, "failed_step": failed_step,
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


def pipeline_run_history(data_dir: Path) -> list[dict]:
    """Three runs of plan 6.2 (success, no_new_data, failed at quality_gate) written by the real
    runner of `pipeline run` into data_dir, each step body FAKE. Returns pipeline_history.jsonl."""
    from pipeline import flow
    from pipeline.core import runner

    from backend.tests.fake_data import default_rows, fake_traffic

    def ok(ctx):
        return 0, "ok\n", "", 0.0

    def fetch(release, no_new_data, sources):
        def body(ctx):
            ctx.raw_dir.mkdir(parents=True, exist_ok=True)
            (ctx.raw_dir / "crawl_report.json").write_text(json.dumps(
                {"release": {"release": release}, "no_new_data": no_new_data}), encoding="utf-8")
            (ctx.raw_dir / "sources.json").write_text(json.dumps(
                {"origin": "mock-web", "sources": [{"city": city, "file": f"{city}_AADT_2025.geojson",
                                                    "records": rows} for city, rows in sources]}), encoding="utf-8")
            return 0, "fetched\n", "", 0.0
        return body

    def quality_gate(rejected):
        def body(ctx):
            problems = [{"file": "datasets/FakeCountry/FakeCityB/treated/FakeCityB_AADT_2025.geojson",
                         "problems": ["negative AADT in 3 rows"]}] if rejected else []
            (ctx.workspace / "quality_report.json").write_text(json.dumps(
                {"run_id": ctx.run_id, "files_checked": 1, "files_rejected": len(problems), "problems": problems}),
                encoding="utf-8")
            return (1, "", "FakeCityB_AADT_2025.geojson: negative AADT in 3 rows\n", 0.0) if rejected else ok(ctx)
        return body

    def build(ctx):
        folder = ctx.workspace / "harmonized_traffic_data"
        folder.mkdir(parents=True, exist_ok=True)
        fake_traffic(default_rows()).to_parquet(folder / "traffic_clean.parquet", index=False)
        return ok(ctx)

    def train(ctx):
        folder = ctx.workspace / "outputs" / "ml"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "train_summary.json").write_text(json.dumps(
            {"model_version": f"hgb-{ctx.run_id}", "promoted": True, "reason": "first_model", "mae_new": 900.5,
             "mae_current": None}), encoding="utf-8")
        return ok(ctx)

    def publish(ctx):  # what pipeline.release publish leaves on disk: the workspace frozen as a release
        target = ctx.data_dir / "releases" / ctx.run_id
        target.parent.mkdir(parents=True, exist_ok=True)
        ctx.workspace.rename(target)
        os.utime(target)
        return ok(ctx)

    def reload(ctx):
        return 10, "restart the backend\n", "", 0.0

    runs = [("20261124T010000Z", {"fetch": fetch(1, False, [("FakeCityA", 70)]), "quality_gate": quality_gate(False),
                                  "build": build, "train": train, "publish": publish, "reload": reload}),
            ("20261124T020000Z", {"fetch": fetch(1, True, [])}),
            ("20261124T030000Z", {"fetch": fetch(2, False, [("FakeCityB", 12)]), "quality_gate": quality_gate(True)})]
    names = [step.name for step in flow.build_steps()]
    with mock.patch.object(runner, "push_status", lambda data_dir: None):  # no MinIO: status files stay on disk
        for run_id, bodies in runs:
            steps = [flow.Step(name=name, module=None, builtin=bodies.get(name, ok)) for name in names]
            with mock.patch.object(flow, "build_steps", return_value=steps):
                flow.run(data_dir, run_id=run_id, tier=flow.Tier.A2)
    lines = (data_dir / "pipeline_history.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]
