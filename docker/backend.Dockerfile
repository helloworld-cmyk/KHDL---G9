# syntax=docker/dockerfile:1.7
# Backend API (FastAPI). Build context = repository root:
#   docker build -f docker/backend.Dockerfile -t khdl-g9/backend .
#
# Data is read at runtime, not baked into the image: set either S3_* (MinIO bucket
# `serve`, the plan v3.2 default) or TEAM7_DATA_ROOT (a mounted folder).
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Runtime dependencies only; test tools live in docker/requirements/backend-test.txt.
COPY docker/requirements/backend.txt /tmp/backend-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/backend-requirements.txt \
    && rm /tmp/backend-requirements.txt

# backend.config imports assets.config; no other assets module is needed at runtime.
COPY assets/__init__.py assets/config.py /app/assets/
COPY backend /app/backend

# The API only reads its artifacts and writes the S3 cache under /tmp, so it does not
# need root. The image stays writable for an optional TEAM7_DATA_ROOT mount.
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
