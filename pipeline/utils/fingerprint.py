"""Băm nội dung file: 12 ký tự đầu SHA-256 (quy ước python, 3B.4)."""

from __future__ import annotations

import hashlib
from pathlib import Path


def file_fingerprint(path: Path, n: int = 12) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:n]
