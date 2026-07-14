"""Handler for CKAN-powered open-data portals (data.gov, EU open data,
most national/regional government portals, etc).

The manifest `url` may be either:
  - a CKAN `package_show` API URL, e.g.
    https://catalog.data.gov/api/3/action/package_show?id=<dataset-slug>
  - a normal dataset page URL, e.g.
    https://catalog.data.gov/dataset/<dataset-slug>
    (rewritten to the API URL above automatically)

`output_format` (csv, json, zip, xlsx, ...) is used to pick a specific
resource when a package has multiple; otherwise the first resource is used.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import requests

from dataset_automation.manifest import DatasetEntry

DEFAULT_TIMEOUT = 30


def _package_show_url(url: str) -> str:
    if "package_show" in url:
        return url
    parsed = urlparse(url)
    slug = parsed.path.rstrip("/").rsplit("/", 1)[-1]
    return f"{parsed.scheme}://{parsed.netloc}/api/3/action/package_show?id={slug}"


def _pick_resource(resources: list[dict], output_format: str) -> dict:
    if not resources:
        raise ValueError("CKAN package has no resources to download")
    if output_format:
        for res in resources:
            if (res.get("format") or "").strip().lower() == output_format.strip().lower():
                return res
    return resources[0]


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    from dataset_automation.downloader import stream_download

    api_url = _package_show_url(entry.url)
    headers = {"Authorization": api_key} if api_key else {}
    resp = session.get(api_url, headers=headers, timeout=DEFAULT_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("success", False):
        raise ValueError(f"CKAN package_show failed for {api_url}: {payload.get('error')}")

    resources = payload["result"].get("resources", [])
    resource = _pick_resource(resources, entry.output_format)
    resource_url = resource.get("url")
    if not resource_url:
        raise ValueError(f"CKAN resource for {entry.id} has no download url")

    return stream_download(session, resource_url, dest_path)
