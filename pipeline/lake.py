"""Raw layer on the MinIO bucket `raw` (plan 3B.7, 6.3).

    python -m pipeline.lake push --data-dir <D> --run-id <run_id>
    python -m pipeline.lake pull --data-dir <D> --run-id <run_id> [--output <dir>]

push sends <D>/raw/<run_id>/ (written by traffic_crawl) to `<run_id>/<relative path>` and writes
`<run_id>/_manifest.json` last. Objects already on the bucket are never changed or deleted: pushing
the same run again uploads nothing, and a file whose content differs from its object is an error.
pull downloads a run into a temporary folder (or --output) and checks every SHA-256 against the
manifest, so `traffic_crawl parse --input <folder>` can run without the raw folder on disk.

Bucket settings come from S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY and S3_BUCKET. Exit codes
(3B.3): 0 success; 10 skipped, one line of reason on stdout; 1 error, reason on stderr.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Any

from pipeline.release import (EXIT_ERROR, EXIT_OK, EXIT_SKIPPED, Bucket, ReleaseError, S3Config, check_run_id,
                              encode, now_iso, sha256_file)

logger = logging.getLogger("pipeline.lake")

MANIFEST = "_manifest.json"
WORKERS = 8  # parallel uploads and downloads; a run holds tens of thousands of small files
S3_SETTINGS = ("S3_BUCKET", "S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY")


class Skipped(Exception):
    """Nothing to do; the message is the step message."""


def raw_config() -> S3Config:
    """S3Config for bucket `raw`; Skipped when a setting is missing (3B.7: no S3_BUCKET, exit 10)."""
    values = {name: os.environ.get(name, "").strip() for name in S3_SETTINGS}
    for name in S3_SETTINGS:
        if not values[name]:
            raise Skipped(f"{name} not set")
    return S3Config(endpoint=values["S3_ENDPOINT"], access_key=values["S3_ACCESS_KEY"],
                    secret_key=values["S3_SECRET_KEY"], bucket=values["S3_BUCKET"])


def open_raw_bucket(client: Any = None) -> Bucket:
    bucket = Bucket(raw_config(), client)
    bucket.check()
    return bucket


def build_manifest(raw: Path, run_id: str) -> dict:
    """_manifest.json of 3B.7 for every file of the raw folder, sorted by key."""
    objects = []
    for path in sorted(raw.rglob("*")):
        if not path.is_file() or path.name.endswith(".part"):
            continue
        objects.append({"key": f"{run_id}/{path.relative_to(raw).as_posix()}", "size": path.stat().st_size,
                        "sha256": sha256_file(path)})
    return {"run_id": run_id, "created_at": now_iso(), "objects": objects}


def read_manifest(bucket: Bucket, run_id: str) -> dict | None:
    """Manifest of a run on the bucket, None when absent; a broken one is a ReleaseError."""
    key = f"{run_id}/{MANIFEST}"
    body = bucket.read(key)
    if body is None:
        return None
    try:
        manifest = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"s3://{bucket.name}/{key}: not valid JSON ({exc})") from None
    objects = manifest.get("objects") if isinstance(manifest, dict) else None
    if manifest.get("run_id") != run_id or not isinstance(objects, list) or not all(
            isinstance(o, dict) and isinstance(o.get("key"), str) and isinstance(o.get("size"), int)
            and isinstance(o.get("sha256"), str) for o in objects):
        raise ReleaseError(f"s3://{bucket.name}/{key}: not a manifest of run {run_id} (plan 3B.7)")
    return manifest


def object_map(manifest: dict) -> dict[str, tuple[int, str]]:
    return {o["key"]: (o["size"], o["sha256"]) for o in manifest["objects"]}


def push(data_dir: Path, run_id: str, *, client: Any = None) -> str:
    check_run_id(run_id)
    raw = data_dir / "raw" / run_id
    if not raw.is_dir():
        raise Skipped(f"{raw} not found, nothing to push")
    config = raw_config()
    manifest = build_manifest(raw, run_id)
    if not manifest["objects"]:
        raise Skipped(f"{raw} is empty, nothing to push")
    bucket = open_raw_bucket(client)
    wanted = object_map(manifest)
    pushed = read_manifest(bucket, run_id)
    if pushed is not None:
        if object_map(pushed) != wanted:
            raise ReleaseError(f"run {run_id} is already on s3://{config.bucket} with other files; raw objects "
                               f"are never changed (plan 6.3)")
        return f"run {run_id} already on s3://{config.bucket} ({len(wanted)} objects)"
    # Objects left by an interrupted push are kept when they hold the same bytes, never replaced.
    existing = dict(bucket.keys(f"{run_id}/"))
    for key, (size, sha) in wanted.items():
        if key in existing and (existing[key] != size or bucket.sha256(key) != sha):
            raise ReleaseError(f"s3://{bucket.name}/{key} exists with other content; raw objects are never "
                               f"changed (plan 6.3)")
    missing = [key for key in wanted if key not in existing]
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(lambda key: bucket.put_file(key, raw / key[len(run_id) + 1:]), missing))
    on_bucket = dict(bucket.keys(f"{run_id}/"))
    wrong = [key for key, (size, _) in wanted.items() if on_bucket.get(key) != size]
    if wrong:
        raise ReleaseError(f"{len(wrong)} objects missing or of the wrong size on s3://{bucket.name}, "
                           f"e.g. {wrong[0]}; {MANIFEST} not written")
    uploaded = len(missing)
    bucket.put_bytes(f"{run_id}/{MANIFEST}", encode(manifest))
    logger.info("pushed %d of %d objects and %s to s3://%s/%s/", uploaded, len(wanted), MANIFEST, bucket.name,
                run_id)
    return f"pushed raw run {run_id} to s3://{bucket.name} ({len(wanted)} objects, {uploaded} new)"


def target_path(folder: Path, run_id: str, key: str) -> Path:
    """Local path of an object key; refuses keys outside the run."""
    relative = PurePosixPath(key[len(run_id) + 1:]) if key.startswith(f"{run_id}/") else None
    if relative is None or not relative.parts or relative.is_absolute() or ".." in relative.parts:
        raise ReleaseError(f"manifest key {key!r} is not inside run {run_id}")
    return folder.joinpath(*relative.parts)


def pull(data_dir: Path, run_id: str, output: Path | None = None, *, client: Any = None) -> str:
    check_run_id(run_id)
    try:
        bucket = open_raw_bucket(client)
    except Skipped as exc:
        raise ReleaseError(f"MinIO bucket raw is required: {exc}") from None
    manifest = read_manifest(bucket, run_id)
    if manifest is None:
        raise ReleaseError(f"s3://{bucket.name}/{run_id}/{MANIFEST} not found: run {run_id} was not pushed")
    if output is None:
        folder = Path(tempfile.mkdtemp(prefix=f"lake-{run_id}-"))
    else:
        if output.exists() and any(output.iterdir()):
            raise ReleaseError(f"{output} is not empty")
        output.mkdir(parents=True, exist_ok=True)
        folder = output
    def fetch(item: tuple[str, tuple[int, str]]) -> None:
        key, (size, sha) = item
        path = target_path(folder, run_id, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        bucket._call("download", key, lambda: bucket.client.download_file(bucket.name, key, str(partial)))
        if partial.stat().st_size != size or sha256_file(partial) != sha:
            partial.unlink()
            raise ReleaseError(f"s3://{bucket.name}/{key}: size or SHA-256 differs from {MANIFEST}")
        os.replace(partial, path)

    try:
        objects = object_map(manifest)
        for key in objects:
            target_path(folder, run_id, key)  # refuse a bad key before downloading anything
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(fetch, objects.items()))
    except BaseException:
        if output is None:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    logger.info("pulled %d objects of run %s into %s", len(manifest["objects"]), run_id, folder)
    return str(folder)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.lake",
                                     description="Raw layer on MinIO bucket raw (plan 3B.7)")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("push", help="push <D>/raw/<run_id>/ to bucket raw")
    one.add_argument("--data-dir", type=Path, required=True)
    one.add_argument("--run-id", required=True)
    two = commands.add_parser("pull", help="download a run from bucket raw and check SHA-256")
    two.add_argument("--data-dir", type=Path, required=True)
    two.add_argument("--run-id", required=True)
    two.add_argument("--output", type=Path, help="empty folder to write into; default a new temporary folder")
    args = parser.parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "push":
            message = push(args.data_dir, args.run_id)
        else:
            message = pull(args.data_dir, args.run_id, args.output)
    except Skipped as exc:
        print(exc)
        return EXIT_SKIPPED
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(message)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
