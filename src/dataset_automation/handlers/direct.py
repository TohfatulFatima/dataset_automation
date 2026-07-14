"""Handler for plain HTTP(S) file downloads (no API involved)."""

from __future__ import annotations

from pathlib import Path

import requests

from dataset_automation.manifest import DatasetEntry


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    from dataset_automation.downloader import stream_download

    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return stream_download(session, entry.url, dest_path, headers=headers)
