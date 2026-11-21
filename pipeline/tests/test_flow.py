"""Test cho `pipeline.flow` và `pipeline.__main__` (DU-0.1).

Chạy: python -m unittest discover -s pipeline/tests -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline import __main__ as pipeline_main  # noqa: E402
from pipeline import flow  # noqa: E402


def fake_step(name: str, code: int, message: str) -> flow.Step:
    "Script giả trả mã thoát `code` và in `message`."
    script = f"import sys; print({message!r}); sys.exit({code})"
    return flow.Step(name=name, module=None, command=lambda c, s=script: [sys.executable, "-c", s])


def run_with_steps(steps: list[flow.Step], data_dir: Path, run_id: str | None = None) -> dict:
    with mock.patch.object(flow, "build_steps", return_value=steps):
        return flow.run(data_dir, run_id=run_id)


class StepTableTests(unittest.TestCase):
    def test_names_and_order_match_plan(self):
        ctx = flow.RunContext(Path("/tmp/D"), "20261120T000000Z", Path("/tmp/D/workspace/ID"), "http://x")
        names = [step.name for step in flow.build_steps()]
        self.assertEqual(names, [
            "fetch", "lake_push", "parse", "quality_gate", "build",
            "eda", "temporal", "graph", "spatial", "train", "publish", "reload",
        ])
        # Bước cuối là builtin reload (không phải module).
        self.assertIsNone(flow.build_steps()[-1].module)
        self.assertIsNotNone(flow.build_steps()[-1].builtin)

    def test_fetch_command_flags(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "http://mw:8765")
        fetch = next(s for s in flow.build_steps() if s.name == "fetch")
        command = fetch.command(ctx)
        self.assertIn("--origin", command)
        self.assertEqual(command[command.index("--origin") + 1], "mock-web")
        self.assertIn("--all-years", command)
        self.assertIn("--delay", command)
        self.assertEqual(command[command.index("--base-url") + 1], "http://mw:8765")
        self.assertIn("--no-ack", next(s for s in flow.build_steps() if s.name == "parse").command(ctx))

    def test_spatial_command_matches_plan(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        spatial = next(s for s in flow.build_steps() if s.name == "spatial")
        command = spatial.command(ctx)
        self.assertEqual(command[command.index("--cities") + 1:command.index("--cities") + 3], ["London", "Madrid"])
        self.assertEqual(command[command.index("--year") + 1], "2025")


class ExitCodeTests(unittest.TestCase):
    def test_zero_is_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([fake_step("ok", 0, "done")], Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SUCCESS)
        self.assertIsNone(summary["failed_step"])
        self.assertIsNone(summary["release_id"])

    def test_ten_is_skipped_and_run_continues(self):
        steps = [fake_step("a", 10, "lý do bỏ qua"), fake_step("b", 0, "ok")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
        self.assertEqual(summary["steps"][0]["message"], "lý do bỏ qua")
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SUCCESS)

    def test_other_code_stops_and_marks_not_run(self):
        steps = [fake_step("a", 1, "boom"), fake_step("b", 0, "ok")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.FAILED)
        self.assertEqual(summary["failed_step"], "a")
        self.assertEqual(summary["error"], "boom")
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.FAILED)
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.NOT_RUN)

    def test_failure_prefers_stderr_reason(self):
        script = "import sys; print('progress'); print('real error', file=sys.stderr); sys.exit(1)"
        step = flow.Step(
            name="bad", module=None, command=lambda c, s=script: [sys.executable, "-c", s]
        )
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.FAILED)
        self.assertEqual(summary["error"], "real error")

    def test_missing_module_is_skipped(self):
        step = flow.Step(name="ghost", module="definitely.not.a.module")
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)


class ReloadStepTests(unittest.TestCase):
    def test_reload_prints_command_and_returns_skip(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        code, stdout, stderr, seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, flow.EXIT_SKIP)
        self.assertIn("restart backend", stdout)
        self.assertEqual(seconds, 0.0)


class NoNewDataTests(unittest.TestCase):
    def test_no_new_data_stops_without_release(self):
        def fake_fetch(ctx: flow.RunContext):
            ctx.raw_dir.mkdir(parents=True, exist_ok=True)
            (ctx.raw_dir / "crawl_report.json").write_text(
                json.dumps({"release": {"release": 1}, "no_new_data": True}), encoding="utf-8"
            )
            return 0, "no new data\n", "", 0.0

        steps = [
            flow.Step(name="fetch", module=None, builtin=fake_fetch),
            fake_step("train", 0, "should not run"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.NO_NEW_DATA)
        self.assertEqual(summary["release"], 1)
        self.assertIsNone(summary["release_id"])
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SUCCESS)
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.NOT_RUN)


class ArtifactTests(unittest.TestCase):
    def test_run_json_written_and_history_appended(self):
        steps = [fake_step("ok", 0, "done")]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            run_with_steps(steps, data_dir, "R0")
            run_with_steps(steps, data_dir, "R1")

            run_file = data_dir / "pipeline_run.json"
            history = data_dir / "pipeline_history.jsonl"
            self.assertTrue(run_file.is_file())
            self.assertTrue(history.is_file())
            self.assertEqual(run_file.read_text(encoding="utf-8").count("run_id"), 1)

            lines = [ln for ln in history.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["run_id"], "R0")
            self.assertEqual(json.loads(lines[1])["run_id"], "R1")
            self.assertEqual(set(json.loads(lines[-1])), {
                "run_id", "started_at", "finished_at", "status", "release", "release_id",
                "failed_step", "error", "steps", "new_data", "quality", "data", "model",
            })

    def test_prepare_copies_metadata_and_latest_release(self):
        steps = [fake_step("ok", 0, "done")]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            for release, marker in (("R1", "old"), ("R2", "new")):
                (data_dir / "releases" / release / "datasets").mkdir(parents=True)
                (data_dir / "releases" / release / "datasets" / "city.txt").write_text(marker)
                (data_dir / "releases" / release / "outputs" / "ml").mkdir(parents=True)
                (data_dir / "releases" / release / "outputs" / "ml" / "model.txt").write_text(marker)
            (data_dir / "pipeline_history.jsonl").write_text(
                "\n".join([
                    json.dumps({"status": "success", "release_id": "R1"}),
                    json.dumps({"status": "failed", "release_id": None}),
                    json.dumps({"status": "success", "release_id": "R2"}),
                ]) + "\n",
                encoding="utf-8",
            )
            summary = run_with_steps(steps, data_dir, "R0")

            workspace = data_dir / "workspace" / "R0"
            self.assertEqual((workspace / "datasets" / "city.txt").read_text(), "new")
            self.assertEqual((workspace / "outputs" / "ml" / "model.txt").read_text(), "new")
            self.assertTrue((workspace / "assets" / "cities_metadata.csv").is_file())
            self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)


class ReleaseNumberTests(unittest.TestCase):
    "release_number đọc đúng cả hai dạng release trong crawl_report.json (3B.4)."

    def _raw(self, tmp: str, payload: dict) -> Path:
        raw = Path(tmp) / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "crawl_report.json").write_text(json.dumps(payload), encoding="utf-8")
        return raw

    def test_flat_int(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(flow.release_number(self._raw(tmp, {"release": 1})), 1)

    def test_nested_int(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = self._raw(tmp, {"release": {"release": 1}})
            self.assertEqual(flow.release_number(raw), 1)

    def test_missing_release_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = self._raw(tmp, {"release": {"other": 1}})
            self.assertIsNone(flow.release_number(raw))

    def test_bool_is_not_a_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = self._raw(tmp, {"release": True})
            self.assertIsNone(flow.release_number(raw))


class DetectReleaseIdTests(unittest.TestCase):
    "detect_release_id xử lý hậu tố -2/-3 và bỏ thư mục cũ trước `since` (3B.1)."

    def _releases(self, tmp: str, *names: str) -> Path:
        base = Path(tmp) / "releases"
        for name in names:
            (base / name).mkdir(parents=True)
        return base

    def test_no_releases_dir_returns_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(flow.detect_release_id(Path(tmp), "R1"), "R1")

    def test_existing_base_dir_returns_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._releases(tmp, "R1")
            self.assertEqual(flow.detect_release_id(Path(tmp), "R1"), "R1")

    def test_collision_adds_suffix_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._releases(tmp, "R1", "R1-2")
            self.assertEqual(flow.detect_release_id(Path(tmp), "R1"), "R1-2")

    def test_highest_suffix_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._releases(tmp, "R1", "R1-2", "R1-3")
            self.assertEqual(flow.detect_release_id(Path(tmp), "R1"), "R1-3")

    def test_other_run_ids_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._releases(tmp, "R2", "R2-2", "R10")
            self.assertEqual(flow.detect_release_id(Path(tmp), "R1"), "R1")

    def test_stale_dirs_before_since_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._releases(tmp, "R1", "R1-2")
            old = 1_000_000.0
            for name in ("R1", "R1-2"):
                os.utime(base / name, (old, old))
            (base / "R1-3").mkdir()
            os.utime(base / "R1-3", (2_000_000.0, 2_000_000.0))
            self.assertEqual(
                flow.detect_release_id(Path(tmp), "R1", since=1_500_000.0), "R1-3"
            )

    def test_only_stale_dirs_falls_back_to_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._releases(tmp, "R1", "R1-2")
            old = 1_000_000.0
            for name in ("R1", "R1-2"):
                os.utime(base / name, (old, old))
            self.assertEqual(
                flow.detect_release_id(Path(tmp), "R1", since=2_000_000.0), "R1"
            )


class CliTests(unittest.TestCase):
    def test_run_subcommand(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(flow, "build_steps", return_value=[fake_step("ok", 0, "done")]):
                code = pipeline_main.main(["run", "--data-dir", tmp])
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "pipeline_run.json").is_file())


if __name__ == "__main__":
    unittest.main()
