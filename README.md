# python-ensap-api

A Python API to connect and download document (pay sheets, bills) from ensap.gouv.fr.

## Description


This project makes it possible to download and synchronize in a local directory, the digitized payslips hosted on your [Ensap](ensap.gouv.fr).

The set is made in Python ​​and allows you to authenticate on the site and automatically download in PDF format, all the documents prescribed in the space linked to remuneration.

## Status

Working against the current website (v12.0.1): login, listing and PDF download were validated on 2026-12-30 on macOS.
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

Works on Windows, macOS and Linux. With [uv](https://docs.astral.sh/uv/), from a clone of this repository:

```sh
uv run ensap login               # asks for your number, password and the captcha
uv run ensap list --year 2026
uv run ensap sync                # downloads whatever is missing
uv run ensap sync --last-month
uv run ensap download 1a2b3c4d   # id shown by "ensap list"
uv run ensap status
uv run ensap logout
```

`list`, `sync`, `download` and `status` accept `--json`. Exit codes: 0 success, 1 error, 2 wrong usage, 3 login required, 4 site unavailable.

`login` opens the captcha in your image viewer. If that is not possible, it is drawn in the terminal.

Your password is never stored. The session cookies are kept in a private file of your user profile until they expire
or you run `ensap logout`: anyone who can read that file can access your account during that time.

### Choosing the destination folder

Files go to `Documents/ensap` by default. To change it for one command, use `--folder` (or `-f`):

```sh
uv run ensap sync --folder ~/Papers/payslips
```

To change it permanently, set the `ENSAP_FOLDER` environment variable, then open a new terminal:

```sh
# macOS (~/.zshrc) or Linux (~/.bashrc)
export ENSAP_FOLDER="$HOME/Papers/payslips"
```

```powershell
# Windows (PowerShell)
setx ENSAP_FOLDER "$HOME\Documents\Payslips"
```

`--folder` takes precedence over `ENSAP_FOLDER`. `uv run ensap sync --dry-run` shows the full path of the missing files
without downloading anything.

- Only the main folder can be changed. Files are always stored as `2024/2024-01_bulletin_1a2b3c4d.pdf`, because these
  names are used to recognise documents you already have.
- If you change folder, move the year subfolders to the new one without renaming the files. Otherwise everything is
  downloaded again.
- Claude Code is only prevented from reading `Documents/ensap` and PDF files inside this project. If you use another
  folder, add it to the `deny` list in `.claude/settings.json`.

### As a library


```python
from pathlib import Path
from ensap import EnsapClient, save_document

with EnsapClient() as client:  # logs out automatically
    captcha = client.get_captcha()  # show captcha.image (PNG) to the user
    client.login(identifier, password, captcha, code)
    for document in client.list_documents(2026):
        save_document(document, client.download(document), Path("documents"))
```

## Use with an AI assistant

You always log in yourself with `uv run ensap login`. Assistants never need your number, password or captcha.

Open this folder in a coding agent (Claude Code, Codex, Cursor...): it reads `AGENTS.md` and uses the `ensap` command. The
list of documents (periods, types, labels) is then sent to the assistant.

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