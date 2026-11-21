"""Thời gian UTC: dựng ``run_id`` và nhãn thời gian ISO (3B.1, 3B.4)."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_run_id(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%SZ")


def format_time(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
