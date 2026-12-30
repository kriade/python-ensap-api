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

Files go to `Documents/ensap`, or to `--folder` / `ENSAP_FOLDER`. `list`, `sync`, `download` and `status` accept
`--json`. Exit codes: 0 success, 1 error, 2 wrong usage, 3 login required, 4 site unavailable.

`login` opens the captcha in your image viewer. If that is not possible, it is drawn in the terminal.

Your password is never stored. The session cookies are kept in a private file of your user profile until they expire
or you run `ensap logout`: anyone who can read that file can access your account during that time.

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

## Use with an AI assistant

You always log in yourself with `uv run ensap login`. Assistants never need your number, password or captcha.

- **Coding agents** (Claude Code, Codex, Cursor...): open this folder. They read `AGENTS.md` and use the `ensap` command.
- **Assistants without a terminal** (Claude Desktop and other MCP clients): add this local server to their configuration.

```json
{
  "mcpServers": {
    "ensap": {
      "command": "uv",
      "args": ["--directory", "/path/to/python-ensap-api", "run", "--extra", "mcp", "ensap", "mcp"]
    }
  }
}
```

The server can check the session, list documents and download them to your folder. It never returns the content of a
PDF, but the list itself (periods, types, labels) is sent to the assistant.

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