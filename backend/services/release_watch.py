"""Serve a newly published release without restarting the backend (plan 3B.3, step reload).

Under plan v3.2 the server checks current.json every `release_poll_seconds`. When it names a
release other than the one served (a publish or a rollback), the new store is loaded in a worker
thread while the old one keeps answering, then swapped in. A release that cannot be loaded is
logged and the old store stays.
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import FastAPI

from ..config import CURRENT_POINTER_FILE
from ..loaders import RequiredDataError, load_store
from ..storage import ObjectSource, S3Source, SourceError, parse_pointer

logger = logging.getLogger("backend")


def reload_if_changed(app: FastAPI, source: ObjectSource) -> bool:
    """Load the release current.json names when it is not the one served. True when swapped."""
    where = source.describe(CURRENT_POINTER_FILE)
    try:
        raw = source.read(CURRENT_POINTER_FILE)
        if raw is None:
            return False
        pointer = parse_pointer(raw, where)
    except (SourceError, ValueError) as exc:
        logger.warning("release check skipped: %s", exc)
        return False
    store = app.state.store
    served = store.release.release_id if store is not None and store.release is not None else None
    # A release that failed to load is not retried until current.json names another one:
    # loading parses the whole parquet, so retrying every poll would keep the CPU busy.
    if pointer.release_id in (served, getattr(app.state, "failed_release", None)):
        return False
    try:
        new_store = load_store(app.state.settings)
    except RequiredDataError as exc:
        app.state.failed_release = pointer.release_id
        logger.warning("release %s not loaded, still serving %s: %s", pointer.release_id, served or "nothing",
                       "; ".join(exc.problems))
        return False
    app.state.failed_release = None
    app.state.store = new_store
    logger.info("now serving release %s (was %s)", new_store.release.release_id if new_store.release else "?",
                served or "nothing")
    return True


async def watch_release(app: FastAPI, interval: float) -> None:
    """Run reload_if_changed every `interval` seconds until cancelled."""
    source = S3Source(app.state.settings.s3)
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(reload_if_changed, app, source)
        except Exception:  # keep watching: the next check may succeed
            logger.exception("release check failed")
