"""Bước build: ghép lớp 1 của workspace và dựng lớp 2 (6.1 bước D).

python -m pipeline.build --data-dir <D> --run-id <id>
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from assets.build_dataset import build, quality, read_merged
from assets.check_treated import check_merged
from assets.merge_treated import merge, write_gz

from .config.settings import REPO_ROOT

OUTPUT_DIR = "harmonized_traffic_data"
MERGED_FILE = "traffic_paper_v2.geojson.gz"
CLEAN_FILE = "traffic_clean.parquet"
QUALITY_FILE = "quality_by_city.csv"


def run_build(workspace: Path) -> int:
    workspace = Path(workspace).resolve()
    if workspace == REPO_ROOT.resolve():
        print("build: workspace is the repo root, refusing to write its harmonized_traffic_data/", file=sys.stderr)
        return 2
    if not workspace.is_dir():
        print(f"build: workspace {workspace} not found", file=sys.stderr)
        return 2
    output = workspace / OUTPUT_DIR
    output.mkdir(parents=True, exist_ok=True)

    start = time.perf_counter()
    try:
        merged, dropped, missing = merge(root=workspace)
    except ValueError as error:
        print(f"build: {error}", file=sys.stderr)
        return 1
    merged_path = write_gz(merged, output / MERGED_FILE)
    problems = check_merged(merged_path)
    if problems:
        for problem in problems:
            print(f"build: {problem}", file=sys.stderr)
        return 1
    merge_seconds = time.perf_counter() - start

    start = time.perf_counter()
    # Build from the file just written, not from `merged` in memory: the GeoJSON keeps 7 decimals,
    # and full-precision midpoints can fall into the next 10 m cell of location_id.
    layer1 = read_merged(merged_path)
    clean = build(layer1)
    report = quality(layer1, clean)
    clean_part = output / (CLEAN_FILE + ".part")
    quality_part = output / (QUALITY_FILE + ".part")
    clean.to_parquet(clean_part)
    report.to_csv(quality_part, index=False, encoding="utf-8")
    os.replace(clean_part, output / CLEAN_FILE)
    os.replace(quality_part, output / QUALITY_FILE)
    build_seconds = time.perf_counter() - start

    print(f"layer 1: {len(merged)} rows, {merged.city.nunique()} cities, {len(dropped)} dropped")
    if missing:
        print("cities without treated files: " + ", ".join(missing))
    print(f"layer 2: {len(clean)} rows ({int(clean.ml_label_ok.sum())} ml_label_ok) -> {output / CLEAN_FILE}")
    print(f"time: merge {merge_seconds:.1f}s, build {build_seconds:.1f}s")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.build", description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="gốc cây data/")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    return run_build(args.data_dir / "workspace" / args.run_id)


if __name__ == "__main__":
    raise SystemExit(main())
