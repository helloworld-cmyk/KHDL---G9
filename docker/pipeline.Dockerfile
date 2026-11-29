# syntax=docker/dockerfile:1.7
# One-shot pipeline runner (plan 6.4 step 1: the service runs on demand, not always).
#   docker build -f docker/pipeline.Dockerfile -t khdl-g9/pipeline .
#   docker run --rm -v "$PWD/data:/app/data" --env-file .env khdl-g9/pipeline run
#
# The pipeline shells out to `traffic_crawl` and `python -m assets.*`, and the image
# also ships `context_crawl` for the city-context data, so the union of their
# dependencies is installed from docker/requirements/pipeline.txt (pandas<3).
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/data

WORKDIR /app

COPY docker/requirements/pipeline.txt /tmp/pipeline-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/pipeline-requirements.txt \
    && rm /tmp/pipeline-requirements.txt

COPY assets /app/assets
COPY traffic_crawl /app/traffic_crawl
COPY context_crawl /app/context_crawl
COPY pipeline /app/pipeline

# The pipeline working tree (plan 3B.1); Compose mounts the host `./data` here.
VOLUME ["/app/data"]

ENTRYPOINT ["python", "-m", "pipeline"]
# `--data-dir` comes from DATA_DIR, so the tier is the only per-run choice.
CMD ["run"]
