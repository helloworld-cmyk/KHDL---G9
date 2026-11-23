"""Pipeline quality gate step (3B.3 step 4, 6.1 step C).

Wraps ``assets.check_treated.check_city`` for cities updated in the current run,
enforces non-negative ``AADT`` and ``AAWT`` values (catching ``--fault negative-aadt``),
and writes ``<workspace>/quality_report.json`` per contract 3B.4.

Run from the repository root::

    python -m pipeline.quality_gate --data-dir data --run-id <run_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from assets.check_treated import check_city

EXIT_OK = 0
EXIT_SKIP = 10
EXIT_ERROR = 1

REPORT_FILENAME = "quality_report.json"
PRIMARY_FLOW_COLUMNS = ("AADT", "AAWT")


def extract_new_cities(sources_path: Path) -> list[str]:
    """Return ordered unique city names listed in ``<D>/raw/<run_id>/sources.json``."""
    document = json.loads(sources_path.read_text(encoding="utf-8-sig"))
    if isinstance(document, dict):
        sources = document.get("sources")
        if not isinstance(sources, list):
            raise ValueError(f"Invalid {sources_path}: expected a 'sources' list")
    elif isinstance(document, list):
        sources = document
    else:
        raise ValueError(f"Invalid {sources_path}: expected JSON object or list")

    cities: list[str] = []
    for entry in sources:
        if not isinstance(entry, dict):
            continue
        city = entry.get("city") or entry.get("city_name")
        if not city:
            rel_path = entry.get("path")
            if rel_path:
                parts = Path(str(rel_path)).parts
                if "treated" in parts:
                    idx = parts.index("treated")
                    if idx >= 1:
                        city = parts[idx - 1]
        if city:
            city_name = str(city).strip()
            if city_name:
                cities.append(city_name)

    return list(dict.fromkeys(cities))


def check_negative_flows(path: Path) -> list[str]:
    """Return problem messages if ``AADT`` or ``AAWT`` contains negative values."""
    frame = gpd.read_file(path)
    problems: list[str] = []
    for col in PRIMARY_FLOW_COLUMNS:
        if col not in frame.columns:
            continue
        values = pd.to_numeric(frame[col], errors="coerce")
        n_neg = int((values < 0).sum())
        if n_neg > 0:
            problems.append(f"negative {col} in {n_neg} rows")
    return problems


def _relative_label(path: Path, workspace: Path) -> str:
    """Format ``path`` relative to ``workspace`` with forward slashes when possible."""
    try:
        return path.resolve().relative_to(workspace.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def check_workspace_cities(
    workspace: Path,
    cities: list[str],
    run_id: str,
) -> dict[str, Any]:
    """Run treated-file schema and negative-flow checks for ``cities`` in ``workspace``."""
    files_checked = 0
    files_rejected = 0
    problems_list: list[dict[str, Any]] = []

    for city in cities:
        try:
            city_results = check_city(city, root=workspace)
        except Exception as exc:
            files_checked += 1
            files_rejected += 1
            problems_list.append({"file": f"city:{city}", "problems": [str(exc)]})
            continue

        for file_path, base_problems in city_results.items():
            files_checked += 1
            path_obj = Path(file_path)
            neg_problems: list[str] = []
            if path_obj.is_file():
                try:
                    neg_problems = check_negative_flows(path_obj)
                except Exception as exc:
                    neg_problems = [f"failed to inspect flow values: {exc}"]

            # Put negative-flow findings first so the single-line failure headline stays clear.
            all_problems = list(dict.fromkeys([*neg_problems, *base_problems]))
            if all_problems:
                files_rejected += 1
                problems_list.append(
                    {
                        "file": _relative_label(path_obj, workspace),
                        "problems": all_problems,
                    }
                )

    return {
        "run_id": run_id,
        "files_checked": files_checked,
        "files_rejected": files_rejected,
        "problems": problems_list,
    }


def write_quality_report(workspace: Path, report: dict[str, Any]) -> Path:
    """Write ``<workspace>/quality_report.json`` strictly disallowing NaN/Inf."""
    workspace.mkdir(parents=True, exist_ok=True)
    report_path = workspace / REPORT_FILENAME
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, allow_nan=False)
    return report_path


def run_quality_gate(data_dir: Path, run_id: str) -> int:
    """Execute the quality gate step for ``run_id`` inside ``data_dir``."""
    sources_path = data_dir / "raw" / run_id / "sources.json"
    workspace = data_dir / "workspace" / run_id

    if not sources_path.is_file():
        print(f"Sources manifest not found: {sources_path}", file=sys.stderr)
        return EXIT_ERROR

    if not workspace.is_dir():
        print(f"Workspace directory not found: {workspace}", file=sys.stderr)
        return EXIT_ERROR

    cities = extract_new_cities(sources_path)
    if not cities:
        empty_report = {
            "run_id": run_id,
            "files_checked": 0,
            "files_rejected": 0,
            "problems": [],
        }
        write_quality_report(workspace, empty_report)
        print("no new cities to check in sources.json")
        return EXIT_SKIP

    report = check_workspace_cities(workspace, cities, run_id)
    write_quality_report(workspace, report)

    if report["files_rejected"] > 0:
        first = report["problems"][0]
        first_name = Path(first["file"]).name
        first_msg = first["problems"][0]
        extra = report["files_rejected"] - 1
        suffix = f" (+{extra} more rejected files)" if extra > 0 else ""
        print(f"{first_name}: {first_msg}{suffix}", file=sys.stderr)
        return EXIT_ERROR

    print(
        f"quality gate passed: {report['files_checked']} files checked for {len(cities)} cities"
    )
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``python -m pipeline.quality_gate``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Pipeline data directory")
    parser.add_argument("--run-id", type=str, required=True, help="Pipeline run identifier")
    args = parser.parse_args(argv)

    try:
        return run_quality_gate(data_dir=args.data_dir, run_id=args.run_id)
    except Exception as exc:  # pragma: no cover - top-level CLI error boundary
        print(f"Quality gate failed: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
