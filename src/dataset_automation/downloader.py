"""Core download engine: HTTP session, streaming/resumable downloads, and the
parallel runner that drives all manifest entries through their handlers."""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from dataset_automation.handlers import get_handler
from dataset_automation.manifest import DatasetEntry
from dataset_automation.utils.checksum import verify_sha256

logger = logging.getLogger("dataset_automation")

DEFAULT_TIMEOUT = 60  # seconds, per HTTP request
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
            # Already fully downloaded per server; treat existing part as complete.
            part_path.rename(dest_path)
            return dest_path
        if resume_from and resp.status_code != 206:
            # Server ignored the Range request; restart from scratch.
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
    path: str | None = None
    error: str | None = None
    duration_s: float = 0.0


def download_entry(entry: DatasetEntry, output_dir: Path, session: requests.Session, force: bool = False) -> DownloadResult:
    start = time.monotonic()
    handler = get_handler(entry.source_type)

    api_key = os.environ.get(entry.api_key_env) if entry.api_key_env else None
    if entry.api_key_env and not api_key:
        logger.warning(
            "dataset %s: env var %s not set; proceeding without it (may hit rate limits or fail)",
            entry.id,
            entry.api_key_env,
        )

    dest_name = entry.output_filename or _filename_from_url(entry.url)
    dest_path = output_dir / entry.id / dest_name

    if dest_path.exists() and not force:
        if entry.sha256 and not verify_sha256(dest_path, entry.sha256):
            logger.info("dataset %s: existing file failed checksum, re-downloading", entry.id)
        else:
            return DownloadResult(entry.id, entry.name, "skipped", str(dest_path), duration_s=time.monotonic() - start)

    try:
        result_path = handler(entry=entry, dest_path=dest_path, session=session, api_key=api_key)
        if entry.sha256 and not verify_sha256(result_path, entry.sha256):
            raise ValueError(f"sha256 mismatch for {entry.id}: expected {entry.sha256}")
        return DownloadResult(entry.id, entry.name, "ok", str(result_path), duration_s=time.monotonic() - start)
    except Exception as exc:  # noqa: BLE001 - report per-dataset, don't kill the batch
        logger.error("dataset %s failed: %s", entry.id, exc)
        return DownloadResult(entry.id, entry.name, "failed", error=str(exc), duration_s=time.monotonic() - start)


def run(
    entries: list[DatasetEntry],
    output_dir: Path,
    workers: int = 4,
    dry_run: bool = False,
    force: bool = False,
) -> list[DownloadResult]:
    if dry_run:
        return [
            DownloadResult(e.id, e.name, "skipped", error="dry-run") for e in entries
        ]

    session = build_session()
    results: list[DownloadResult] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(download_entry, entry, output_dir, session, force): entry
            for entry in entries
        }
        for future in as_completed(futures):
            results.append(future.result())

    order = {e.id: i for i, e in enumerate(entries)}
    results.sort(key=lambda r: order[r.id])
    return results
