"""Tests for ``pipeline.quality_gate`` (HU-1.1)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from backend.schemas import PipelineQuality  # noqa: E402
except ImportError:  # pragma: no cover - pydantic is optional outside backend env
    PipelineQuality = None
from pipeline import quality_gate  # noqa: E402
from pipeline.storage import quality_object  # noqa: E402


def _make_valid_vienna_geojson() -> dict:
    """Return a minimal schema-compliant Vienna AADT_AAWT 2025 GeoJSON FeatureCollection."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [16.3738, 48.2082]},
                "properties": {
                    "station_id": "VIE_001",
                    "year": 2025,
                    "AADT": 12500.0,
                    "AAWT": 13200.0,
                    "AADT_aashto": 12400.0,
                    "s85": 54.0,
                    "savg": 46.5,
                    "raw_name": "Ringstrasse",
                    "raw_oneway": False,
                    "raw_direction": "both",
                    "raw_lanes": 2.0,
                    "raw_techno": "Static sensors",
                    "osmid": "123456",
                    "osm_name": "Ringstrasse",
                    "osm_type": "primary",
                    "osm_lanes": 2.0,
                    "osm_oneway": False,
                    "osm_oneway_implied": False,
                    "osm_maxspeed": 50.0,
                    "osm_distance": 4.2,
                    "osm_nearest_distance": 4.2,
                    "osm_n_candidates": 1,
                    "importance_override": False,
                    "osm_download_date": "2026-01-15",
                    "n_valid_days": 360,
                    "n_expected_days": 365,
                    "months_covered": 12,
                    "dow_month_cells": 84,
                    "coverage_known": True,
                    "derivation_class": "computed_from_monthly",
                    "network_scope": "unverified",
                    "source_url": "https://example.org/vienna",
                    "data_kind": "observed",
                    "metric_type": "AADT;AAWT",
                    "quality_flags": None,
                },
            }
        ],
    }


def _setup_run(
    base_dir: Path,
    *,
    run_id: str = "20261123T000000Z",
    sources: list[dict] | None = None,
    write_geojson: bool = True,
    geojson_payload: dict | None = None,
) -> tuple[Path, Path, Path]:
    """Create ``data/raw/<run_id>/sources.json`` and a matching workspace treated file."""
    data_dir = base_dir / "data"
    raw_dir = data_dir / "raw" / run_id
    workspace = data_dir / "workspace" / run_id
    treated_dir = workspace / "datasets" / "Austria" / "Vienna" / "treated"
    raw_dir.mkdir(parents=True, exist_ok=True)
    treated_dir.mkdir(parents=True, exist_ok=True)

    if sources is None:
        sources = [
            {
                "id": "src-vienna-2025",
                "city": "Vienna",
                "country": "Austria",
                "year": 2025,
                "path": "Austria/Vienna/treated/Vienna_AADT_AAWT_2025.geojson",
                "records": 1,
            }
        ]
    (raw_dir / "sources.json").write_text(
        json.dumps({"format_version": 2, "sources": sources}),
        encoding="utf-8",
    )

    geojson_path = treated_dir / "Vienna_AADT_AAWT_2025.geojson"
    if write_geojson:
        payload = geojson_payload if geojson_payload is not None else _make_valid_vienna_geojson()
        geojson_path.write_text(json.dumps(payload), encoding="utf-8")

    return data_dir, workspace, geojson_path


