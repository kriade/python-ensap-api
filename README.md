# python-ensap-api

A Python API to connect and download document (pay sheets, bills) from ensap.gouv.fr.

## Description


This project makes it possible to download and synchronize in a local directory, the digitized payslips hosted on your [Ensap](ensap.gouv.fr).

The set is made in Python ​​and allows you to authenticate on the site and automatically download in PDF format, all the documents prescribed in the space linked to remuneration.

## Status

⚠️ Modernisation in progress. Login and document listing were validated against the current website (v12) on 2026-12-29.
**PDF download is not validated yet**, because of an outage on the ENSAP side that day.
See the [audit and plan](docs/PLAN.md) (in French).

ENSAP requires a captcha: you type it yourself at each login. The site locks access after 3 failed logins.

## Development

Requires [uv](https://docs.astral.sh/uv/) (Python 3.13+ is installed automatically if needed).

```sh
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run mypy
```

## Usage

```sh
uv run example/download.py ~/Documents/ensap               # everything not downloaded yet
uv run example/download.py ~/Documents/ensap --last-month  # previous month only
```

As a library:

```python
from pathlib import Path
from ensap import EnsapClient, save_document

with EnsapClient() as client:  # logs out automatically
    captcha = client.get_captcha()  # show captcha.image (PNG) to the user
    client.login(identifier, password, captcha, code)
    for document in client.list_documents(2026):
        save_document(document, client.download(document), Path("documents"))
```

### Migrating from `Connector`

`Connector` has been removed: a password alone is no longer enough to log in.

| Before | Now |
|---|---|
| `is_authenticate(user, password)` returned a boolean | `get_captcha()` then `login(...)`, which raises an error on failure |
| `get_years()` | `list_years()` |
| `fetch_files(year)` and `parse_documents(files)` | `list_documents(year)` |
| `filter_by_month(docs, month)` | compare `document.month` |
| `save_file(docs, folder)` | `download(document)` and `save_document(document, content, folder)` |

Files are now stored as `2024/2024-01_bulletin_1a2b3c4d.pdf`. Previously downloaded files are not recognised.

## Licence

MIT (See [license file](LICENCE)).