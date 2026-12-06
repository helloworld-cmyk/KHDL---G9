"""Test cho `pipeline.flow` và `pipeline.__main__` (DU-0.1).

Chạy: python -m unittest discover -s pipeline/tests -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline import __main__ as pipeline_main  # noqa: E402
from pipeline import flow  # noqa: E402
from pipeline.core import steps as step_table  # noqa: E402
from pipeline.core import workspace as flow_workspace  # noqa: E402


def fake_step(name: str, code: int, message: str) -> flow.Step:
    "Script giả trả mã thoát `code` và in `message`."
    script = f"import sys; print({message!r}); sys.exit({code})"
    return flow.Step(name=name, module=None, command=lambda c, s=script: [sys.executable, "-c", s])


def run_with_steps(
    steps: list[flow.Step],
    data_dir: Path,
    run_id: str | None = None,
    tier: flow.Tier = flow.Tier.A2,
) -> dict:
    with mock.patch.object(flow, "build_steps", return_value=steps):
        return flow.run(data_dir, run_id=run_id, tier=tier)


class StepTableTests(unittest.TestCase):
    def test_names_and_order_match_plan(self):
        ctx = flow.RunContext(Path("/tmp/D"), "20261120T000000Z", Path("/tmp/D/workspace/ID"), "http://x")
        names = [step.name for step in flow.build_steps()]
        self.assertEqual(names, [
            "fetch", "lake_push", "parse", "quality_gate", "build", "city_context", "station_review",
            "eda", "temporal", "graph", "spatial", "train", "bottleneck", "network_aadt", "publish", "reload",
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

    def test_city_context_command_uses_local_snapshots_and_workspace_paths(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        step = next(s for s in flow.build_steps() if s.name == "city_context")
        self.assertEqual(step.module, "context_crawl")
        self.assertEqual(step.command(ctx), [
            sys.executable, "-m", "context_crawl", "build",
            "--external", str(ctx.data_dir / "external"),
            "--input", str(ctx.parquet),
            "--output", str(ctx.workspace / "outputs" / "context" / "city_year_context.csv"),
            "--series", str(step_table.CITY_INDEX),
        ])

    def test_city_context_without_city_index_runs_without_series(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        step = next(s for s in flow.build_steps() if s.name == "city_context")
        with mock.patch.object(step_table, "CITY_INDEX", Path("/missing/chi_so_thanh_pho_nam.csv")):
            self.assertNotIn("--series", step.command(ctx))

    def test_station_review_command_uses_workspace_paths(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        step = next(s for s in flow.build_steps() if s.name == "station_review")
        self.assertEqual(step.module, "assets.station_review")
        self.assertEqual(step.command(ctx), [
            sys.executable, "-m", "assets.station_review",
            "--input", str(ctx.parquet),
            "--output", str(ctx.workspace / "outputs" / "quality"),
        ])

    def test_spatial_command_matches_plan(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        spatial = next(s for s in flow.build_steps() if s.name == "spatial")
        command = spatial.command(ctx)
        self.assertEqual(command[command.index("--cities") + 1:command.index("--cities") + 3], ["London", "Madrid"])
        self.assertEqual(command[command.index("--year") + 1], "2025")

    def test_graph_command_default_and_env_source(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        graph = next(s for s in flow.build_steps() if s.name == "graph")
        with mock.patch.dict(os.environ, {"PIPELINE_GRAPH_SOURCE": ""}):
            command = graph.command(ctx)
        self.assertEqual(command[command.index("--graph-source") + 1], str(ctx.data_dir / "network" / "graph"))
        with mock.patch.dict(os.environ, {"PIPELINE_GRAPH_SOURCE": "data/network/features"}):
            command = graph.command(ctx)
        self.assertEqual(command[command.index("--graph-source") + 1], "data/network/features")

    def test_eda_uses_notebook_when_env_set(self):
        with mock.patch.dict(os.environ, {"PIPELINE_NOTEBOOK_EDA": "assets/eda.ipynb"}):
            eda = next(s for s in flow.build_steps() if s.name == "eda")
        self.assertEqual(eda.notebook, "assets/eda.ipynb")
        self.assertEqual(eda.notebook_output, "outputs/eda")
        self.assertIsNone(eda.module)


class TierSelectionTests(unittest.TestCase):
    "Chỉ chạy bước bật ở nấc đang làm; bước ngoài danh sách ghi skipped (Q42)."

    def test_2a_list_matches_plan(self):
        self.assertEqual(
            set(flow.enabled_steps(flow.Tier.A2)),
            {"fetch", "parse", "quality_gate", "build", "city_context", "station_review",
             "train", "bottleneck", "network_aadt", "publish", "reload"},
        )

    def test_analysis_steps_start_at_2b(self):
        a2 = flow.enabled_steps(flow.Tier.A2)
        b2 = flow.enabled_steps(flow.Tier.B2)
        for name in ("eda", "temporal", "graph", "spatial"):
            self.assertNotIn(name, a2)
            self.assertIn(name, b2)

    def test_lake_push_starts_at_2c(self):
        self.assertNotIn("lake_push", flow.enabled_steps(flow.Tier.B2))
        self.assertIn("lake_push", flow.enabled_steps(flow.Tier.C2))

    def test_tiers_are_nested(self):
        # Nấc sau chỉ thêm vào: A2 ⊆ B2 ⊆ C2.
        a2 = flow.enabled_steps("2a")
        b2 = flow.enabled_steps("2b")
        c2 = flow.enabled_steps("2c")
        self.assertTrue(a2 <= b2)
        self.assertTrue(b2 <= c2)

    def test_every_step_belongs_to_a_tier(self):
        # Thêm bước vào bảng 3B.3 mà quên khai nấc thì bước đó bị skipped im lặng
        # ở mọi nấc; test này buộc phải gán nấc cho mọi bước.
        self.assertEqual(
            {s.name for s in flow.build_steps()},
            set().union(*flow.TIER_STEPS.values()),
        )

    def test_helpers_accept_string_tier(self):
        self.assertEqual(flow.enabled_steps("2a"), flow.enabled_steps(flow.Tier.A2))
        self.assertEqual(flow.as_tier("2b"), flow.Tier.B2)
        self.assertTrue(flow.is_enabled("2b", "eda"))
        self.assertFalse(flow.is_enabled("2a", "eda"))

    def test_skip_reason_names_the_starting_tier(self):
        step = flow.Step(name="eda", module=None, builtin=lambda c: (0, "ok\n", "", 0.0))
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0", tier=flow.Tier.A2)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
        self.assertEqual(
            summary["steps"][0]["message"],
            "bước eda chỉ bật từ nấc 2b, đang ở nấc 2a",
        )

    def test_skip_reason_for_step_outside_all_tiers(self):
        step = flow.Step(
            name="ghost_step", module=None, builtin=lambda c: (0, "ok\n", "", 0.0)
        )
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0", tier=flow.Tier.C2)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
        self.assertEqual(
            summary["steps"][0]["message"],
            "bước ghost_step không bật ở nấc 2c",
        )

    def test_out_of_tier_step_is_skipped_even_if_module_exists(self):
        # assets.spatial_analysis có trên master nhưng thiếu đầu vào ở 2A nên sẽ
        # trả mã 1 nếu chạy; danh sách nấc phải chặn trước khi chạy.
        calls = []

        def fake_run(command):
            calls.append(command)
            return 1, "", "boom", 0.0

        step = flow.Step(
            name="spatial",
            module="assets.spatial_analysis",
            command=lambda c: [sys.executable, "-c", "raise SystemExit(1)"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            runner = flow.PipelineRunner(
                Path(tmp),
                "R0",
                step_factory=lambda: [step],
                command_runner=fake_run,
                tier=flow.Tier.A2,
            )
            summary = runner.run()
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
        self.assertIn("2b", summary["steps"][0]["message"])
        self.assertEqual(calls, [])

    def test_same_step_runs_from_2b(self):
        step = flow.Step(
            name="spatial", module=None, builtin=lambda c: (0, "ok\n", "", 0.0)
        )
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0", tier=flow.Tier.B2)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SUCCESS)

    def test_parse_tier_invalid(self):
        with self.assertRaises(ValueError):
            flow.parse_tier("9z")

    def test_current_tier_from_env(self):
        with mock.patch.dict(os.environ, {"PIPELINE_TIER": "2b"}):
            self.assertEqual(flow.current_tier(), flow.Tier.B2)

    def test_current_tier_default_without_env(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("PIPELINE_TIER", None)
            self.assertEqual(flow.current_tier(), flow.Tier.A2)

    def test_cli_passes_resolved_tier(self):
        with mock.patch.object(
            flow, "run", return_value={"status": flow.RunStatus.SUCCESS}
        ) as fake:
            code = pipeline_main.main(["run", "--data-dir", "/tmp/D", "--tier", "2b"])
        self.assertEqual(code, 0)
        self.assertEqual(flow.parse_tier(fake.call_args.kwargs["tier"]), flow.Tier.B2)

    def test_cli_invalid_env_tier_exits_2(self):
        with mock.patch.dict(os.environ, {"PIPELINE_TIER": "9z"}):
            code = pipeline_main.main(["run", "--data-dir", "/tmp/D"])
        self.assertEqual(code, 2)


class ExitCodeTests(unittest.TestCase):
    def test_zero_is_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([fake_step("build", 0, "done")], Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SUCCESS)
        self.assertIsNone(summary["failed_step"])
        self.assertIsNone(summary["release_id"])

    def test_ten_is_skipped_and_run_continues(self):
        steps = [fake_step("parse", 10, "lý do bỏ qua"), fake_step("build", 0, "ok")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
        self.assertEqual(summary["steps"][0]["message"], "lý do bỏ qua")
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SUCCESS)

    def test_city_context_without_snapshots_is_skipped_and_train_runs(self):
        step = next(s for s in flow.build_steps() if s.name == "city_context")
        steps = [step, fake_step("train", 0, "trained")]
        cases = ((False, "no external data directory"), (True, "no context snapshot"))
        for create_external, message in cases:
            with self.subTest(create_external=create_external), tempfile.TemporaryDirectory() as tmp:
                data_dir = Path(tmp)
                if create_external:
                    (data_dir / "external").mkdir()
                summary = run_with_steps(steps, data_dir, "R0")
                self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
                self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
                self.assertIn(message, summary["steps"][0]["message"])
                self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SUCCESS)
                self.assertFalse((data_dir / "workspace" / "R0" / "outputs" / "context").exists())

    def test_bottleneck_without_n0_is_skipped_and_publish_runs(self):
        step = next(s for s in flow.build_steps() if s.name == "bottleneck")
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            summary = run_with_steps([step, fake_step("publish", 0, "published")], data_dir, "R0")
            self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
            self.assertIn("missing N0 directory", summary["steps"][0]["message"])
            self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SUCCESS)

            (data_dir / "network").mkdir()
            summary = run_with_steps([step], data_dir, "R1")
            self.assertIn("oslo_nodes.parquet", summary["steps"][0]["message"])

    def test_bottleneck_stages_hourly_snapshots_and_calls_module(self):
        step = next(s for s in flow.build_steps() if s.name == "bottleneck")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            ctx = flow.RunContext(data_dir, "R0", data_dir / "workspace" / "R0", "u")
            network = data_dir / "network"
            network.mkdir(parents=True)
            for city in step_table.FIRST_WAVE_CITIES:
                for kind in ("edges", "nodes"):
                    (network / f"{city.lower()}_{kind}.parquet").touch()
            reference = root / "outputs" / "bottleneck"
            (reference / "sources").mkdir(parents=True)
            (reference / "capacity_table.csv").touch()
            (reference / "sources" / "osm_rivers.geojson").touch()
            with mock.patch.object(step_table, "REPO_ROOT", root):
                result = flow.execute_step(step, ctx, mock.Mock(side_effect=AssertionError))
                self.assertEqual(result.code, flow.EXIT_SKIP)
                self.assertIn("hourly_sample.csv", result.stdout)
                for name in step_table.BOTTLENECK_HOURLY.values():
                    source = root / "datasets" / name
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_text("source", encoding="utf-8")
                target = ctx.workspace / "datasets" / step_table.BOTTLENECK_HOURLY["--hourly-oslo"]
                target.parent.mkdir(parents=True)
                target.write_text("workspace", encoding="utf-8")
                run = mock.Mock(return_value=flow.StepOutcome(0, "done", "", 0.0))
                self.assertEqual(flow.execute_step(step, ctx, run).code, 0)

            command = run.call_args.args[0]
            self.assertEqual(command[:3], [sys.executable, "-m", "assets.bottleneck"])
            self.assertEqual(command[command.index("--output") + 1], str(ctx.workspace / "outputs/bottleneck"))
            self.assertEqual(command[command.index("--network") + 1], str(network))
            for flag, name in step_table.BOTTLENECK_HOURLY.items():
                snapshot = ctx.workspace / "datasets" / name
                self.assertEqual(command[command.index(flag) + 1], str(snapshot))
                self.assertEqual(snapshot.read_text(encoding="utf-8"), "workspace" if snapshot == target else "source")

    def test_network_aadt_requires_all_edge_files_before_cqr(self):
        step = next(s for s in flow.build_steps() if s.name == "network_aadt")
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            network = data_dir / "network"
            network.mkdir()
            for city in (*step_table.FIRST_WAVE_CITIES, "Paris", "Madrid", "Rennes"):
                (network / f"{city.lower()}_edges.parquet").touch()
            summary = run_with_steps([step, fake_step("publish", 0, "published")], data_dir, "R0")
            self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)
            self.assertIn("london_edges.parquet", summary["steps"][0]["message"])
            self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SUCCESS)

    def test_network_aadt_uses_current_model_and_runs_cqr_prediction_then_f8_m3(self):
        step = next(s for s in flow.build_steps() if s.name == "network_aadt")
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            ctx = flow.RunContext(data_dir, "R0", data_dir / "workspace" / "R0", "u")
            network = data_dir / "network"
            network.mkdir()
            for city in step_table.F1_CITIES:
                (network / f"{city.lower()}_edges.parquet").touch()
            run = mock.Mock()
            missing = flow.execute_step(step, ctx, run)
            self.assertEqual(missing.code, flow.EXIT_SKIP)
            self.assertIn("test_locations.csv", missing.stdout)
            run.assert_not_called()

            ctx.parquet.parent.mkdir(parents=True)
            ctx.parquet.write_bytes(b"current data")
            version = flow.file_fingerprint(ctx.parquet)
            ml_dir = ctx.workspace / "outputs" / "ml"
            ml_dir.mkdir(parents=True)
            (ml_dir / "model_pipeline.joblib").touch()
            (ml_dir / "test_locations.csv").touch()
            summary = {"model_version": "hgb-test", "data_version": version, "promoted": False}
            (ml_dir / "train_summary.json").write_text(json.dumps(summary), encoding="utf-8")
            schema = {"model_version": "hgb-test", "data_version": "old-data"}
            schema_path = ml_dir / "model_schema.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            retained = flow.execute_step(step, ctx, run)
            self.assertEqual(retained.code, flow.EXIT_SKIP)
            self.assertIn(f"F1 needs {version}", retained.stdout)
            run.assert_not_called()

            schema["data_version"] = version
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            run.side_effect = [
                flow.StepOutcome(0, "cqr", "", 1),
                flow.StepOutcome(0, "predict", "", 2),
                flow.StepOutcome(0, "f8_m3 ok", "", 3),
            ]
            outcome = flow.execute_step(step, ctx, run)
            self.assertEqual((outcome.code, outcome.seconds), (0, 6))
            cqr, predict, m3 = [call.args[0] for call in run.call_args_list]
            self.assertEqual(cqr, [
                sys.executable, "-m", "assets.f1_cqr", "--data", str(ctx.parquet),
                "--ml-dir", str(ml_dir), "--output-dir", str(ml_dir / "network_aadt"), "--seed", "42",
            ])
            self.assertEqual(predict, [
                sys.executable, "-m", "assets.f1_network", "--cities",
                "Vienna", "Zurich", "Hamburg", "Oslo", "Paris", "Madrid", "Rennes", "London",
                "--network-dir", str(network), "--output-dir", str(ctx.workspace / "outputs" / "network_aadt"),
                "--bundle", str(ml_dir / "network_aadt" / "cqr_model.joblib"),
            ])
            bottleneck = ctx.workspace / "outputs" / "bottleneck"
            self.assertEqual(m3, [
                sys.executable, "-m", "assets.f8_m3",
                "--flows", str(data_dir / "bottleneck" / "paris_node_flows.parquet"),
                "--f1-dir", str(ctx.workspace / "outputs" / "network_aadt"),
                "--k-factor", str(bottleneck / "k_factor.csv"),
                "--cities", "Vienna", "Zurich", "Hamburg", "Oslo", "Madrid", "London", "Rennes",
                "--network", str(network),
                "--capacity", str(REPO_ROOT / "outputs" / "bottleneck" / "capacity_table.csv"),
                "--input", str(ctx.parquet), "--output", str(bottleneck),
            ])

            run.reset_mock(side_effect=True)
            run.return_value = flow.StepOutcome(2, "", "invalid training metadata", 1)
            self.assertEqual(flow.execute_step(step, ctx, run), run.return_value)
            run.assert_called_once_with(cqr)

    def test_network_aadt_preserves_f1_status_when_only_m3_is_skipped(self):
        step = replace(next(s for s in flow.build_steps() if s.name == "network_aadt"), prepare=None)
        success = flow.StepOutcome(0, "ok", "", 1)
        f1_skip = flow.StepOutcome(flow.EXIT_SKIP, "no F1 prediction", "", 2)
        m3_skip = flow.StepOutcome(flow.EXIT_SKIP, "skipped: no Paris flows and no F1 city", "", 3)
        m3_error = flow.StepOutcome(1, "", "f8_m3 error: invalid flows", 3)
        cases = (
            ([success, f1_skip, success], flow.StepStatus.SKIPPED, "no F1 prediction", False),
            ([success, success, m3_skip, success], flow.StepStatus.SUCCESS, m3_skip.stdout, True),
            ([success, success, m3_error], flow.StepStatus.FAILED, m3_error.stderr, True),
        )
        publish = fake_step("publish", 0, "published")
        for results, status, message, runs_m3 in cases:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                run = mock.Mock(side_effect=results)
                summary = flow.PipelineRunner(
                    tmp, run_id="R0", step_factory=lambda: [step, publish],
                    tier=flow.Tier.A2, command_runner=run,
                ).run()
                f1, published = summary["steps"]
                self.assertEqual((f1["status"], f1["message"]), (status, message))
                self.assertEqual(
                    published["status"],
                    flow.StepStatus.NOT_RUN if status == flow.StepStatus.FAILED else flow.StepStatus.SUCCESS,
                )
                self.assertEqual(run.call_count, len(results))
                self.assertEqual(
                    any(call.args[0][2] == "assets.f8_m3" for call in run.call_args_list), runs_m3,
                )

    def test_empty_station_review_is_skipped_and_train_runs(self):
        import pandas as pd

        from assets.station_review import REQUIRED_COLUMNS

        def build(ctx):
            ctx.parquet.parent.mkdir(parents=True)
            pd.DataFrame(columns=REQUIRED_COLUMNS).to_parquet(ctx.parquet, index=False)
            return 0, "", "", 0.0

        review = next(s for s in flow.build_steps() if s.name == "station_review")
        steps = [flow.Step("build", None, builtin=build), review, fake_step("train", 0, "trained")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.SKIPPED)
        self.assertIn("Input parquet has 0 rows", summary["steps"][1]["message"])
        self.assertEqual(summary["steps"][2]["status"], flow.StepStatus.SUCCESS)

    def test_other_code_stops_and_marks_not_run(self):
        steps = [fake_step("parse", 1, "boom"), fake_step("build", 0, "ok")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.FAILED)
        self.assertEqual(summary["failed_step"], "parse")
        self.assertEqual(summary["error"], "boom")
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.FAILED)
        self.assertEqual(summary["steps"][1]["status"], flow.StepStatus.NOT_RUN)

    def test_failure_prefers_stderr_reason(self):
        script = "import sys; print('progress'); print('real error', file=sys.stderr); sys.exit(1)"
        step = flow.Step(
            name="build", module=None, command=lambda c, s=script: [sys.executable, "-c", s]
        )
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps([step], Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.FAILED)
        self.assertEqual(summary["error"], "real error")

    def test_missing_module_is_skipped(self):
        step = flow.Step(name="parse", module="definitely.not.a.module")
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

    def test_no_new_data_does_not_report_the_previous_model(self):
        # The workspace is seeded with outputs/ml of the last release, train_summary.json included.
        def fake_fetch(ctx: flow.RunContext):
            ml = ctx.workspace / "outputs" / "ml"
            ml.mkdir(parents=True, exist_ok=True)
            (ml / "train_summary.json").write_text(
                json.dumps({"promoted": True, "model_version": "hgb-old", "mae_new": 1.0}), encoding="utf-8"
            )
            ctx.raw_dir.mkdir(parents=True, exist_ok=True)
            (ctx.raw_dir / "crawl_report.json").write_text(
                json.dumps({"release": {"release": 1}, "no_new_data": True}), encoding="utf-8"
            )
            return 0, "no new data", "", 0.0

        steps = [flow.Step(name="fetch", module=None, builtin=fake_fetch), fake_step("train", 0, "skip")]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["status"], flow.RunStatus.NO_NEW_DATA)
        self.assertIsNone(summary["model"])

    def test_model_is_reported_when_train_ran(self):
        def fake_train(ctx: flow.RunContext):
            ml = ctx.workspace / "outputs" / "ml"
            ml.mkdir(parents=True, exist_ok=True)
            (ml / "train_summary.json").write_text(
                json.dumps({"promoted": False, "model_version": "hgb-new"}), encoding="utf-8"
            )
            return 0, "trained", "", 0.0

        steps = [flow.Step(name="train", module=None, builtin=fake_train)]
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_with_steps(steps, Path(tmp), "R0")
        self.assertEqual(summary["model"]["model_version"], "hgb-new")
        self.assertTrue(summary["model"]["trained"])


class WorkspacePruneTests(unittest.TestCase):
    def test_only_the_latest_failed_workspace_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            workspaces = data_dir / "workspace"
            (workspaces / "old-stopped").mkdir(parents=True)  # interrupted long ago
            old = time.time() - 2 * 24 * 3600
            os.utime(workspaces / "old-stopped", (old, old))
            (workspaces / "running").mkdir()  # another run still in progress

            run_with_steps([fake_step("build", 1, "broken")], data_dir, "R0")
            self.assertEqual(sorted(p.name for p in workspaces.iterdir()), ["R0", "running"])

            # success without publish (debug run) keeps its outputs
            run_with_steps([fake_step("build", 0, "ok")], data_dir, "R1")
            self.assertEqual(sorted(p.name for p in workspaces.iterdir()), ["R0", "R1", "running"])

            run_with_steps([fake_step("build", 1, "broken")], data_dir, "R2")
            self.assertEqual(sorted(p.name for p in workspaces.iterdir()), ["R1", "R2", "running"])

    def test_published_and_no_new_data_workspaces_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            for run_id in ("P1", "N1"):
                (data_dir / "workspace" / run_id).mkdir(parents=True)
            (data_dir / "pipeline_history.jsonl").write_text(
                json.dumps({"run_id": "P1", "status": "success", "release_id": "P1"}) + "\n"
                + json.dumps({"run_id": "N1", "status": "no_new_data", "release_id": None}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(flow_workspace.prune_workspaces(data_dir), ["N1", "P1"])
            self.assertEqual(list((data_dir / "workspace").iterdir()), [])


class ArtifactTests(unittest.TestCase):
    def test_run_json_written_and_history_appended(self):
        steps = [fake_step("build", 0, "done")]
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
        steps = [fake_step("build", 0, "done")]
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
            with mock.patch("pipeline.core.runner.prune_workspaces", return_value=[]):
                summary = run_with_steps(steps, data_dir, "R0")

            workspace = data_dir / "workspace" / "R0"
            self.assertEqual((workspace / "datasets" / "city.txt").read_text(), "new")
            self.assertEqual((workspace / "outputs" / "ml" / "model.txt").read_text(), "new")
            self.assertTrue((workspace / "assets" / "cities_metadata.csv").is_file())
            self.assertEqual(summary["status"], flow.RunStatus.SUCCESS)

    def test_from_step_seeds_harmonized_data_for_debug_run(self):
        steps = [fake_step("graph", 0, "done")]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            release = data_dir / "releases" / "R1" / "harmonized_traffic_data"
            release.mkdir(parents=True)
            (release / "traffic_clean.parquet").write_bytes(b"parquet")
            (data_dir / "pipeline_history.jsonl").write_text(
                json.dumps({"status": "success", "release_id": "R1"}) + "\n",
                encoding="utf-8",
            )
            with mock.patch.object(flow, "build_steps", return_value=steps),                     mock.patch("pipeline.core.runner.prune_workspaces", return_value=[]):
                flow.run(data_dir, run_id="R0", tier=flow.Tier.B2, from_step="graph")
            seeded = (
                data_dir / "workspace" / "R0" / "harmonized_traffic_data" / "traffic_clean.parquet"
            )
            self.assertEqual(seeded.read_bytes(), b"parquet")

    def test_default_run_does_not_seed_harmonized_data(self):
        steps = [fake_step("build", 0, "done")]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            release = data_dir / "releases" / "R1" / "harmonized_traffic_data"
            release.mkdir(parents=True)
            (release / "traffic_clean.parquet").write_bytes(b"parquet")
            (data_dir / "pipeline_history.jsonl").write_text(
                json.dumps({"status": "success", "release_id": "R1"}) + "\n",
                encoding="utf-8",
            )
            run_with_steps(steps, data_dir, "R0")
            self.assertFalse((data_dir / "workspace" / "R0" / "harmonized_traffic_data").exists())


class PublishedSummaryTests(unittest.TestCase):
    "Sau publish, workspace đã chuyển sang releases/<release_id>: đọc tạo tác ở đó (3B.4)."

    def test_summary_reads_artifacts_from_release_after_publish(self):
        def fake_train(ctx: flow.RunContext):
            (ctx.workspace / "outputs" / "ml").mkdir(parents=True, exist_ok=True)
            (ctx.workspace / "outputs" / "ml" / "train_summary.json").write_text(
                json.dumps({"promoted": True, "model_version": "m1", "mae_new": 1.0, "mae_current": 1.2}),
                encoding="utf-8",
            )
            return 0, "trained", "", 0.0

        def fake_publish(ctx: flow.RunContext):
            workspace = ctx.workspace
            (workspace / "harmonized_traffic_data").mkdir(parents=True, exist_ok=True)
            (workspace / "harmonized_traffic_data" / "traffic_clean.parquet").write_bytes(b"parquet")
            (workspace / "quality_report.json").write_text(
                json.dumps({"files_checked": 3, "files_rejected": 0, "problems": []}),
                encoding="utf-8",
            )
            target = ctx.data_dir / "releases" / ctx.run_id
            target.parent.mkdir(parents=True, exist_ok=True)
            workspace.rename(target)
            os.utime(target)  # bảo đảm mtime không cũ hơn `since` của lần chạy
            return 0, "published\n", "", 0.0

        steps = [flow.Step(name="train", module=None, builtin=fake_train),
                 flow.Step(name="publish", module=None, builtin=fake_publish)]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            summary = run_with_steps(steps, data_dir, "R0")

            self.assertEqual(summary["release_id"], "R0")
            self.assertFalse((data_dir / "workspace" / "R0").exists())
            self.assertEqual(summary["quality"]["files_checked"], 3)
            self.assertIsNotNone(summary["data"])
            self.assertEqual(summary["model"]["model_version"], "m1")
            self.assertTrue(summary["model"]["trained"])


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


class ReloadDockerTests(unittest.TestCase):
    "Nấc 2B: bước reload gọi ``docker compose restart backend`` (3B.3)."

    def test_2b_calls_docker_restart(self):
        ctx = flow.RunContext(
            Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u", tier=flow.Tier.B2
        )
        completed = subprocess.CompletedProcess(
            args=["docker"], returncode=0, stdout="backend restarted\n", stderr=""
        )
        with mock.patch("pipeline.core.steps.subprocess.run", return_value=completed) as run:
            code, stdout, _stderr, seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, 0)
        self.assertIn("backend restarted", stdout)
        self.assertEqual(run.call_args.args[0], ["docker", "compose", "restart", "backend"])
        self.assertGreaterEqual(seconds, 0.0)

    def test_2a_still_prints_command(self):
        ctx = flow.RunContext(Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u")
        code, stdout, _stderr, _seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, flow.EXIT_SKIP)
        self.assertIn("restart backend", stdout)

    def test_2b_without_docker_is_skipped_not_failed(self):
        ctx = flow.RunContext(
            Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u", tier=flow.Tier.B2
        )
        with mock.patch("pipeline.core.steps.subprocess.run", side_effect=FileNotFoundError):
            code, stdout, _stderr, _seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, flow.EXIT_SKIP)
        self.assertIn("docker", stdout)

    def test_2b_docker_error_is_skipped_not_failed(self):
        # Docker có trên máy nhưng daemon/socket không tới được hoặc stack chưa chạy:
        # release đã bất biến nên bước cuối phải bỏ qua, không đánh ``failed`` cả lần chạy.
        ctx = flow.RunContext(
            Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u", tier=flow.Tier.B2
        )
        completed = subprocess.CompletedProcess(
            args=["docker"], returncode=1, stdout="",
            stderr="Cannot connect to the Docker daemon at unix:///var/run/docker.sock.",
        )
        with mock.patch("pipeline.core.steps.subprocess.run", return_value=completed):
            code, stdout, _stderr, _seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, flow.EXIT_SKIP)
        self.assertIn("bỏ qua reload", stdout)

    def test_2b_docker_timeout_is_skipped_not_failed(self):
        ctx = flow.RunContext(
            Path("/tmp/D"), "ID", Path("/tmp/D/workspace/ID"), "u", tier=flow.Tier.B2
        )
        with mock.patch(
            "pipeline.core.steps.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["docker"], timeout=5),
        ):
            code, stdout, _stderr, _seconds = flow.run_reload_step(ctx)
        self.assertEqual(code, flow.EXIT_SKIP)
        self.assertIn("quá hạn", stdout)


class StepWindowTests(unittest.TestCase):
    "--from-step/--to-step giới hạn khoảng bước chạy để gỡ lỗi (6.2 bước A)."

    def _run(self, data_dir, **kwargs):
        steps = [fake_step(name, 0, name) for name in ("eda", "temporal", "graph", "spatial")]
        with mock.patch.object(flow, "build_steps", return_value=steps):
            return flow.run(data_dir, run_id="R0", tier=flow.Tier.B2, **kwargs)

    def test_from_step_marks_earlier_steps_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self._run(Path(tmp), from_step="graph")
        statuses = {r["name"]: r["status"] for r in summary["steps"]}
        self.assertEqual(statuses["eda"], flow.StepStatus.NOT_RUN)
        self.assertEqual(statuses["temporal"], flow.StepStatus.NOT_RUN)
        self.assertEqual(statuses["graph"], flow.StepStatus.SUCCESS)
        self.assertEqual(statuses["spatial"], flow.StepStatus.SUCCESS)

    def test_to_step_marks_later_steps_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self._run(Path(tmp), to_step="temporal")
        statuses = {r["name"]: r["status"] for r in summary["steps"]}
        self.assertEqual(statuses["temporal"], flow.StepStatus.SUCCESS)
        self.assertEqual(statuses["graph"], flow.StepStatus.NOT_RUN)
        self.assertEqual(statuses["spatial"], flow.StepStatus.NOT_RUN)

    def test_unknown_step_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                self._run(Path(tmp), from_step="nope")

    def test_cli_rejects_unknown_from_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            steps = [fake_step("eda", 0, "eda")]
            with mock.patch.object(flow, "build_steps", return_value=steps):
                code = pipeline_main.main(["run", "--data-dir", tmp, "--from-step", "nope"])
        self.assertEqual(code, 2)


def _write_notebook(path: Path) -> None:
    import nbformat

    nb = nbformat.v4.new_notebook()
    nb.cells = [
        nbformat.v4.new_code_cell(
            "import os, pathlib\n"
            "src = pathlib.Path(os.environ['PIPELINE_INPUT'])\n"
            "out = pathlib.Path(os.environ['PIPELINE_OUTPUT'])\n"
            "out.mkdir(parents=True, exist_ok=True)\n"
            "(out / 'ran.txt').write_text(str(src))\n"
            "print('notebook done')\n"
        )
    ]
    nbformat.write(nb, path)


class NotebookStepTests(unittest.TestCase):
    "Bước phân tích chạy bằng nbclient với PIPELINE_INPUT/PIPELINE_OUTPUT (A.6)."

    def test_notebook_step_runs_and_writes_output(self):
        try:
            from jupyter_client.kernelspec import KernelSpecManager
            if not KernelSpecManager().find_kernel_specs():
                self.skipTest("không có kernel Jupyter")
        except Exception:  # noqa: BLE001
            self.skipTest("thiếu jupyter_client/ipykernel")

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            notebook = data_dir / "eda.ipynb"
            _write_notebook(notebook)
            step = flow.Step(
                name="eda", module=None, notebook=str(notebook),
                notebook_output="outputs/eda",
            )
            with mock.patch.object(flow, "build_steps", return_value=[step]):
                summary = flow.run(data_dir, run_id="R0", tier=flow.Tier.B2)
            self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SUCCESS)
            written = data_dir / "workspace" / "R0" / "outputs" / "eda" / "ran.txt"
            self.assertTrue(written.is_file())
            self.assertEqual(
                written.read_text(encoding="utf-8"),
                str(data_dir / "workspace" / "R0" / "harmonized_traffic_data" / "traffic_clean.parquet"),
            )

    def test_missing_notebook_is_skipped(self):
        step = flow.Step(name="eda", module=None, notebook="nope/missing.ipynb")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(flow, "build_steps", return_value=[step]):
                summary = flow.run(Path(tmp), run_id="R0", tier=flow.Tier.B2)
        self.assertEqual(summary["steps"][0]["status"], flow.StepStatus.SKIPPED)


if __name__ == "__main__":
    unittest.main()
