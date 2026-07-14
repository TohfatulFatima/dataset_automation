"""Handler for Kaggle-hosted datasets.

Requires the `kaggle` package and credentials via either `~/.kaggle/kaggle.json`
or the `KAGGLE_USERNAME` / `KAGGLE_KEY` environment variables (see
https://www.kaggle.com/docs/api). The manifest `url` should be the dataset
slug in `owner/dataset-name` form (as it appears in the Kaggle URL).

Kaggle datasets are typically multi-file, so this returns the destination
*directory* rather than a single file path; per-row `sha256` checksums are
not applicable to this source type.
"""

from __future__ import annotations

from pathlib import Path

import requests

from dataset_automation.manifest import DatasetEntry


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    try:
        import kaggle  # noqa: PLC0415 - imported lazily; triggers auth on import
    except ImportError as exc:
        raise RuntimeError(
            "the 'kaggle' package is required for source_type=kaggle; install with `pip install kaggle`"
        ) from exc
    except OSError as exc:
        raise RuntimeError(
            f"Kaggle authentication failed for dataset {entry.id!r}: set KAGGLE_USERNAME/KAGGLE_KEY "
            f"or place ~/.kaggle/kaggle.json ({exc})"
        ) from exc

    dest_dir = dest_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    kaggle.api.dataset_download_files(dataset=entry.url, path=str(dest_dir), unzip=True, quiet=True)
    return dest_dir
