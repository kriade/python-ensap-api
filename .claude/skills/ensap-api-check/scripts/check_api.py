"""Compare le client web public d'ENSAP à ce que notre client attend. Aucun compte requis."""

import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

BASE = "https://ensap.gouv.fr/web/"
VALIDATED_VERSION = "12.0.1"
# Description -> motif attendu dans le JavaScript.
EXPECTED = {
    "captcha": r'"/captcha/v1"',
    "connexion": r"/connexion/v1`",
    "corps de la connexion": r"\{identifiant:\w+,secret:encodeURIComponent\(\w+\),"
    r"code:[\w.]+,uuid:[\w.]+\}",
    "code de succès": r"case 60:",
    "habilitation": r'"/initialiserhabilitation/v1"',
    "vérification de session": r'"/verifiersession/v1"',
    "liste des années": r'"/listeranneeremunerationpaie/v1"[^}]{0,60}\.listeAnnee',
    "liste des documents": r'"/remunerationpaie/v1",\{params:[^}]{0,40}"annee"',
    "téléchargement": r'"/telechargerremunerationpaie/v1"',
    "paramètre du téléchargement": r'"\?documentUuid="',
    "code du type de document": r"\.codeSousThemeGed",
    "déconnexion": r'"/deconnexion/v1"',
}


def main() -> int:
    folder = Path(tempfile.mkdtemp(prefix="ensap-web-"))
    with httpx.Client(base_url=BASE, timeout=30) as http:

        def fetch(name: str) -> str:
            text = http.get(name).raise_for_status().text
            (folder / Path(name).name).write_text(text, encoding="utf-8")
            return text

        page = http.get("").raise_for_status().text
        scripts = re.findall(r'src="((?:main|runtime)\.[0-9a-f]+\.js)"', page)
        if len(set(scripts)) != 2:
            print("Page d'accueil inattendue : scripts main et runtime introuvables.")
            return 1
        texts = dict(zip(scripts, map(fetch, scripts), strict=True))
        runtime = next(text for name, text in texts.items() if name.startswith("runtime"))
        # Table des modules : numéro -> empreinte. Le module 76 est servi sous le nom « common ».
        named = dict(re.findall(r'(\d+)===\w+\?"(\w+)"', runtime))
        modules = [
            f"{named.get(number, number)}.{digest}.js"
            for number, digest in re.findall(r'(\d+):"([0-9a-f]{16})"', runtime)
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            code = "\n".join([*texts.values(), *pool.map(fetch, modules)])

    version = re.search(r"Ensap v([\d.]+)", page)
    found = version.group(1) if version else "inconnue"
    print(f"Version du site : {found} (validée : {VALIDATED_VERSION})")
    print(f"Fichiers : {folder}")
    missing = [name for name, pattern in EXPECTED.items() if not re.search(pattern, code)]
    for name in EXPECTED:
        print(f"  {'ÉCART' if name in missing else 'ok   '}  {name}")
    return 1 if missing else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.HTTPError as error:
        print(f"Site injoignable : {type(error).__name__}")
        sys.exit(2)
