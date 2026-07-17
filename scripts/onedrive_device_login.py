"""One-time interactive login for personal OneDrive accounts.

App-only (client-credentials) auth doesn't work against personal Microsoft
accounts, so for `ONEDRIVE_AUTH_MODE=delegated` we need a real user login
once to obtain a refresh token, cached by MSAL. Run this locally:

    pip install msal
    ONEDRIVE_CLIENT_ID=<your app's client id> python scripts/onedrive_device_login.py

Follow the printed instructions (open a URL, enter a code, sign in with
the personal Microsoft account that owns the OneDrive). The script then
prints a serialized token cache -- store that whole blob as the
ONEDRIVE_TOKEN_CACHE GitHub Actions secret. The automation refreshes the
access token from it on every run; re-run this script if the cache
eventually expires (Microsoft refresh tokens are long-lived but not
eternal, typically ~90 days of inactivity).
"""

from __future__ import annotations

import os
import sys

import msal

SCOPES = ["Files.ReadWrite"]


def main() -> int:
    client_id = os.environ.get("ONEDRIVE_CLIENT_ID")
    if not client_id:
        print("Set ONEDRIVE_CLIENT_ID to your Azure AD app's client id first.", file=sys.stderr)
        return 1

    cache = msal.SerializableTokenCache()
    app = msal.PublicClientApplication(client_id, token_cache=cache)

    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        print(f"Failed to start device flow: {flow}", file=sys.stderr)
        return 1

    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)

    if "access_token" not in result:
        print(f"Login failed: {result.get('error_description', result)}", file=sys.stderr)
        return 1

    print("\nLogin succeeded. Store the following as the ONEDRIVE_TOKEN_CACHE secret:\n")
    print(cache.serialize())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
