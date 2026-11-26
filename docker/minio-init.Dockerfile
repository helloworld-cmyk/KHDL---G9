# syntax=docker/dockerfile:1.7
# One-shot bucket creation for MinIO (plan 3B.1 "hai bucket `serve` và `raw`").
#
# Replaces the third-party `mc` image that used to run `mc mb`: boto3 is pinned
# to the same version as backend/requirements.txt and
# docker/requirements/pipeline.txt, so the S3 client is the one the team already
# tests against.
#
#   docker build -f docker/minio-init.Dockerfile -t khdl-g9/minio-init .
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m pip install "boto3==1.44.5"

COPY docker/minio_init.py /usr/local/bin/minio_init.py

ENTRYPOINT ["python", "/usr/local/bin/minio_init.py"]
