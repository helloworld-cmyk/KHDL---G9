"""Kiểm tra một module đã có code chưa (bước chưa làm thì ghi ``skipped``)."""

from __future__ import annotations

import importlib.util


def module_available(name: str) -> bool:
    """Bước đã có code chưa: kiểm bằng ``importlib.util.find_spec``."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False