class QualityGateTests(unittest.TestCase):
    def _assert_quality_contract(self, quality: dict | None) -> None:
        self.assertIsNotNone(quality)
        assert quality is not None
        self.assertEqual(set(quality), {"files_checked", "files_rejected", "problems"})
        for count_key in ("files_checked", "files_rejected"):
            self.assertIsInstance(quality[count_key], int)
            self.assertNotIsInstance(quality[count_key], bool)
            self.assertGreaterEqual(quality[count_key], 0)
        self.assertIsInstance(quality["problems"], list)
        for item in quality["problems"]:
            self.assertEqual(set(item), {"file", "problems"})
            self.assertIsInstance(item["file"], str)
            self.assertIsInstance(item["problems"], list)
            self.assertTrue(all(isinstance(msg, str) for msg in item["problems"]))
        if PipelineQuality is not None:
            PipelineQuality.model_validate(quality)

    def test_valid_workspace_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000100Z"
            data_dir, workspace, _ = _setup_run(Path(tmp), run_id=run_id)
            code = quality_gate.run_quality_gate(data_dir, run_id)

            self.assertEqual(code, quality_gate.EXIT_OK)
            report = json.loads((workspace / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["run_id"], run_id)
            self.assertEqual(report["files_checked"], 1)
            self.assertEqual(report["files_rejected"], 0)
            self.assertEqual(report["problems"], [])

            self._assert_quality_contract(quality_object(workspace))

    def test_negative_aadt_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000200Z"
            payload = copy.deepcopy(_make_valid_vienna_geojson())
            payload["features"][0]["properties"]["AADT"] = -1.0
            data_dir, workspace, _ = _setup_run(Path(tmp), run_id=run_id, geojson_payload=payload)

            code = quality_gate.run_quality_gate(data_dir, run_id)
            self.assertEqual(code, quality_gate.EXIT_ERROR)
            report = json.loads((workspace / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["files_checked"], 1)
            self.assertEqual(report["files_rejected"], 1)
            self.assertEqual(
                report["problems"][0]["file"],
                "datasets/Austria/Vienna/treated/Vienna_AADT_AAWT_2025.geojson",
            )
            self.assertIn("negative AADT in 1 rows", report["problems"][0]["problems"])
            self._assert_quality_contract(quality_object(workspace))

    def test_negative_aawt_with_valid_aadt_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000300Z"
            payload = copy.deepcopy(_make_valid_vienna_geojson())
            payload["features"][0]["properties"]["AADT"] = 5000.0
            payload["features"][0]["properties"]["AAWT"] = -10.0
            data_dir, workspace, _ = _setup_run(Path(tmp), run_id=run_id, geojson_payload=payload)

            code = quality_gate.run_quality_gate(data_dir, run_id)
            self.assertEqual(code, quality_gate.EXIT_ERROR)
            report = json.loads((workspace / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["files_rejected"], 1)
            self.assertIn("negative AAWT in 1 rows", report["problems"][0]["problems"])

    def test_missing_column_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000400Z"
            payload = copy.deepcopy(_make_valid_vienna_geojson())
            payload["features"][0]["properties"].pop("osmid", None)
            data_dir, workspace, _ = _setup_run(Path(tmp), run_id=run_id, geojson_payload=payload)

            code = quality_gate.run_quality_gate(data_dir, run_id)
            self.assertEqual(code, quality_gate.EXIT_ERROR)
            report = json.loads((workspace / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["files_rejected"], 1)
            self.assertTrue(
                any("missing columns: osmid" in msg for msg in report["problems"][0]["problems"])
            )
            self._assert_quality_contract(quality_object(workspace))

    def test_empty_sources_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000500Z"
            data_dir, workspace, _ = _setup_run(
                Path(tmp), run_id=run_id, sources=[], write_geojson=False
            )
            code = quality_gate.run_quality_gate(data_dir, run_id)

            self.assertEqual(code, quality_gate.EXIT_SKIP)
            report = json.loads((workspace / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["files_checked"], 0)
            self.assertEqual(report["files_rejected"], 0)
            self.assertEqual(report["problems"], [])

    def test_missing_sources_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "20261123T000600Z"
            data_dir = Path(tmp) / "data"
            (data_dir / "workspace" / run_id).mkdir(parents=True, exist_ok=True)
            code = quality_gate.run_quality_gate(data_dir, run_id)
            self.assertEqual(code, quality_gate.EXIT_ERROR)

    def test_cli_subprocess_invocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            run_ok = "20261123T000701Z"
            data_ok, _, _ = _setup_run(base / "ok", run_id=run_ok)
            res_ok = subprocess.run(
                [sys.executable, "-m", "pipeline.quality_gate", "--data-dir", str(data_ok), "--run-id", run_ok],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

            run_bad = "20261123T000702Z"
            bad_payload = copy.deepcopy(_make_valid_vienna_geojson())
            bad_payload["features"][0]["properties"]["AADT"] = -1.0
            data_bad, _, _ = _setup_run(base / "bad", run_id=run_bad, geojson_payload=bad_payload)
            res_bad = subprocess.run(
                [sys.executable, "-m", "pipeline.quality_gate", "--data-dir", str(data_bad), "--run-id", run_bad],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_bad.returncode, 0)
            self.assertIn("negative AADT", res_bad.stderr)


if __name__ == "__main__":
    unittest.main()
