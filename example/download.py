"""Télécharge ses documents ENSAP, en attendant la commande « ensap » (phase 3).

uv run example/download.py ~/Documents/ensap
uv run example/download.py ~/Documents/ensap --last-month
"""

import argparse
import getpass
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from ensap import EnsapClient, EnsapError, document_path, previous_month, save_document


def login(client: EnsapClient) -> None:
    identifier = input("Numéro de sécurité sociale : ")
    password = getpass.getpass("Mot de passe ENSAP (non affiché) : ")
    captcha = client.get_captcha()
    with tempfile.TemporaryDirectory(prefix="ensap-captcha-") as folder:
        image = Path(folder, "captcha.png")
        image.write_bytes(captcha.image)
        print(f"Captcha : {image}")
        if sys.platform == "darwin":
            subprocess.run(["open", str(image)], check=False)
        code = input("Caractères du captcha : ")
    client.login(identifier, password, captcha, code)


def main() -> int:
    parser = argparse.ArgumentParser(description="Télécharge ses documents ENSAP.")
    parser.add_argument("folder", type=Path, help="dossier de destination")
    parser.add_argument("--last-month", action="store_true", help="seulement le mois précédent")
    options = parser.parse_args()
    folder = options.folder.expanduser()

    try:
        with EnsapClient() as client:
            login(client)
            year, month = previous_month(date.today())
            years = client.list_years()
            for current in [y for y in years if y == year] if options.last_month else years:
                for document in client.list_documents(current):
                    if options.last_month and document.month != month:
                        continue
                    if document_path(document, folder).exists():
                        continue
                    print(save_document(document, client.download(document), folder))
    except (EnsapError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
