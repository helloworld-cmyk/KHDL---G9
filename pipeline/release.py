"""Publish pipeline runs as releases on the MinIO bucket `serve` (plan 3B.1, 3B.7).

    python -m pipeline.release publish --data-dir <D> --run-id <run_id>
    python -m pipeline.release push-status --data-dir <D>
    python -m pipeline.release rollback --release-id <release_id>
    python -m pipeline.release push --data-dir <D> --release-id <release_id>

publish order (3B.7): freeze <D>/workspace/<run_id> into <D>/releases/<release_id> -> push every
release object -> manifest.json -> check SHA-256 on the bucket -> current.json -> traffic_crawl ack.
The backend reads current.json last, so it never sees a release that is half pushed.

Bucket settings come from S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY and S3_BUCKET_SERVE (default
`serve`). Exit codes (3B.3): 0 success; 10 skipped, one line of reason on stdout; 1 error, reason
on stderr. Progress goes to stderr, so the last stdout line is the step message.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("pipeline.release")

REPO_ROOT = Path(__file__).resolve().parents[1]
EXIT_OK, EXIT_ERROR, EXIT_SKIPPED = 0, 1, 10

# 3B.1: run_id is the UTC start time; release_id is the run_id, with -2, -3... when taken.
RUN_ID = re.compile(r"^\d{8}T\d{6}Z$")
RELEASE_ID = re.compile(r"^\d{8}T\d{6}Z(?:-[1-9]\d*)?$")

PARQUET = "harmonized_traffic_data/traffic_clean.parquet"
METADATA = "assets/cities_metadata.csv"
MANIFEST = "manifest.json"
POINTER = "current.json"
RUN_FILE = "pipeline_run.json"
HISTORY_FILE = "pipeline_history.jsonl"
# Field names, order and required files of contracts/release_manifest.json.
MANIFEST_FIELDS = ("run_id", "release_id", "created_at", "status", "code_commit", "dataset_schema_version",
                   "dataset_version", "data_version", "inputs", "required_artifacts", "artifacts", "quality")
REQUIRED_ARTIFACTS = (PARQUET, "harmonized_traffic_data/quality_by_city.csv", METADATA,
                      "outputs/ml/model_pipeline.joblib", "outputs/ml/model_schema.json",
                      "outputs/ml/train_summary.json", RUN_FILE)
# pipeline run writes pipeline_run.json after publish (3B.3) and push-status copies it into the
# release, so the manifest, frozen before, cannot hold its SHA-256 and publish cannot require it.
ADDED_AFTER_PUBLISH = (RUN_FILE,)
RAW_INPUTS = ("sources.json", "crawl_report.json")  # traffic_crawl files of <D>/raw/<run_id>/
DISK_ONLY = ("datasets",)  # 3B.1: datasets/ stays on disk, it is not pushed to bucket serve
NOT_ARTIFACTS = (MANIFEST, RUN_FILE)  # written by publish and push-status, not by the run's steps
QUALITY_REPORT = "quality_report.json"
QUALITY_KEYS = ("files_checked", "files_rejected", "problems")  # read by pipeline run (CT HU-1.1)
DATASET_SCHEMA_VERSION = "2.0"  # schema of the harmonized layers (traffic_paper_v2, traffic_clean)
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ReleaseError(RuntimeError):
    """The command cannot finish; the message says why and what to do."""


# ---------------------------------------------------------------- files


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_json(path: Path) -> Any:
    """read_json for files the command cannot do without: invalid JSON is a ReleaseError naming the file."""
    try:
        return read_json(path)
    except ValueError as exc:  # JSONDecodeError and UnicodeDecodeError
        raise ReleaseError(f"{path}: not valid JSON ({exc})") from None


def write_json(path: Path, document: Any) -> None:
    """Written whole or not at all."""
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(partial, path)


def write_bytes(path: Path, body: bytes) -> None:
    """Written whole or not at all."""
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(body)
    os.replace(partial, path)


def release_files(root: Path) -> list[str]:
    """Files of a release tree to push, relative and sorted: all but datasets/, manifest.json and
    pipeline_run.json."""
    files = []
    for path in root.rglob("*"):
        if not path.is_file() or path.name.endswith(".part"):
            continue
        relative = path.relative_to(root).as_posix()
        if relative.split("/", 1)[0] in DISK_ONLY or relative in NOT_ARTIFACTS:
            continue
        files.append(relative)
    return sorted(files)


def code_commit() -> str | None:
    """Commit of the code that ran (3B.1 manifest); None outside a git checkout."""
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True,
                                timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip()
    return commit if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", commit) else None


def check_run_id(run_id: str) -> None:
    if not RUN_ID.match(run_id):
        raise ReleaseError(f"run_id {run_id!r} is not YYYYMMDDTHHMMSSZ (plan 3B.1)")


def check_release_id(release_id: str) -> None:
    if not RELEASE_ID.match(release_id):
        raise ReleaseError(f"release_id {release_id!r} is not <run_id> or <run_id>-N (plan 3B.1)")


# ---------------------------------------------------------------- bucket


@dataclass(frozen=True)
class S3Config:
    endpoint: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    bucket: str = "serve"
    region: str = "us-east-1"  # MinIO ignores it; botocore needs one

    @classmethod
    def from_env(cls) -> S3Config:
        values = {name: os.environ.get(name, "").strip() for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY")}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ReleaseError(f"MinIO is required (plan 3B.1): set {', '.join(missing)}")
        return cls(endpoint=values["S3_ENDPOINT"], access_key=values["S3_ACCESS_KEY"],
                   secret_key=values["S3_SECRET_KEY"],
                   bucket=os.environ.get("S3_BUCKET_SERVE", "").strip() or "serve")


def make_client(config: S3Config) -> Any:
    """boto3 S3 client for MinIO, as the backend creates it (backend/storage.py)."""
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=config.endpoint, aws_access_key_id=config.access_key,
        aws_secret_access_key=config.secret_key, region_name=config.region,
        config=Config(s3={"addressing_style": "path"}, connect_timeout=5, read_timeout=60,
                      retries={"max_attempts": 3, "mode": "standard"}))


class Bucket:
    """The calls release.py makes on bucket serve. Any S3 failure becomes a ReleaseError."""

    def __init__(self, config: S3Config, client: Any = None):
        self.name = config.bucket
        self.where = f"{config.endpoint}/{config.bucket}"
        self.client = client if client is not None else make_client(config)

    def _call(self, action: str, key: str, function: Callable[[], Any]) -> Any:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return function()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "error")
            raise ReleaseError(f"cannot {action} s3://{self.name}/{key} on {self.where}: {code} ({exc})") from None
        except BotoCoreError as exc:
            raise ReleaseError(f"cannot {action} s3://{self.name}/{key} on {self.where}: {exc}") from None

    def check(self) -> None:
        self._call("open bucket", "", lambda: self.client.head_bucket(Bucket=self.name))

    def put_file(self, key: str, path: Path) -> None:
        self._call("upload", key, lambda: self.client.upload_file(str(path), self.name, key))

    def put_bytes(self, key: str, body: bytes, content_type: str = "application/json") -> None:
        self._call("write", key, lambda: self.client.put_object(Bucket=self.name, Key=key, Body=body,
                                                                ContentType=content_type))

    def size(self, key: str) -> int | None:
        """Object size in bytes, None when the object does not exist."""
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            head = self.client.head_object(Bucket=self.name, Key=key)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in ("404", "NoSuchKey", "NotFound"):
                return None
            raise ReleaseError(f"cannot read s3://{self.name}/{key} on {self.where}: {exc}") from None
        except BotoCoreError as exc:
            raise ReleaseError(f"cannot read s3://{self.name}/{key} on {self.where}: {exc}") from None
        return int(head["ContentLength"])

    def served_release(self) -> str | None:
        """release_id of current.json, None when absent or unreadable."""
        raw = self.read(POINTER)
        try:
            document = json.loads(raw) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return document.get("release_id") if isinstance(document, dict) else None

    def read(self, key: str) -> bytes | None:
        if self.size(key) is None:
            return None
        response = self._call("read", key, lambda: self.client.get_object(Bucket=self.name, Key=key))
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    def sha256(self, key: str) -> str:
        """SHA-256 of an object, streamed."""
        response = self._call("read", key, lambda: self.client.get_object(Bucket=self.name, Key=key))
        digest = hashlib.sha256()
        try:
            for chunk in iter(lambda: response["Body"].read(1 << 20), b""):
                digest.update(chunk)
        finally:
            response["Body"].close()
        return digest.hexdigest()

    def keys(self, prefix: str) -> list[tuple[str, int]]:
        """(key, size) of every object under `prefix`."""
        paginator = self.client.get_paginator("list_objects_v2")
        out = []
        for page in self._call("list", prefix, lambda: list(paginator.paginate(Bucket=self.name, Prefix=prefix))):
            out.extend((item["Key"], int(item["Size"])) for item in page.get("Contents", []))
        return out

    def release_ids(self) -> set[str]:
        """Folders under releases/ that look like a release id."""
        paginator = self.client.get_paginator("list_objects_v2")
        pages = self._call("list", "releases/", lambda: list(
            paginator.paginate(Bucket=self.name, Prefix="releases/", Delimiter="/")))
        names = {item["Prefix"][len("releases/"):].rstrip("/") for page in pages
                 for item in page.get("CommonPrefixes", [])}
        return {name for name in names if RELEASE_ID.match(name)}

    def delete_prefix(self, prefix: str) -> int:
        keys = [key for key, _ in self.keys(prefix)]
        for start in range(0, len(keys), 1000):
            batch = {"Objects": [{"Key": key} for key in keys[start:start + 1000]], "Quiet": True}
            self._call("delete", prefix, lambda: self.client.delete_objects(Bucket=self.name, Delete=batch))
        return len(keys)


def open_bucket(client: Any = None) -> Bucket:
    bucket = Bucket(S3Config.from_env(), client)
    bucket.check()
    return bucket


# ---------------------------------------------------------------- manifest and pointer


def build_manifest(root: Path, data_dir: Path, run_id: str, release_id: str) -> dict:
    """manifest.json of a release (3B.1, contracts/release_manifest.json): run, code commit,
    SHA-256 of the inputs and of every artifact, dataset_version/data_version, dataset schema
    version, quality part, run status, required artifacts."""
    missing = [name for name in REQUIRED_ARTIFACTS
               if name not in ADDED_AFTER_PUBLISH and not (root / name).is_file()]
    if missing:
        raise ReleaseError(f"{root} lacks {missing}: a release must hold them (contracts/release_manifest.json)")
    artifacts = {name: sha256_file(root / name) for name in release_files(root)}
    raw = data_dir / "raw" / run_id
    inputs = {f"raw/{run_id}/{name}": sha256_file(raw / name) for name in RAW_INPUTS if (raw / name).is_file()}
    inputs[METADATA] = artifacts[METADATA]  # copied from the repository when the run starts (3B.3)
    quality = None
    report_path = root / QUALITY_REPORT
    if report_path.is_file():
        report = load_json(report_path)
        if not isinstance(report, dict) or any(key not in report for key in QUALITY_KEYS):
            raise ReleaseError(f"{report_path} must be a JSON object with {', '.join(QUALITY_KEYS)} "
                               f"(plan 3B.4, written by the quality gate)")
        quality = {k: v for k, v in report.items() if k != "run_id"}
    return {
        "run_id": run_id,
        "release_id": release_id,
        "created_at": now_iso(),
        "status": "success",  # publish runs only after every earlier step succeeded (3B.1)
        "code_commit": code_commit(),
        "dataset_schema_version": DATASET_SCHEMA_VERSION,
        "dataset_version": artifacts[PARQUET],
        "data_version": artifacts[PARQUET][:12],
        "inputs": inputs,
        "required_artifacts": list(REQUIRED_ARTIFACTS),
        "artifacts": artifacts,
        "quality": quality,
    }


def is_sha_map(value: Any) -> bool:
    """{path: SHA-256}, the form of `inputs` and `artifacts` in contracts/release_manifest.json."""
    return isinstance(value, dict) and all(
        isinstance(path, str) and isinstance(sha, str) and SHA256.match(sha) for path, sha in value.items())


def check_manifest(manifest: Any, release_id: str, where: str) -> dict:
    """Raises ReleaseError unless the manifest describes release `release_id` consistently."""
    if not isinstance(manifest, dict):
        raise ReleaseError(f"{where}: not a JSON object")
    absent = [name for name in MANIFEST_FIELDS if name not in manifest]
    if absent:
        raise ReleaseError(f"{where}: fields {absent} missing (contracts/release_manifest.json)")
    if manifest["release_id"] != release_id:
        raise ReleaseError(f"{where}: release_id {manifest['release_id']!r}, expected {release_id!r}")
    if not isinstance(manifest["run_id"], str) or not RUN_ID.match(manifest["run_id"]):
        raise ReleaseError(f"{where}: run_id {manifest['run_id']!r} is not YYYYMMDDTHHMMSSZ")
    for name in ("inputs", "artifacts"):
        if not is_sha_map(manifest[name]):
            raise ReleaseError(f"{where}: {name} must map each path to its SHA-256")
    required = manifest["required_artifacts"]
    if not isinstance(required, list) or not all(isinstance(name, str) for name in required):
        raise ReleaseError(f"{where}: required_artifacts must be a list of paths")
    artifacts = manifest["artifacts"]
    missing = [name for name in dict.fromkeys([*REQUIRED_ARTIFACTS, *required])
               if name not in ADDED_AFTER_PUBLISH and name not in artifacts]
    if missing:
        raise ReleaseError(f"{where}: required artifacts {missing} are not listed")
    sha = artifacts[PARQUET]
    if manifest["dataset_version"] != sha or manifest["data_version"] != sha[:12]:
        raise ReleaseError(f"{where}: dataset_version/data_version do not match {PARQUET}")
    return manifest


def pointer_for(manifest: dict) -> dict:
    """current.json: exactly the five fields of 3B.1."""
    return {"release_id": manifest["release_id"], "release_path": f"releases/{manifest['release_id']}",
            "run_id": manifest["run_id"], "data_version": manifest["data_version"],
            "dataset_version": manifest["dataset_version"]}


def encode(document: Any) -> bytes:
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------- disk releases


def disk_release_ids(data_dir: Path) -> set[str]:
    folder = data_dir / "releases"
    if not folder.is_dir():
        return set()
    return {p.name for p in folder.iterdir() if p.is_dir() and RELEASE_ID.match(p.name) and (p / MANIFEST).is_file()}


def find_frozen(data_dir: Path, run_id: str) -> Path | None:
    """Release already frozen for this run (an earlier publish stopped after freezing)."""
    for release_id in sorted(disk_release_ids(data_dir)):
        folder = data_dir / "releases" / release_id
        try:
            if read_json(folder / MANIFEST).get("run_id") == run_id:
                return folder
        except (OSError, ValueError):
            continue
    return None


def next_release_id(run_id: str, taken: set[str]) -> str:
    candidate, suffix = run_id, 1
    while candidate in taken:
        suffix += 1
        candidate = f"{run_id}-{suffix}"
    return candidate


def freeze(data_dir: Path, run_id: str, bucket: Bucket | None) -> Path:
    """Turn <D>/workspace/<run_id> into <D>/releases/<release_id> with its manifest.json.

    The workspace is moved, not copied: 3B.1 deletes the workspace of a published run, and a move
    within <D> is a rename, so the release folder never exists half written.
    """
    workspace = data_dir / "workspace" / run_id
    if not workspace.is_dir():
        frozen = find_frozen(data_dir, run_id)
        if frozen is None:
            raise ReleaseError(f"workspace {workspace} not found and no release of run {run_id} on disk")
        logger.info("run %s was already frozen as %s; publishing it", run_id, frozen.name)
        return frozen
    taken = disk_release_ids(data_dir) | {p.name for p in (data_dir / "releases").glob("*") if p.exists()}
    if bucket is not None:
        taken |= bucket.release_ids()
    release_id = next_release_id(run_id, taken)
    write_json(workspace / MANIFEST, build_manifest(workspace, data_dir, run_id, release_id))
    target = data_dir / "releases" / release_id
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(workspace, target)
    except OSError:  # another volume: copy next to the target, then rename
        partial = target.with_name(target.name + ".part")
        shutil.copytree(workspace, partial)
        os.replace(partial, target)
        shutil.rmtree(workspace)
    logger.info("froze workspace %s as release %s", workspace, target)
    return target


def verify_local(folder: Path, manifest: dict) -> None:
    """Every artifact on disk still has the SHA-256 of the manifest (releases are immutable)."""
    for name, sha in manifest["artifacts"].items():
        path = folder / name
        if not path.is_file():
            raise ReleaseError(f"{path} is listed in the manifest but missing")
        if sha256_file(path) != sha:
            raise ReleaseError(f"{path} differs from the manifest: the release on disk was modified")


def verify_bucket(bucket: Bucket, prefix: str, manifest: dict) -> None:
    """Every artifact is on the bucket under `prefix` with the SHA-256 of the manifest."""
    for name, sha in manifest["artifacts"].items():
        key = f"{prefix}/{name}"
        if bucket.size(key) is None:
            raise ReleaseError(f"s3://{bucket.name}/{key} is listed in the manifest but missing")
        if bucket.sha256(key) != sha:
            raise ReleaseError(f"s3://{bucket.name}/{key}: SHA-256 differs from the manifest")


def push_release(bucket: Bucket, folder: Path, manifest: dict) -> None:
    """Objects of the release, then manifest.json, then compare SHA-256 on the bucket.
    Pushing the same release again writes the same keys with the same content (3B.7)."""
    prefix = f"releases/{manifest['release_id']}"
    for name in manifest["artifacts"]:
        bucket.put_file(f"{prefix}/{name}", folder / name)
    manifest_bytes = (folder / MANIFEST).read_bytes()
    bucket.put_bytes(f"{prefix}/{MANIFEST}", manifest_bytes)
    verify_bucket(bucket, prefix, manifest)
    if bucket.sha256(f"{prefix}/{MANIFEST}") != hashlib.sha256(manifest_bytes).hexdigest():
        raise ReleaseError(f"s3://{bucket.name}/{prefix}/{MANIFEST}: SHA-256 differs after upload")
    logger.info("pushed %d objects and %s to s3://%s/%s/", len(manifest["artifacts"]), MANIFEST, bucket.name, prefix)


def run_ack(data_dir: Path, run_id: str) -> str | None:
    """traffic_crawl ack for the raw folder of the run (3B.3). Returns None, or why it failed."""
    raw = data_dir / "raw" / run_id
    if not raw.is_dir():
        return f"{raw} not found, no source to acknowledge"
    command = [sys.executable, "-m", "traffic_crawl", "ack", "--input", str(raw),
               "--state-dir", str(data_dir / "crawl")]
    try:
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    except OSError as exc:
        return f"cannot run traffic_crawl ack: {exc}"
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        return f"traffic_crawl ack exited {result.returncode}: {lines[-1] if lines else 'no output'}"
    return None


# ---------------------------------------------------------------- run records (3B.4)


def parse_record(body: bytes) -> dict:
    """A pipeline_run.json object, {} when the bytes are not one."""
    try:
        document = json.loads(body)
    except ValueError:
        return {}
    return document if isinstance(document, dict) else {}


def history_records(data_dir: Path) -> list[tuple[dict, bytes]]:
    """(object, pipeline_run.json bytes) of every valid line of pipeline_history.jsonl, oldest first.
    A line holds the same object as pipeline_run.json (3B.4); it is written back in that layout."""
    history = data_dir / HISTORY_FILE
    if not history.is_file():
        return []
    records = []
    for line in history.read_bytes().splitlines():
        record = parse_record(line)
        if record:
            records.append((record, encode(record)))
    return records


def run_record(data_dir: Path, run_id: str) -> bytes | None:
    """pipeline_run.json of run `run_id`: <D>/pipeline_run.json as written when it is that run,
    else the last line of pipeline_history.jsonl for that run; None when neither has it."""
    current = data_dir / RUN_FILE
    if current.is_file():
        body = current.read_bytes()
        if parse_record(body).get("run_id") == run_id:
            return body
    matches = [body for record, body in history_records(data_dir) if record.get("run_id") == run_id]
    return matches[-1] if matches else None


def attach_run_record(data_dir: Path, bucket: Bucket, release_id: str, body: bytes) -> bool:
    """3B.1: each release keeps a copy of the pipeline_run.json of the run that made it. Adds the
    copy to <D>/releases/<release_id>/ and to the bucket wherever it is missing, never replaces one
    (releases are immutable) and adds it to the bucket only once manifest.json is there.
    Returns True when a copy was added."""
    added = False
    local = data_dir / "releases" / release_id
    if local.is_dir() and not (local / RUN_FILE).exists():
        write_bytes(local / RUN_FILE, body)
        added = True
    key = f"releases/{release_id}/{RUN_FILE}"
    if bucket.size(f"releases/{release_id}/{MANIFEST}") is not None and bucket.size(key) is None:
        bucket.put_bytes(key, body)
        added = True
    return added


# ---------------------------------------------------------------- retention (3B.1)


def folder_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def apply_retention(data_dir: Path, bucket: Bucket, serving: str) -> None:
    """3B.1: keep the served release, the newest published, the baseline (release of `pipeline
    init`, data up to 2024) and at least one successful release before the served one; remove older
    published releases from disk and bucket alike. A release whose manifest.json is not on the bucket
    was never fully published (it may wait for `push`), so it is left alone. Logs both sizes."""
    on_disk = disk_release_ids(data_dir)
    published = sorted(r for r in bucket.release_ids() if bucket.size(f"releases/{r}/{MANIFEST}") is not None)
    if not published:
        return
    # The baseline is the first release of this data dir. Each release of <D> is frozen on its disk
    # before it is pushed and retention never removes the baseline, so it is the oldest published
    # release on disk. The bucket outlives <D> (MinIO volume): releases left there by an earlier
    # data dir are not on this disk, and must not be taken for the baseline.
    ours = [r for r in published if r in on_disk]
    baseline = ours[0] if ours else published[0]
    earlier = [r for r in published if r < serving]
    keep = {serving, baseline, published[-1], *earlier[-1:], bucket.served_release()}
    for release_id in published:
        if release_id in keep:
            continue
        if release_id in on_disk:
            shutil.rmtree(data_dir / "releases" / release_id)
        removed = bucket.delete_prefix(f"releases/{release_id}/")
        logger.info("retention: removed release %s (disk: %s, bucket objects: %d)", release_id,
                    release_id in on_disk, removed)
    disk_bytes = folder_size(data_dir / "releases") if (data_dir / "releases").is_dir() else 0
    bucket_bytes = sum(size for _, size in bucket.keys("releases/"))
    logger.info("retention: kept %s; releases use %.1f MB on disk, %.1f MB on s3://%s",
                sorted(k for k in keep if k), disk_bytes / 1e6, bucket_bytes / 1e6, bucket.name)


# ---------------------------------------------------------------- commands


def publish(data_dir: Path, run_id: str, *, client: Any = None,
            ack: Callable[[Path, str], str | None] | None = None) -> str:
    check_run_id(run_id)
    ack = ack or run_ack
    try:
        bucket: Bucket | None = open_bucket(client)
    except ReleaseError as exc:
        bucket_error: ReleaseError | None = exc
        bucket = None
    else:
        bucket_error = None
    folder = freeze(data_dir, run_id, bucket)  # frozen even without MinIO, so `push` can send it later
    manifest = check_manifest(load_json(folder / MANIFEST), folder.name, str(folder / MANIFEST))
    hint =(f"release {folder.name} is on disk; when MinIO works, run: "
            f"python -m pipeline.release push --data-dir {data_dir} --release-id {folder.name}")
    if bucket is None:
        raise ReleaseError(f"{bucket_error}; {hint}")
    try:
        push_release(bucket, folder, manifest)
        bucket.put_bytes(POINTER, encode(pointer_for(manifest)))
    except ReleaseError as exc:
        raise ReleaseError(f"{exc}; current.json is unchanged; {hint}") from None
    logger.info("current.json -> %s (data %s)", folder.name, manifest["data_version"])
    problem = ack(data_dir, run_id)
    if problem:
        # The release is served. Unacknowledged sources are picked again by the next crawl and
        # published again with the same data (3B.1), so this is a warning, not a failure.
        logger.warning("ack: %s; the next run will select these sources again", problem)
    warnings = ["ack failed"] if problem else []
    try:
        apply_retention(data_dir, bucket, folder.name)
    except Exception as exc:  # noqa: BLE001 - current.json already names this release
        # Removing old releases is housekeeping. Failing here would record the run as failed while
        # the release is served, and the next crawl would skip sources this release acknowledged.
        logger.warning("retention: %s; old releases are removed by the next publish", exc)
        warnings.append("retention failed")
    return f"published release {folder.name} (data {manifest['data_version']})" + "".join(f"; {w}" for w in warnings)


def push_status(data_dir: Path, *, client: Any = None) -> tuple[int, str]:
    files = [name for name in (HISTORY_FILE, RUN_FILE) if (data_dir / name).is_file()]
    if not files:
        return EXIT_SKIPPED, f"no {RUN_FILE} or {HISTORY_FILE} in {data_dir}"
    bucket = open_bucket(client)
    for name in files:  # history first: when pipeline_run.json says success, the history has it
        content_type = "application/x-ndjson" if name == HISTORY_FILE else "application/json"
        bucket.put_bytes(name, (data_dir / name).read_bytes(), content_type)
    # 3B.1: each release keeps a copy of the pipeline_run.json of the run that published it. The run
    # writes it after publish, so the copy is added here. A release whose copy is still missing (the
    # push-status of its run failed, then a later run replaced <D>/pipeline_run.json) gets it from
    # its line of pipeline_history.jsonl. A broken pipeline_run.json is pushed as written above;
    # the backend reports the problem.
    records = {}
    for record, body in history_records(data_dir):
        records[record.get("release_id")] = (record, body)
    if RUN_FILE in files:
        body = (data_dir / RUN_FILE).read_bytes()
        record = parse_record(body)
        records[record.get("release_id")] = (record, body)  # as written, rather than its history line
    on_bucket = bucket.release_ids() if records else set()
    copied = [release_id for release_id, (record, body) in sorted(records.items(), key=lambda item: str(item[0]))
              if record.get("status") == "success" and isinstance(release_id, str) and release_id in on_bucket
              and attach_run_record(data_dir, bucket, release_id, body)]
    tail = f"; copied {RUN_FILE} into release {', '.join(copied)}" if copied else ""
    return EXIT_OK, f"pushed {', '.join(files)} to the root of s3://{bucket.name}{tail}"


def rollback(release_id: str, *, client: Any = None) -> str:
    """Point current.json at an earlier release after checking it is still whole on the bucket.
    The release itself is never modified (3B.1)."""
    check_release_id(release_id)
    bucket = open_bucket(client)
    key = f"releases/{release_id}/{MANIFEST}"
    raw = bucket.read(key)
    if raw is None:
        raise ReleaseError(f"s3://{bucket.name}/{key} not found: release {release_id} is not on the bucket")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"s3://{bucket.name}/{key}: not valid JSON ({exc})") from None
    manifest = check_manifest(document, release_id, f"s3://{bucket.name}/{key}")
    try:
        verify_bucket(bucket, f"releases/{release_id}", manifest)
    except ReleaseError as exc:
        raise ReleaseError(f"{exc}; current.json is unchanged") from None
    previous = bucket.served_release()
    bucket.put_bytes(POINTER, encode(pointer_for(manifest)))
    return (f"current.json -> {release_id} (data {manifest['data_version']}, was {previous}); "
            f"the backend serves it at its next check of current.json")


def push(data_dir: Path, release_id: str, *, client: Any = None) -> str:
    """Push a release that is on disk but not on the bucket (publish could not reach MinIO).
    current.json is not changed: serve the release with `rollback --release-id`."""
    check_release_id(release_id)
    folder = data_dir / "releases" / release_id
    if not (folder / MANIFEST).is_file():
        raise ReleaseError(f"{folder / MANIFEST} not found: release {release_id} is not on disk")
    manifest = check_manifest(load_json(folder / MANIFEST), release_id, str(folder / MANIFEST))
    verify_local(folder, manifest)
    bucket = open_bucket(client)
    push_release(bucket, folder, manifest)
    # 3B.1: the release keeps a copy of the record of its run. push-status never adds it here: when
    # publish failed, pipeline run recorded the run as failed, without release_id.
    body = run_record(data_dir, manifest["run_id"])
    if body is None:
        logger.warning("no record of run %s in %s or %s: release %s has no copy of %s", manifest["run_id"],
                       RUN_FILE, HISTORY_FILE, release_id, RUN_FILE)
    else:
        attach_run_record(data_dir, bucket, release_id, body)
    return (f"pushed release {release_id} (data {manifest['data_version']}); to serve it: "
            f"python -m pipeline.release rollback --release-id {release_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.release",
                                     description="Publish releases to MinIO bucket serve (plan 3B.7)")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("publish", help="freeze the run workspace into a release and serve it")
    one.add_argument("--data-dir", type=Path, required=True)
    one.add_argument("--run-id", required=True)
    two = commands.add_parser("push-status", help="push pipeline_run.json and pipeline_history.jsonl")
    two.add_argument("--data-dir", type=Path, required=True)
    three = commands.add_parser("rollback", help="point current.json at an earlier release")
    three.add_argument("--release-id", required=True)
    four = commands.add_parser("push", help="push a release that is on disk to the bucket")
    four.add_argument("--data-dir", type=Path, required=True)
    four.add_argument("--release-id", required=True)
    args = parser.parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "publish":
            code, message = EXIT_OK, publish(args.data_dir, args.run_id)
        elif args.command == "push-status":
            code, message = push_status(args.data_dir)
        elif args.command == "rollback":
            code, message = EXIT_OK, rollback(args.release_id)
        else:
            code, message = EXIT_OK, push(args.data_dir, args.release_id)
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
