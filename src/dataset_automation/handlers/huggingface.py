"""Handler for HuggingFace Hub datasets.

Requires the `huggingface_hub` package. Set `api_key_env` to a token env var
for gated/private datasets; public datasets need no token. The manifest
`url` should be the HF dataset repo id, e.g. `squad` or `org/dataset-name`.

HuggingFace datasets are typically multi-file, so this returns the
destination *directory*; per-row `sha256` checksums are not applicable.
"""

from __future__ import annotations

from pathlib import Path

import requests

from dataset_automation.manifest import DatasetEntry


def fetch(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path:
    try:
        from huggingface_hub import snapshot_download  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError(
            "the 'huggingface_hub' package is required for source_type=huggingface; "
            "install with `pip install huggingface_hub`"
        ) from exc

    dest_dir = dest_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=entry.url, repo_type="dataset", local_dir=str(dest_dir), token=api_key)
    return dest_dir
