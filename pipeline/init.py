"""Khởi tạo data/ một lần: release nền tới --max-year (6.1 bước D, 3B.3 bước 0).

python -m pipeline init --data-dir <D> --max-year 2024
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import flow
from .storage import latest_published_release


def fetch_sources(base_url: str, min_year: int) -> dict:
    url = f"{base_url.rstrip('/')}/api/sources?min_year={min_year}"
    with urllib.request.urlopen(url, timeout=600) as response:
        return json.load(response)


def check_mock_web(base_url: str, max_year: int) -> str | None:
    """Lý do không khởi tạo được, hoặc ``None`` nếu mock web đúng ở release_0."""
    try:
        document = fetch_sources(base_url, max_year + 1)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return f"cannot read {base_url}/api/sources: {error}"
    release = document.get("release")
    number = release.get("release") if isinstance(release, dict) else release
    if number != 0:
        return f"mock web serves release_{number}, init needs release_0"
    later = document.get("sources") or []
    if later:
        years = sorted({source.get("year") for source in later})
        return f"mock web has {len(later)} sources after {max_year}: {years}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline init", description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="gốc cây data/")
    parser.add_argument("--max-year", type=int, default=2024)
    parser.add_argument("--base-url", default=os.environ.get("MOCK_WEB_URL", flow.DEFAULT_MOCK_WEB_URL))
    args = parser.parse_args(argv)
    data_dir = args.data_dir

    if latest_published_release(data_dir):
        print(f"init: {data_dir} already has a published release, init runs once", file=sys.stderr)
        return 1
    reason = check_mock_web(args.base_url, args.max_year)
    if reason:
        print(f"init: {reason}", file=sys.stderr)
        return 1

    (data_dir / "crawl").mkdir(parents=True, exist_ok=True)
    for name in ("network", "external"):
        if not (data_dir / name).is_dir():
            print(f"init: {data_dir / name} not found, steps that need it will be skipped")

    os.environ["MOCK_WEB_URL"] = args.base_url
    start = time.perf_counter()
    summary = flow.run(data_dir)
    print(f"init: {summary['status']} after {time.perf_counter() - start:.0f}s")
    return 0 if summary["status"] == flow.RunStatus.SUCCESS else 1


if __name__ == "__main__":
    raise SystemExit(main())
