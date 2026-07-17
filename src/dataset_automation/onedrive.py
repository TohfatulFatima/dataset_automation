"""Minimal Microsoft Graph client for reading/writing files in OneDrive.

Two auth modes, controlled by the ONEDRIVE_AUTH_MODE env var:

- "app_only" (default) -- client-credentials flow via a confidential client
  app. Only works against a work/school (OneDrive for Business / Microsoft
  365) tenant with admin-consented Files.ReadWrite.All application
  permission. Requires ONEDRIVE_TENANT_ID, ONEDRIVE_CLIENT_ID,
  ONEDRIVE_CLIENT_SECRET, and ONEDRIVE_DRIVE_USER (the UPN or object id of
  whichever user's OneDrive should be written to, since app-only tokens
  have no "me").

- "delegated" -- for personal Microsoft accounts, which don't support
  app-only Graph access. Requires a one-time interactive login (see
  scripts/onedrive_device_login.py) to produce a serialized MSAL token
  cache, stored as ONEDRIVE_TOKEN_CACHE. Subsequent runs refresh silently
  from that cache. Requires ONEDRIVE_CLIENT_ID (a public client
  registration) and ONEDRIVE_TOKEN_CACHE.

All paths are relative to ONEDRIVE_ROOT_FOLDER (default "DatasetAutomation").
"""

from __future__ import annotations

import os
from pathlib import Path

import requests

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
GRAPH_SCOPES = ["https://graph.microsoft.com/.default"]
DELEGATED_SCOPES = ["Files.ReadWrite"]
LARGE_FILE_THRESHOLD = 4 * 1024 * 1024  # Graph's simple-PUT limit


class OneDriveError(RuntimeError):
    pass


class OneDriveClient:
    def __init__(
        self,
        auth_mode: str | None = None,
        root_folder: str | None = None,
    ):
        self.auth_mode = (auth_mode or os.environ.get("ONEDRIVE_AUTH_MODE") or "app_only").lower()
        self.root_folder = (root_folder or os.environ.get("ONEDRIVE_ROOT_FOLDER") or "DatasetAutomation").strip("/")
        self._session = requests.Session()
        self._access_token: str | None = None

    # -- auth -----------------------------------------------------------

    def _acquire_token(self) -> str:
        import msal

        client_id = os.environ.get("ONEDRIVE_CLIENT_ID")
        if not client_id:
            raise OneDriveError("ONEDRIVE_CLIENT_ID is not set")

        if self.auth_mode == "app_only":
            tenant_id = os.environ.get("ONEDRIVE_TENANT_ID")
            client_secret = os.environ.get("ONEDRIVE_CLIENT_SECRET")
            if not tenant_id or not client_secret:
                raise OneDriveError("app_only mode requires ONEDRIVE_TENANT_ID and ONEDRIVE_CLIENT_SECRET")
            app = msal.ConfidentialClientApplication(
                client_id,
                authority=f"https://login.microsoftonline.com/{tenant_id}",
                client_credential=client_secret,
            )
            result = app.acquire_token_for_client(scopes=GRAPH_SCOPES)

        elif self.auth_mode == "delegated":
            cache_blob = os.environ.get("ONEDRIVE_TOKEN_CACHE")
            if not cache_blob:
                raise OneDriveError(
                    "delegated mode requires ONEDRIVE_TOKEN_CACHE (run scripts/onedrive_device_login.py once "
                    "to produce it, then store it as a secret)"
                )
            cache = msal.SerializableTokenCache()
            cache.deserialize(cache_blob)
            app = msal.PublicClientApplication(client_id, token_cache=cache)
            accounts = app.get_accounts()
            if not accounts:
                raise OneDriveError("ONEDRIVE_TOKEN_CACHE has no cached account; re-run the device login script")
            result = app.acquire_token_silent(DELEGATED_SCOPES, account=accounts[0])

        else:
            raise OneDriveError(f"unknown ONEDRIVE_AUTH_MODE {self.auth_mode!r}, expected 'app_only' or 'delegated'")

        if not result or "access_token" not in result:
            error = (result or {}).get("error_description", "no token returned")
            raise OneDriveError(f"OneDrive auth failed ({self.auth_mode}): {error}")
        return result["access_token"]

    def _headers(self) -> dict:
        if self._access_token is None:
            self._access_token = self._acquire_token()
        return {"Authorization": f"Bearer {self._access_token}"}

    def _drive_base(self) -> str:
        if self.auth_mode == "app_only":
            drive_user = os.environ.get("ONEDRIVE_DRIVE_USER")
            if not drive_user:
                raise OneDriveError("app_only mode requires ONEDRIVE_DRIVE_USER (whose OneDrive to write to)")
            return f"{GRAPH_BASE}/users/{drive_user}/drive"
        return f"{GRAPH_BASE}/me/drive"

    def _full_path(self, remote_path: str) -> str:
        return "/".join(p.strip("/") for p in (self.root_folder, remote_path) if p.strip("/"))

    # -- operations -------------------------------------------------------

    def get_metadata(self, remote_path: str) -> dict | None:
        url = f"{self._drive_base()}/root:/{self._full_path(remote_path)}"
        resp = self._session.get(url, headers=self._headers())
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def download(self, remote_path: str) -> bytes | None:
        url = f"{self._drive_base()}/root:/{self._full_path(remote_path)}:/content"
        resp = self._session.get(url, headers=self._headers())
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.content

    def upload(self, remote_path: str, local_path: str | Path) -> dict:
        local_path = Path(local_path)
        size = local_path.stat().st_size
        full_path = self._full_path(remote_path)
        if size <= LARGE_FILE_THRESHOLD:
            return self._upload_small(full_path, local_path)
        return self._upload_large(full_path, local_path, size)

    def _upload_small(self, full_path: str, local_path: Path) -> dict:
        url = f"{self._drive_base()}/root:/{full_path}:/content"
        with open(local_path, "rb") as f:
            resp = self._session.put(url, headers=self._headers(), data=f)
        resp.raise_for_status()
        return resp.json()

    def _upload_large(self, full_path: str, local_path: Path, size: int) -> dict:
        session_url = f"{self._drive_base()}/root:/{full_path}:/createUploadSession"
        resp = self._session.post(session_url, headers=self._headers(), json={"item": {"@microsoft.graph.conflictBehavior": "replace"}})
        resp.raise_for_status()
        upload_url = resp.json()["uploadUrl"]

        chunk_size = 10 * 1024 * 1024  # must be a multiple of 320 KiB
        with open(local_path, "rb") as f:
            start = 0
            while start < size:
                chunk = f.read(chunk_size)
                end = start + len(chunk) - 1
                headers = {
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{size}",
                }
                put_resp = self._session.put(upload_url, headers=headers, data=chunk)
                put_resp.raise_for_status()
                start += len(chunk)
        return put_resp.json()
