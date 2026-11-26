"""Create the two MinIO buckets of plan 3B.1 / 3B.7, then exit.

The previous Compose file ran `mc mb` from a third-party `mc` image. `mc` is no
longer published as an image either, and two `CreateBucket` calls are cheaper
than pinning another tool: this uses boto3, the same client the backend and the
pipeline already depend on.

Idempotent: an existing bucket is left untouched, so the service can run again
on every `docker compose up`. A MinIO that never answers exits non-zero, which
stops the stack instead of starting a backend with no bucket to read.
"""

from __future__ import annotations

import os
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError

BUCKETS = ("raw", "serve")
WAIT_SECONDS = 60


def make_client(endpoint: str, access_key: str, secret_key: str):
    """boto3 S3 client for MinIO, configured as backend/storage.py does."""
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",  # MinIO ignores it; botocore needs one
        config=Config(
            signature_version="s3v4",
            retries={"max_attempts": 5, "mode": "standard"},
        ),
    )


def ensure_buckets(client) -> None:
    for bucket in BUCKETS:
        try:
            client.head_bucket(Bucket=bucket)
            print(f"bucket {bucket}: already there")
            continue
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in {"404", "NoSuchBucket"}:
                raise
        client.create_bucket(Bucket=bucket)
        print(f"bucket {bucket}: created")


def main() -> int:
    endpoint = os.environ.get("S3_ENDPOINT", "http://minio:9000")
    access_key = os.environ.get("S3_ACCESS_KEY", "")
    secret_key = os.environ.get("S3_SECRET_KEY", "")
    if not access_key or not secret_key:
        print(
            "S3_ACCESS_KEY and S3_SECRET_KEY must be set (see .env.example)",
            file=sys.stderr,
        )
        return 1

    client = make_client(endpoint, access_key, secret_key)
    deadline = time.monotonic() + WAIT_SECONDS
    while True:
        try:
            ensure_buckets(client)
            return 0
        except (EndpointConnectionError, BotoCoreError) as exc:
            if time.monotonic() >= deadline:
                print(
                    f"MinIO at {endpoint} did not answer in {WAIT_SECONDS}s: {exc}",
                    file=sys.stderr,
                )
                return 1
            time.sleep(2)
        except ClientError as exc:
            # Credentials rejected, policy refused, etc: retrying cannot fix it.
            print(f"bucket setup failed: {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
