# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build & Test Commands

```bash
pip install -e .                          # install in editable mode
pip install pytest                        # test runner (not in project deps)
python -m pytest tests/ -q                # run all tests
python -m pytest tests/test_dedup.py -q   # run one test file
python -m pytest tests/test_dedup.py::test_date_dedup_keeps_only_newer_rows  # single test

python -m dataset_automation.cli --manifest manifests/datasets.xlsx --dry-run  # validate manifest without downloading
```

There is no linter or type-checker configured.

## Architecture

Manifest-driven pipeline that downloads ~150 public datasets on independent schedules and syncs them to OneDrive as `.xlsx`. A single daily GitHub Actions cron triggers the CLI; the scheduler decides per-dataset whether it's due based on the OneDrive file's own `lastModifiedDateTime` (no separate state store).

### Pipeline flow (CLI entry point: `src/dataset_automation/cli.py`)

1. **Manifest** (`manifest.py`) — parses `manifests/datasets.xlsx` into `DatasetEntry` dataclasses. Validates required fields, source types, frequencies, and dedup config.
2. **Scheduler** (`scheduler.py`) — `is_due(frequency, last_modified)` compares the OneDrive file's timestamp against the entry's frequency interval (with a 6-hour grace window).
3. **Downloader** (`downloader.py`) — orchestrates the per-entry pipeline in a `ThreadPoolExecutor`. For each due entry: calls the source handler, applies refresh mode, writes `.xlsx`, uploads to OneDrive. Returns `DownloadResult` per entry.
4. **Handlers** (`handlers/`) — pluggable fetch implementations keyed by `source_type`:
   - `direct` — plain HTTP download with resume support
   - `ckan` — resolves CKAN `package_show` API, picks a resource, downloads it
   - `socrata` — SODA API download with optional app token
   - `browser` — headless Chromium via Playwright: navigates to page, clicks consent/filter selectors, then clicks the download button
5. **Dedup** (`dedup.py`) — for `refresh_mode=new_rows_only`: computes which rows are new (by date cutoff, ID set membership, or row hash) and appends only those.
6. **Excel I/O** (`excel_io.py`) — reads downloaded files (csv/json/xlsx/tsv) into DataFrames and writes the final result as `.xlsx`.
7. **OneDrive** (`onedrive.py`) — Microsoft Graph client with two auth modes: `app_only` (client credentials, for M365) and `delegated` (cached refresh token, for personal accounts). Handles small uploads via PUT and large files via upload sessions.

### Handler interface

All handlers share the signature: `fetch(entry, dest_path, session, api_key) -> Path`. New source types are registered in `handlers/__init__.py._REGISTRY`.

### Key design decisions

- No database or state file — OneDrive's `lastModifiedDateTime` is the sole source of truth for scheduling.
- `refresh_mode=full_redownload` replaces the OneDrive copy entirely; `new_rows_only` downloads the existing copy, deduplicates, and appends.
- The manifest is an `.xlsx` file (not code) so non-developers can add datasets.
- One daily cron handles all frequencies (daily through annual) via the scheduler's due-check.

## Known Issue

`handlers/ckan.py` line 57 references `entry.output_format`, but `DatasetEntry` has no `output_format` field. This will raise an `AttributeError` at runtime for any CKAN dataset.
