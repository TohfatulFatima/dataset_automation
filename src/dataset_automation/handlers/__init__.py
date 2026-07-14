"""Registry mapping manifest `source_type` values to handler functions.

Every handler has the signature:

    handler(entry: DatasetEntry, dest_path: Path, session: requests.Session, api_key: str | None) -> Path

and returns the path to the primary downloaded file (or directory, for
multi-file dataset sources like Kaggle/HuggingFace).
"""

from __future__ import annotations

from typing import Callable

from dataset_automation.handlers import ckan, direct, huggingface, kaggle, socrata

HandlerFn = Callable[..., "Path"]  # noqa: F821 - Path imported lazily by handlers

_REGISTRY: dict[str, HandlerFn] = {
    "direct": direct.fetch,
    "ckan": ckan.fetch,
    "socrata": socrata.fetch,
    "kaggle": kaggle.fetch,
    "huggingface": huggingface.fetch,
}


def get_handler(source_type: str) -> HandlerFn:
    try:
        return _REGISTRY[source_type]
    except KeyError as exc:
        raise ValueError(f"no handler registered for source_type={source_type!r}") from exc
