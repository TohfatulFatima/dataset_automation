# dataset_automation

Manifest-driven automation for downloading a large set (~150) of public
datasets from mixed sources: plain HTTP files, CKAN-powered government
portals (data.gov and similar), Socrata-powered city/state open-data
portals, Kaggle, and HuggingFace Hub.

## How it works

1. `manifests/datasets.csv` lists every dataset: id, name, source type,
   source URL, expected output format, optional API key env var, and an
   optional sha256 checksum.
2. `python -m dataset_automation.cli` reads the manifest, dispatches each
   row to the handler for its `source_type`, and downloads in parallel with
   retries, resumable downloads, and checksum verification.
3. A scheduled GitHub Actions workflow (`.github/workflows/download-datasets.yml`)
   runs this weekly (and on-demand) in CI and uploads the results as a
   workflow artifact.

## Manifest format (`manifests/datasets.csv`)

| column            | required | description |
|-------------------|----------|-------------|
| `id`              | yes      | unique slug, used as the output subfolder name |
| `name`            | yes      | human-readable dataset name |
| `source_type`     | yes      | one of `direct`, `ckan`, `socrata`, `kaggle`, `huggingface` |
| `url`             | yes      | meaning depends on `source_type` (see below) |
| `output_format`   | no       | used by `ckan` to pick a resource (csv/json/zip/...) |
| `output_filename` | no       | filename to save as; defaults to the URL's basename |
| `api_key_env`     | no       | name of an environment variable holding an API key/token, if the source needs one |
| `sha256`          | no       | expected checksum; verified after download (single-file sources only) |
| `tags`            | no       | comma-separated tags, for filtering with `--tags` |
| `notes`           | no       | free text |

### What `url` means per `source_type`

- **direct** — a plain downloadable file URL.
- **ckan** — a CKAN `package_show` API URL, or a normal dataset page URL
  (`.../dataset/<slug>`), which is auto-converted to the API URL. Most
  government open-data portals (data.gov, EU open data, many national
  portals) run CKAN.
- **socrata** — a full SODA API resource URL, e.g.
  `https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$limit=50000`. Many
  US city/state open-data portals run Socrata.
- **kaggle** — a dataset slug in `owner/dataset-name` form.
- **huggingface** — a HuggingFace dataset repo id, e.g. `squad` or
  `org/dataset-name`.

Add one row per dataset. See the example rows already in the file for a
working template of each source type.

## Running locally

```bash
pip install -e .
# optional, only if you have kaggle/huggingface rows in your manifest:
pip install kaggle huggingface_hub

python -m dataset_automation.cli --manifest manifests/datasets.csv --output-dir data
```

Useful flags:

- `--dry-run` — validate the manifest and list what would be downloaded, without downloading.
- `--only id1 id2` — download only specific dataset ids.
- `--tags tag1 tag2` — download only datasets matching any of these tags.
- `--workers N` — parallel download workers (default 4).
- `--force` — re-download even if the destination already exists.
- `-v` / `--verbose` — debug logging.

Downloads are resumable: an interrupted download leaves a `.part` file and
picks up where it left off on the next run. Existing complete files are
skipped unless `--force` is passed or their checksum doesn't match.

## Running in CI

`.github/workflows/download-datasets.yml` runs on a weekly schedule and via
manual `workflow_dispatch` (with optional `only`/`tags` inputs). It uploads
`data/` as a workflow artifact rather than committing it to git, since
dataset files are large and reproducible from the manifest at any time.

If any of your manifest rows set `api_key_env`, add the corresponding value
as a GitHub Actions secret and map it in the workflow's `env:` block (a few
common ones — `SOCRATA_APP_TOKEN`, `KAGGLE_USERNAME`/`KAGGLE_KEY`,
`HF_TOKEN`, `DATA_GOV_API_KEY` — are already wired up).

## Adding the 150 datasets

Append one row per dataset to `manifests/datasets.csv`. For CKAN/Socrata
government portals, the dataset's own page usually shows an "API" or
"Export" link you can use directly as the `url` value. Run with `--dry-run`
first to catch manifest typos before kicking off a full run.
