# syntax=docker/dockerfile:1.7
# One-shot pipeline runner (plan 6.4 step 1: the service runs on demand, not always).
#   docker build -f docker/pipeline.Dockerfile -t khdl-g9/pipeline .
#   docker run --rm -v "$PWD/stage:/data" --env-file .env khdl-g9/pipeline run --data-dir /data
#
# The pipeline shells out to `traffic_crawl` and `python -m assets.*`, so the union of
# their dependencies is installed from docker/requirements/pipeline.txt (pandas<3).
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/data

WORKDIR /app

COPY docker/requirements/pipeline.txt /tmp/pipeline-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/pipeline-requirements.txt \
    && rm /tmp/pipeline-requirements.txt

COPY assets /app/assets
COPY traffic_crawl /app/traffic_crawl
COPY pipeline /app/pipeline

# <stage> shared by the compose services and by pipeline runs.
VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "pipeline"]
CMD ["run", "--data-dir", "/data"]
