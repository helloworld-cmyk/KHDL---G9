"""Test cho `pipeline.build` (KH-1.1).

Chạy: python -m unittest discover -s pipeline/tests -v
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline import build  # noqa: E402

CITIES = {"Vienna": "datasets/Austria/Vienna", "Oslo": "datasets/Norway/Oslo"}
YEARS = (2023, 2024)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(all((REPO_ROOT / f / "treated").is_dir() for f in CITIES.values()), "thiếu datasets/")
class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data_dir = self.tmp / "D"
        self.workspace = self.data_dir / "workspace" / "20261122T000000Z"
        for city, folder in CITIES.items():
            target = self.workspace / folder / "treated"
            target.mkdir(parents=True)
            for path in (REPO_ROOT / folder / "treated").glob(f"{city}_*.geojson"):
                if int(path.stem[-4:]) in YEARS:
                    shutil.copy2(path, target / path.name)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_build(self) -> int:
        return build.main(["--data-dir", str(self.data_dir), "--run-id", self.workspace.name])

    def test_outputs_without_2025_and_deterministic(self):
        import pandas as pd

        self.assertEqual(self.run_build(), 0)
        output = self.workspace / "harmonized_traffic_data"
        for name in (build.MERGED_FILE, build.CLEAN_FILE, build.QUALITY_FILE):
            self.assertTrue((output / name).is_file(), name)
        self.assertEqual(list(output.glob("*.part")), [])

        clean = pd.read_parquet(output / build.CLEAN_FILE)
        self.assertEqual(set(clean.city), set(CITIES))
        self.assertEqual(set(clean.year), set(YEARS))
        report = pd.read_csv(output / build.QUALITY_FILE)
        self.assertEqual(report.loc[report.city == "Paris", "status"].item(), "no treated files")

        first = sha256(output / build.CLEAN_FILE)
        self.assertEqual(self.run_build(), 0)
        self.assertEqual(sha256(output / build.CLEAN_FILE), first)

        # Same layer 2 as `python -m assets.build_dataset` on the merged file.
        from assets.build_dataset import build as build_layer2, read_merged

        offline = build_layer2(read_merged(output / build.MERGED_FILE))
        self.assertTrue(clean.drop(columns="geometry").equals(offline.drop(columns="geometry")[clean.columns.drop("geometry")]))

    def test_missing_workspace_fails(self):
        self.assertNotEqual(build.main(["--data-dir", str(self.data_dir), "--run-id", "none"]), 0)

    def test_refuses_repo_root(self):
        self.assertNotEqual(build.run_build(REPO_ROOT), 0)


if __name__ == "__main__":
    unittest.main()
