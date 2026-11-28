"""Lệnh `python -m pipeline`: điều phối và khởi tạo (Duy).

`run` chạy một lần pipeline; `init` là lệnh khởi tạo một lần của Khanh
(`pipeline/init.py`), được định tuyến qua đây khi module đã có.
"""

from __future__ import annotations

import argparse
import importlib
import os

from . import flow


def _data_dir_default() -> str:
    return os.environ.get("DATA_DIR", flow.DEFAULT_DATA_DIR)


def _run(args: argparse.Namespace) -> int:
    try:
        tier = flow.current_tier() if args.tier is None else flow.parse_tier(args.tier)
    except ValueError as exc:
        print(f"pipeline run: {exc}", flush=True)
        return 2
    try:
        summary = flow.run(
            args.data_dir, tier=tier, from_step=args.from_step, to_step=args.to_step
        )
    except ValueError as exc:
        print(f"pipeline run: {exc}", flush=True)
        return 2
    return 0 if summary["status"] in (flow.RunStatus.SUCCESS, flow.RunStatus.NO_NEW_DATA) else 1


def _init(args: argparse.Namespace) -> int:
    try:
        module = importlib.import_module("pipeline.init")
    except ModuleNotFoundError:
        print("pipeline init chưa có code (pipeline/init.py)", flush=True)
        return 1
    return int(module.main(["--data-dir", args.data_dir, "--max-year", str(args.max_year)]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="chạy một lần pipeline")
    run_parser.add_argument("--data-dir", default=_data_dir_default(), help="gốc cây data/")
    run_parser.add_argument(
        "--tier",
        choices=[tier.value for tier in flow.Tier],
        default=None,
        help="nấc đang làm (mặc định theo PIPELINE_TIER, không thì 2a)",
    )
    run_parser.add_argument(
        "--from-step",
        default=None,
        help="chạy từ bước này (gỡ lỗi); các bước trước ghi not_run",
    )
    run_parser.add_argument(
        "--to-step",
        default=None,
        help="dừng sau bước này (gỡ lỗi); các bước sau ghi not_run",
    )
    run_parser.set_defaults(handler=_run)

    init_parser = subparsers.add_parser("init", help="khởi tạo data/ (một lần)")
    init_parser.add_argument("--data-dir", default=_data_dir_default(), help="gốc cây data/")
    init_parser.add_argument("--max-year", type=int, default=2024)
    init_parser.set_defaults(handler=_init)

    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
