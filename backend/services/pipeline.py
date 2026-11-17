"""Pipeline status (plan 3B.4, 3B.6): /pipeline/runs and the pipeline fields of /health.

pipeline_run.json (latest run) and pipeline_history.jsonl (every run, append-only) are read on
request, not at startup: the pipeline rewrites them after every run, including failed and
no_new_data runs that do not restart the backend. A read is reused for `ttl` seconds.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from pydantic import ValidationError

from ..config import PIPELINE_HISTORY_FILE, PIPELINE_RUN_FILE
from ..errors import ApiError, ErrorCode
from ..schemas import PipelineRun, PipelineRunsResponse
from ..storage import ObjectSource, SourceError
from . import envelope_fields

logger = logging.getLogger("backend")


class PipelineFileError(Exception):
    """A pipeline status file exists but cannot be read or does not match plan 3B.4."""

    def __init__(self, file: str, reason: str, message: str):
        super().__init__(f"{file}: {reason}: {message}")
        self.file = file
        self.reason = reason  # unreadable | invalid_schema
        self.message = message


def _validation_message(exc: ValidationError) -> str:
    first = exc.errors()[0]
    return f"{'.'.join(str(p) for p in first['loc']) or '(root)'}: {first['msg']}"


def parse_run(raw: bytes) -> PipelineRun:
    try:
        return PipelineRun.model_validate_json(raw)
    except ValidationError as exc:
        raise PipelineFileError(PIPELINE_RUN_FILE, "invalid_schema", _validation_message(exc)) from None


def parse_history(raw: bytes) -> list[PipelineRun]:
    """One run per non-blank line, in file (chronological) order."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PipelineFileError(PIPELINE_HISTORY_FILE, "invalid_schema", f"not UTF-8 ({exc})") from None
    runs = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            runs.append(PipelineRun.model_validate_json(line))
        except ValidationError as exc:
            raise PipelineFileError(PIPELINE_HISTORY_FILE, "invalid_schema",
                                    f"line {number}: {_validation_message(exc)}") from None
    return runs


class PipelineStatusReader:
    """Reads the two status files from a source (bucket root or data folder), cached for `ttl` s."""

    def __init__(self, source: ObjectSource, ttl: float):
        self.source = source
        self.ttl = ttl
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def _cached(self, name: str, parse: Callable[[bytes], Any], missing: Any) -> Any:
        """Parsed content of `name`, `missing` when it does not exist. Raises PipelineFileError
        (cached like a value, so a broken file is not re-read on every request)."""
        with self._lock:
            hit = self._cache.get(name)
            if hit is None or time.monotonic() - hit[0] >= self.ttl:
                try:
                    raw = self.source.read(name)
                    value: Any = missing if raw is None else parse(raw)
                except SourceError as exc:
                    value = PipelineFileError(name, "unreadable", str(exc))
                except PipelineFileError as exc:
                    value = exc
                hit = (time.monotonic(), value)
                self._cache[name] = hit
        if isinstance(hit[1], PipelineFileError):
            raise hit[1]
        return hit[1]

    def latest(self) -> PipelineRun | None:
        return self._cached(PIPELINE_RUN_FILE, parse_run, None)

    def history(self) -> list[PipelineRun]:
        return self._cached(PIPELINE_HISTORY_FILE, parse_history, [])


NO_PIPELINE_FIELDS = {"last_updated": None, "pipeline_status": None, "pipeline_run_id": None, "new_data": None}


def health_fields(reader: PipelineStatusReader) -> dict[str, Any]:
    """The four /health fields of plan 3B.6. All null before pipeline_run.json exists, and when a
    status file is unreadable or invalid: /health must answer, so the problem is logged here and
    reported with its reason by /pipeline/runs."""
    try:
        latest = reader.latest()
        if latest is None:
            return dict(NO_PIPELINE_FIELDS)
        successes = [run for run in reader.history() if run.status == "success"]
    except PipelineFileError as exc:
        logger.warning("pipeline status for /health: %s", exc)
        return dict(NO_PIPELINE_FIELDS)
    if latest.status == "success" and all(run.run_id != latest.run_id for run in successes):
        successes.append(latest)  # the history object may be pushed after pipeline_run.json
    last_success = successes[-1] if successes else None
    return {"last_updated": last_success.finished_at if last_success else None,
            "pipeline_status": latest.status, "pipeline_run_id": latest.run_id,
            "new_data": list(last_success.new_data) if last_success else None}


def list_runs(reader: PipelineStatusReader, limit: int) -> PipelineRunsResponse:
    """Runs of pipeline_history.jsonl, newest first. No file yet: an empty list (plan 6.8: not
    having run is not a missing artifact). An unreadable or invalid file: 503 naming it."""
    try:
        runs = list(reversed(reader.history()))
    except PipelineFileError as exc:
        raise ApiError(ErrorCode.ARTIFACT_UNAVAILABLE, f"{exc.file} cannot be served: {exc.message}",
                       {"file": exc.file, "reason": exc.reason, "message": exc.message}) from None
    page = runs[:limit]
    return PipelineRunsResponse(**envelope_fields(), data=page, total=len(runs), returned=len(page),
                                truncated=len(runs) > len(page))
