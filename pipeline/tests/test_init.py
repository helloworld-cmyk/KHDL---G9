"""Test cho `pipeline.init` (KH-1.1).

Chạy: python -m unittest discover -s pipeline/tests -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline import __main__ as pipeline_main  # noqa: E402
from pipeline import flow, init  # noqa: E402


def sources(release: int, later: list[dict] | None = None) -> dict:
    return {"simulated": True, "release": {"release": release}, "fault": None, "sources": later or []}


class InitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data_dir = self.tmp / "D"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, document: dict, status: str = flow.RunStatus.SUCCESS) -> tuple[int, mock.Mock]:
        run = mock.Mock(return_value={"status": status})
        with mock.patch.object(init, "fetch_sources", return_value=document), \
                mock.patch.object(flow, "run", run):
            code = pipeline_main.main(["init", "--data-dir", str(self.data_dir), "--max-year", "2024"])
        return code, run

    def test_release_0_runs_pipeline(self):
        code, run = self.call(sources(0))
        self.assertEqual(code, 0)
        run.assert_called_once_with(self.data_dir)
        self.assertTrue((self.data_dir / "crawl").is_dir())

    def test_failed_run_returns_error(self):
        code, _ = self.call(sources(0), status=flow.RunStatus.FAILED)
        self.assertNotEqual(code, 0)

    def test_wrong_release_stops(self):
        code, run = self.call(sources(1))
        self.assertNotEqual(code, 0)
        run.assert_not_called()

    def test_year_after_max_year_stops(self):
        code, run = self.call(sources(0, [{"id": "x", "city": "Vienna", "year": 2025}]))
        self.assertNotEqual(code, 0)
        run.assert_not_called()

    def test_existing_release_stops(self):
        self.data_dir.mkdir(parents=True)
        line = {"run_id": "R", "status": flow.RunStatus.SUCCESS, "release_id": "R"}
        (self.data_dir / "pipeline_history.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
        code, run = self.call(sources(0))
        self.assertNotEqual(code, 0)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
