"""Handler for sources that require actually clicking a "Download" button
on the page (JS-triggered downloads, no stable direct file URL).

Manifest fields used:
  - url                -- the page to load
  - download_selector   -- CSS selector for the button/link that triggers the download
  - consent_selectors   -- comma-separated CSS selectors clicked first, in
                            order, best-effort (cookie banners, filter
                            pickers, etc.); missing ones are silently skipped
"""

from __future__ import annotations

from pathlib import Path

import requests

from dataset_automation.manifest import DatasetEntry

NAV_TIMEOUT_MS = 45_000
CLICK_TIMEOUT_MS = 8_000
DOWNLOAD_TIMEOUT_MS = 60_000


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "the 'playwright' package (and its chromium browser) is required for source_type=browser; "
            "install with `pip install playwright && playwright install chromium`"
        ) from exc

    if not entry.download_selector:
        raise ValueError(f"dataset {entry.id!r} has source_type=browser but no download_selector set")

    dest_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(accept_downloads=True)
        try:
            page.goto(entry.url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")

            for selector in entry.consent_selectors:
                try:
                    page.click(selector, timeout=CLICK_TIMEOUT_MS)
                except Exception:
                    pass  # best-effort: banner/filter may not appear on every run

            with page.expect_download(timeout=DOWNLOAD_TIMEOUT_MS) as download_info:
                page.click(entry.download_selector, timeout=CLICK_TIMEOUT_MS)
            download = download_info.value

            # Preserve the real file extension (csv/xlsx/json/...) so the
            # caller can tell how to parse it -- the requested dest_path is
            # just a generic placeholder name.
            suggested = download.suggested_filename
            actual_dest = dest_path.with_name(suggested) if suggested else dest_path
            download.save_as(actual_dest)
        finally:
            browser.close()

    return actual_dest
