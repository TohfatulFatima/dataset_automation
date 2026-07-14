"""Checksum helpers for verifying downloaded files."""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_of_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: str | Path, expected: str) -> bool:
    if not expected:
        return True
    return sha256_of_file(path) == expected.lower()
