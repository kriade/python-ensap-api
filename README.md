# python-ensap-api

A Python API to connect and download document (pay sheets, bills) from ensap.gouv.fr.

## Description


This project makes it possible to download and synchronize in a local directory, the digitized payslips hosted on your [Ensap](ensap.gouv.fr).

The set is made in Python ​​and allows you to authenticate on the site and automatically download in PDF format, all the documents prescribed in the space linked to remuneration.

## Status

⚠️ The project is being modernised and **does not work yet** with the current ENSAP website, which changed its login
(captcha). See the [audit and plan](docs/PLAN.md) (in French).

## Development

Requires [uv](https://docs.astral.sh/uv/) (Python 3.13+ is installed automatically if needed).

```sh
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run mypy
```

## Example

An example of use is available in this [directory](example/download_all_files.py)


## Licence

MIT (See [license file](LICENCE)).