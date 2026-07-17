"""Core pipeline: fetch a dataset's raw file via its source handler, apply
refresh_mode (full overwrite vs. append-only-new-rows), and sync the result
to OneDrive as .xlsx -- run in parallel across all due manifest entries."""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from dataset_automation import dedup, excel_io, scheduler
from dataset_automation.handlers import get_handler
from dataset_automation.manifest import DatasetEntry
from dataset_automation.onedrive import OneDriveClient

logger = logging.getLogger("dataset_automation")

DEFAULT_TIMEOUT = 60
CHUNK_SIZE = 1024 * 256


def build_session(total_retries: int = 5, backoff_factor: float = 1.5) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=total_retries,
        connect=total_retries,
        read=total_retries,
        status=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "HEAD"),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({"User-Agent": "dataset-automation/1.0 (+https://github.com)"})
    return session


def _filename_from_url(url: str) -> str:
    name = Path(urlparse(url).path).name
    return name or "downloaded_file"


def stream_download(
    session: requests.Session,
    url: str,
    dest_path: Path,
    headers: dict | None = None,
    resume: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
) -> Path:
    """Stream a URL to disk, resuming a partial `.part` file when possible."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_suffix(dest_path.suffix + ".part")
    req_headers = dict(headers or {})

    mode = "wb"
    resume_from = 0
    if resume and part_path.exists():
        resume_from = part_path.stat().st_size
        req_headers["Range"] = f"bytes={resume_from}-"
        mode = "ab"

    with session.get(url, headers=req_headers, stream=True, timeout=timeout) as resp:
        if resp.status_code == 416:
            part_path.rename(dest_path)
            return dest_path
        if resume_from and resp.status_code != 206:
            resume_from = 0
            mode = "wb"
        resp.raise_for_status()

        with open(part_path, mode) as f:
            for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                if chunk:
                    f.write(chunk)

    part_path.rename(dest_path)
    return dest_path


@dataclass
class DownloadResult:
    id: str
    name: str
    status: str  # "ok", "skipped", "failed"
    remote_path: str | None = None
    rows_added: int | None = None
    rows_total: int | None = None
    error: str | None = None
    duration_s: float = 0.0


def _remote_path_for(entry: DatasetEntry) -> str:
    filename = entry.output_filename or f"{entry.id}.xlsx"
    if not filename.lower().endswith(".xlsx"):
        filename += ".xlsx"
    return "/".join(p.strip("/") for p in (entry.onedrive_folder, filename) if p.strip("/"))


def process_entry(
    entry: DatasetEntry,
    onedrive: OneDriveClient,
    workdir: Path,
    session: requests.Session,
    force: bool = False,
) -> DownloadResult:
    start = time.monotonic()
    remote_path = _remote_path_for(entry)

    try:
        metadata = None if force else onedrive.get_metadata(remote_path)
        last_modified = None
        if metadata and metadata.get("lastModifiedDateTime"):
            last_modified = pd.to_datetime(metadata["lastModifiedDateTime"]).to_pydatetime()

        if not force and not scheduler.is_due(entry.frequency, last_modified):
            return DownloadResult(entry.id, entry.name, "skipped", remote_path, error="not due yet", duration_s=time.monotonic() - start)

        api_key = os.environ.get(entry.api_key_env) if entry.api_key_env else None
        if entry.api_key_env and not api_key:
            logger.warning("dataset %s: env var %s not set; proceeding without it", entry.id, entry.api_key_env)

        handler = get_handler(entry.source_type)
        raw_dest = workdir / entry.id / _filename_from_url(entry.url)
        raw_path = handler(entry=entry, dest_path=raw_dest, session=session, api_key=api_key)

        new_df = excel_io.read_table(raw_path)

        if entry.refresh_mode == "new_rows_only":
            previous_bytes = onedrive.download(remote_path)
            previous_df = pd.read_excel(BytesIO(previous_bytes)) if previous_bytes else None
            new_rows = dedup.compute_new_rows(previous_df, new_df, entry.dedup_key_type, entry.dedup_key_column)
            final_df = dedup.merge(previous_df, new_rows)
            rows_added = len(new_rows)
        else:
            final_df = new_df
            rows_added = len(new_df)

        local_xlsx = workdir / entry.id / Path(remote_path).name
        excel_io.write_xlsx(final_df, local_xlsx)
        onedrive.upload(remote_path, local_xlsx)

        return DownloadResult(
            entry.id, entry.name, "ok", remote_path,
            rows_added=rows_added, rows_total=len(final_df), duration_s=time.monotonic() - start,
        )
    except Exception as exc:  # noqa: BLE001 - report per-dataset, don't kill the batch
        logger.error("dataset %s failed: %s", entry.id, exc)
        return DownloadResult(entry.id, entry.name, "failed", remote_path, error=str(exc), duration_s=time.monotonic() - start)


def run(
    entries: list[DatasetEntry],
    workdir: Path,
    onedrive: OneDriveClient,
    workers: int = 4,
    dry_run: bool = False,
    force: bool = False,
) -> list[DownloadResult]:
    if dry_run:
        return [DownloadResult(e.id, e.name, "skipped", error="dry-run") for e in entries]

    session = build_session()
    results: list[DownloadResult] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(process_entry, entry, onedrive, workdir, session, force): entry
            for entry in entries
        }
        for future in as_completed(futures):
            results.append(future.result())

    order = {e.id: i for i, e in enumerate(entries)}
    results.sort(key=lambda r: order[r.id])
    return results
