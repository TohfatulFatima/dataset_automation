# dataset_automation

Automates the "click through ~150 public-source websites, download the
dataset, and keep an up-to-date copy on OneDrive" workflow. Each dataset
refreshes on its own schedule (daily/weekly/fortnightly/monthly/quarterly/
biannual/annual) and its own refresh strategy (append only newly-seen rows,
or fully overwrite each time).

## How it works

1. `manifests/datasets.xlsx` lists every dataset: id, name, how to reach the
   file, how often to refresh it, and how to dedup it.
2. `python -m dataset_automation.cli` reads the manifest and, for each
   dataset that's due:
   - fetches the raw file via the handler for its `source_type`
     (`direct` HTTP link, `ckan`/`socrata` government-portal APIs, or
     `browser` for a real headless-Chromium click-through when there's no
     stable direct URL),
   - if `refresh_mode=new_rows_only`: downloads the existing OneDrive copy,
     works out which rows are genuinely new (by date, by ID, or by row
     hash), and appends just those,
   - if `refresh_mode=full_redownload`: just replaces the OneDrive copy,
   - uploads the result to OneDrive as `.xlsx`.
3. There's no separate state store — "due" is decided by comparing each
   dataset's `frequency` against the OneDrive file's own last-modified
   timestamp. A dataset with no file yet is always due (first run).
4. A daily GitHub Actions workflow (`.github/workflows/download-datasets.yml`)
   runs this; the frequency check means one daily cron correctly drives every
   cadence without 7 separate schedules.

## Manifest format (`manifests/datasets.xlsx`)

| column              | required | description |
|---------------------|----------|-------------|
| `id`                | yes      | unique slug |
| `name`              | yes      | human-readable name |
| `source_type`       | yes      | `direct`, `ckan`, `socrata`, or `browser` |
| `url`               | yes      | source URL (meaning depends on `source_type`, see below) |
| `frequency`         | no       | `daily`\|`weekly`\|`fortnightly`\|`monthly`\|`quarterly`\|`biannual`\|`annual` (default `monthly`) |
| `refresh_mode`      | no       | `new_rows_only` or `full_redownload` (default `full_redownload`) |
| `dedup_key_type`    | required if `refresh_mode=new_rows_only` | `date`, `id`, or `hash` |
| `dedup_key_column`  | required if `dedup_key_type` is `date` or `id` | the column name to key on |
| `download_selector` | required if `source_type=browser` | CSS selector for the download button/link |
| `consent_selectors` | no       | comma-separated CSS selectors clicked first, best-effort (cookie banners, filters) |
| `output_filename`   | no       | filename on OneDrive; defaults to `<id>.xlsx` |
| `onedrive_folder`   | no       | subfolder under the root folder to store this dataset in |
| `api_key_env`       | no       | env var holding an API key/token, if the source needs one |
| `tags`              | no       | comma-separated, for filtering with `--tags` |
| `notes`             | no       | free text |

### What `url` means per `source_type`

- **direct** — a plain downloadable file URL.
- **ckan** — a CKAN `package_show` API URL, or a normal dataset page URL
  (auto-converted). Most government open-data portals run CKAN.
- **socrata** — a full SODA API resource URL, e.g.
  `https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$limit=50000`.
- **browser** — the actual page with the download button on it. Requires
  `download_selector` (and, if the site shows a cookie/consent banner or
  requires a filter selection first, `consent_selectors`). This uses a
  real headless Chromium to click through and capture whatever file the
  click triggers — use it whenever there's no stable direct file URL.

### Dedup keys, in practice

- `date` — keeps new rows whose `dedup_key_column` value is newer than the
  max value already saved. Good for anything with a report/transaction date.
- `id` — keeps new rows whose `dedup_key_column` value isn't already
  present. Good for anything with a stable record/transaction ID.
- `hash` — no reliable key column; hashes every column per row and keeps
  rows whose hash hasn't been seen. Works anywhere but breaks if the source
  lightly reformats previously-seen rows (e.g. trailing whitespace changes).

## OneDrive setup

Syncing requires an Azure AD app registration. Two modes, set via
`ONEDRIVE_AUTH_MODE`:

- **`app_only`** (default) — for OneDrive for Business / Microsoft 365. No
  login step at run time.
  1. [portal.azure.com](https://portal.azure.com) → Azure Active Directory →
     App registrations → New registration.
  2. Note the **Application (client) ID** and **Directory (tenant) ID**.
  3. Certificates & secrets → New client secret → copy the value.
  4. API permissions → Add a permission → Microsoft Graph → **Application
     permissions** → `Files.ReadWrite.All` → Grant admin consent.
  5. Set repo secrets: `ONEDRIVE_TENANT_ID`, `ONEDRIVE_CLIENT_ID`,
     `ONEDRIVE_CLIENT_SECRET`, `ONEDRIVE_DRIVE_USER` (the UPN/object id of
     whichever mailbox's OneDrive to write to).

- **`delegated`** — for a personal Microsoft account, which doesn't support
  app-only Graph access.
  1. Same app registration, but under API permissions choose **Delegated
     permissions** → `Files.ReadWrite` (no admin consent needed for a
     personal account).
  2. Run `pip install msal && ONEDRIVE_CLIENT_ID=<client id> python
     scripts/onedrive_device_login.py` once, locally, and sign in when
     prompted.
  3. Store the printed blob as the `ONEDRIVE_TOKEN_CACHE` secret, and set
     the `ONEDRIVE_AUTH_MODE` repo variable to `delegated`.
  4. Refresh tokens are long-lived but not eternal — re-run the script if
     the cache eventually expires.

All files are written under `ONEDRIVE_ROOT_FOLDER` (default
`DatasetAutomation`), then `onedrive_folder`, then `output_filename`.

## Running locally

```bash
pip install -e .
pip install playwright && playwright install chromium  # only needed for source_type=browser rows

export ONEDRIVE_AUTH_MODE=app_only  # or delegated
export ONEDRIVE_TENANT_ID=... ONEDRIVE_CLIENT_ID=... ONEDRIVE_CLIENT_SECRET=... ONEDRIVE_DRIVE_USER=...

python -m dataset_automation.cli --manifest manifests/datasets.xlsx
```

Useful flags:

- `--dry-run` — validate the manifest and list what would run, without downloading or uploading.
- `--only id1 id2` — run specific dataset ids regardless of due-ness... combine with `--force`.
- `--tags tag1 tag2` — run only datasets matching any of these tags.
- `--force` — run even if not due yet (ignores the OneDrive last-modified check).
- `--workers N` — parallel jobs (default 4).
- `-v` / `--verbose` — debug logging.

## Adding the 150 datasets

Add one row per dataset to `manifests/datasets.xlsx`. For `source_type=browser`
rows, send over the URL and I'll inspect the actual download button with
Playwright to fill in the right `download_selector`/`consent_selectors`
rather than guessing.
