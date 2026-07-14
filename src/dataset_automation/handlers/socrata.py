"""Handler for Socrata-powered open-data portals (data.cityofnewyork.us,
data.chhs.ca.gov, data.gov's Socrata-backed catalogs, many US city/state
portals). The manifest `url` should be a full SODA API resource URL, e.g.

    https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$limit=50000

An app token (set via `api_key_env`) is optional but raises rate limits and
is required for large/production usage.
"""

from __future__ import annotations

from pathlib import Path

import requests

from dataset_automation.manifest import DatasetEntry


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    from dataset_automation.downloader import stream_download

    headers = {"X-App-Token": api_key} if api_key else {}
    return stream_download(session, entry.url, dest_path, headers=headers)
