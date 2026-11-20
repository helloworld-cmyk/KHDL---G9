"""Where the backend reads its data (plan v3.2, 3B.1).

- Disk (S3_* unset): files under Settings.root, laid out like the repository (repo root by default,
  TEAM7_DATA_ROOT for another folder). pipeline_run.json and pipeline_history.jsonl sit in the root.
- MinIO (S3_* set): bucket `serve`. Object `current.json` names the release being served; the
  artifacts under `releases/<release_id>/` are downloaded once into a local cache and loaded from
  there by the same readers as on disk (plan 3B.1 allows a local cache of downloaded data).
  pipeline_run.json and pipeline_history.jsonl are read from the bucket root.

The backend only reads: nothing is ever written to the bucket or to the data folder.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Protocol

from .config import CURRENT_POINTER_FILE, S3Settings, Settings

logger = logging.getLogger("backend")

# release_id becomes a folder name of the cache: one path segment, no "..", no separators.
SAFE_RELEASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
HEX = re.compile(r"^[0-9a-f]+$")
POINTER_FIELDS = ("release_id", "release_path", "run_id", "data_version", "dataset_version")
MISSING_KEY_CODES = {"NoSuchKey", "404", "NotFound"}


class SourceError(OSError):
    """The data source cannot be read (MinIO unreachable, access denied, missing bucket, ...)."""


class ReleaseError(RuntimeError):
    """The release to serve cannot be resolved or downloaded; the server must not start."""


class ObjectSource(Protocol):
    def read(self, key: str) -> bytes | None:
        """Content of `key`, None when it does not exist. Raises SourceError when unreadable."""

    def describe(self, key: str) -> str:
        """Location of `key` for messages."""


class DiskSource:
    """Files under a folder; a key is a path relative to it."""

    def __init__(self, root: Path):
        self.root = root

    def describe(self, key: str) -> str:
        return (self.root / key).as_posix()

    def read(self, key: str) -> bytes | None:
        path = self.root / key
        if not path.is_file():
            return None
        try:
            return path.read_bytes()
        except OSError as exc:
            raise SourceError(f"{self.describe(key)}: {type(exc).__name__}: {exc}") from None


def make_client(s3: S3Settings) -> Any:
    """boto3 S3 client for MinIO: path-style addressing, short connect timeout, standard retries."""
    import boto3  # imported here: only needed when S3_* is set
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=s3.endpoint, aws_access_key_id=s3.access_key, aws_secret_access_key=s3.secret_key,
        region_name=s3.region,
        config=Config(s3={"addressing_style": "path"}, connect_timeout=5, read_timeout=60,
                      retries={"max_attempts": 3, "mode": "standard"}))


class S3Source:
    """Read-only access to one bucket. The client is created on first use and shared by threads
    (boto3 clients are thread-safe)."""

    def __init__(self, s3: S3Settings):
        self.s3 = s3
        self._client: Any = None
        self._lock = threading.Lock()

    def describe(self, key: str) -> str:
        return f"s3://{self.s3.bucket}/{key}"

    def _get(self, key: str) -> dict | None:
        from botocore.exceptions import BotoCoreError, ClientError

        with self._lock:
            if self._client is None:
                self._client = make_client(self.s3)
        try:
            return self._client.get_object(Bucket=self.s3.bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in MISSING_KEY_CODES:
                return None
            raise SourceError(f"{self.describe(key)}: {code or 'error'} ({exc})") from None
        except BotoCoreError as exc:
            raise SourceError(f"{self.describe(key)}: {exc}") from None

    def read(self, key: str) -> bytes | None:
        from botocore.exceptions import BotoCoreError

        response = self._get(key)
        if response is None:
            return None
        body = response["Body"]
        try:
            return body.read()
        except BotoCoreError as exc:
            raise SourceError(f"{self.describe(key)}: {exc}") from None
        finally:
            body.close()

    def keys(self, prefix: str) -> list[str]:
        """Keys of the objects under `prefix`. Raises SourceError when the bucket cannot be listed."""
        from botocore.exceptions import BotoCoreError, ClientError

        with self._lock:
            if self._client is None:
                self._client = make_client(self.s3)
        try:
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self.s3.bucket, Prefix=prefix)
            return [item["Key"] for page in pages for item in page.get("Contents", [])]
        except (BotoCoreError, ClientError) as exc:
            raise SourceError(f"{self.describe(prefix)}: cannot list ({exc})") from None

    def download(self, key: str, target: Path) -> bool:
        """Stream `key` to `target` (written whole or not at all). False when it does not exist."""
        from botocore.exceptions import BotoCoreError

        response = self._get(key)
        if response is None:
            return False
        body = response["Body"]
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        try:
            with partial.open("wb") as handle:
                shutil.copyfileobj(body, handle, 1 << 20)
            os.replace(partial, target)
        except BotoCoreError as exc:
            raise SourceError(f"{self.describe(key)}: {exc}") from None
        finally:
            body.close()
            partial.unlink(missing_ok=True)
        return True


def status_source(settings: Settings) -> ObjectSource:
    """Where pipeline_run.json and pipeline_history.jsonl are read: bucket root or data root."""
    return DiskSource(settings.root) if settings.s3 is None else S3Source(settings.s3)


@dataclass(frozen=True)
class ReleasePointer:
    """Object current.json of bucket serve (plan 3B.1): the release being served."""

    release_id: str
    release_path: str  # "releases/<release_id>"
    run_id: str
    data_version: str  # first 12 hex characters of the SHA-256 of traffic_clean.parquet
    dataset_version: str  # full SHA-256 of traffic_clean.parquet


def parse_pointer(raw: bytes, where: str) -> ReleasePointer:
    """Raises ValueError naming the problem."""
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{where}: not valid JSON ({exc})") from None
    if not isinstance(document, dict):
        raise ValueError(f"{where}: expected a JSON object")
    missing = [name for name in POINTER_FIELDS if not isinstance(document.get(name), str) or not document[name]]
    if missing:
        raise ValueError(f"{where}: missing or empty {missing}")
    release_id, data_version, dataset_version = (document["release_id"], document["data_version"],
                                                 document["dataset_version"])
    if not SAFE_RELEASE_ID.match(release_id):
        raise ValueError(f"{where}: release_id {release_id!r} must be one name of letters, digits, '.', '_', '-'")
    if document["release_path"].rstrip("/") != f"releases/{release_id}":
        raise ValueError(f"{where}: release_path {document['release_path']!r} must be 'releases/{release_id}'")
    if len(data_version) != 12 or not HEX.match(data_version):
        raise ValueError(f"{where}: data_version must be 12 lowercase hex characters")
    if len(dataset_version) != 64 or not HEX.match(dataset_version) or not dataset_version.startswith(data_version):
        raise ValueError(f"{where}: dataset_version must be the 64-character SHA-256 starting with data_version")
    return ReleasePointer(release_id=release_id, release_path=f"releases/{release_id}", run_id=document["run_id"],
                          data_version=data_version, dataset_version=dataset_version)


def resolve_release(settings: Settings, source: S3Source | None = None
                    ) -> tuple[Settings, ReleasePointer | None]:
    """Settings whose `root` holds the artifacts to load, and the release they come from.

    On disk: `settings` unchanged and no release. Under v3.2: the local copy of the release that
    current.json points to. Every declared artifact present in the release is downloaded; one
    that is absent is simply not copied, so its reader reports it as not_found like on disk.
    A release is immutable, so a file already in the cache is reused. Raises ReleaseError.
    """
    if settings.s3 is None:
        return settings, None
    source = source or S3Source(settings.s3)
    where = source.describe(CURRENT_POINTER_FILE)
    try:
        raw = source.read(CURRENT_POINTER_FILE)
        if raw is None:
            raise ReleaseError(f"{where} not found: no release has been published to bucket "
                               f"'{settings.s3.bucket}' yet")
        pointer = parse_pointer(raw, where)
        folder = settings.s3.cache_dir / pointer.release_id
        downloaded, absent = 0, []
        for artifact in settings.required + settings.optional:
            target = folder / artifact.path
            if artifact.per_city:
                # one <city>.parquet per city directly under the folder; other files are not served
                prefix = f"{pointer.release_path}/{artifact.path.as_posix()}/"
                names = [key[len(prefix):] for key in source.keys(prefix)]
                names = [name for name in names if "/" not in name and name.endswith(".parquet")]
                for name in names:
                    if not (target / name).is_file() and source.download(prefix + name, target / name):
                        downloaded += 1
                if not names:
                    absent.append(artifact.name)
                continue
            if target.is_file():
                continue
            if source.download(f"{pointer.release_path}/{artifact.path.as_posix()}", target):
                downloaded += 1
            else:
                absent.append(artifact.name)
    except SourceError as exc:
        raise ReleaseError(f"cannot read bucket '{settings.s3.bucket}': {exc}") from None
    except ValueError as exc:
        raise ReleaseError(str(exc)) from None
    except OSError as exc:  # the local cache cannot be written
        raise ReleaseError(f"cannot write the release cache under {settings.s3.cache_dir}: "
                           f"{type(exc).__name__}: {exc}") from None
    logger.info("release %s (run %s, data %s) from %s: %d file(s) downloaded to %s, not in release: %s",
                pointer.release_id, pointer.run_id, pointer.data_version, settings.s3.endpoint, downloaded,
                folder, absent or "none")
    return replace(settings, root=folder, s3=None), pointer
