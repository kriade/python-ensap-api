# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx>=0.28,<1"]
# ///
"""Phase 0 : valider le parcours ENSAP actuel, avec captcha saisi à la main.

    uv run scripts/phase0_connexion.py
    uv run scripts/phase0_connexion.py --mesurer-session

Une seule tentative de connexion par lancement : le site bloque après 3 échecs.
Le mot de passe et les cookies restent en mémoire. Le rapport ne contient que la
structure des réponses, jamais leurs valeurs.
"""

import argparse
import base64
import getpass
import json
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

HOTE = "https://ensap.gouv.fr"
SORTIE = Path(__file__).resolve().parent.parent / "phase0-sortie"
PAUSES_MIN = (5, 10, 15, 20, 30, 60)
ATTENTE_PDF_S = 120
CODES = {
    61: "échec d'identification",
    62: "échec d'identification, accès bloqué",
    63: "identifiant absent",
    64: "compte bloqué momentanément",
    65: "plusieurs comptes pour cet identifiant",
    66: "service indisponible",
    67: "refus avec message du serveur",
    76: "captcha invalide",
}


class Arret(Exception):
    """Arrêt prévu, avec un message destiné à l'utilisateur."""


def structure(valeur: Any) -> Any:
    """Remplace chaque valeur par son type, pour un rapport sans donnée personnelle."""
    if isinstance(valeur, dict):
        return {
            (c if re.fullmatch(r"[A-Za-z_]\w*", c) else "<clé masquée>"): structure(v)
            for c, v in valeur.items()
        }
    if isinstance(valeur, list):
        return [f"{len(valeur)} élément(s)", *(structure(v) for v in valeur[:1])]
    return type(valeur).__name__


def motif(texte: Any) -> str:
    """« 2024_01_BP.pdf » devient « 9999_99_AA.aaa »."""
    texte = re.sub(r"\d", "9", str(texte))
    return "".join(("A" if c.isupper() else "a") if c.isalpha() else c for c in texte)


def destination(url: httpx.URL) -> str:
    """Hôte et chemin lisibles ; identifiants et valeurs de paramètres masqués."""
    chemin = "/".join("<id>" if re.search(r"\d{3}|%", p) else p for p in url.path.split("/"))
    parametres = "&".join(f"{c}={motif(v)}" for c, v in url.params.multi_items())
    return f"{url.scheme}://{url.host}{chemin}" + (f"?{parametres}" if parametres else "")


def encoder_secret(mot_de_passe: str) -> str:
    """Équivalent de encodeURIComponent, appliqué par le client web."""
    return quote(mot_de_passe, safe="!~*'()")


class Ensap:
    def __init__(self, rapport: dict[str, Any], transport: httpx.BaseTransport | None = None):
        self.rapport = rapport
        # Pas de redirection suivie : les identifiants ne doivent partir que vers l'URL prévue.
        self.http = httpx.Client(
            base_url=HOTE,
            timeout=30,
            follow_redirects=False,
            headers={"Accept": "application/json"},
            transport=transport,
        )

    def requete(self, methode: str, chemin: str, **options: Any) -> httpx.Response:
        if methode == "POST":
            # Sans Origin ni Referer, le site répond 403 à tous les POST.
            options["headers"] = {"Origin": HOTE}
            # Comportement par défaut d'Angular : renvoyer le cookie XSRF en en-tête.
            jeton = next((c.value for c in self.http.cookies.jar if c.name == "XSRF-TOKEN"), None)
            if jeton:
                options["headers"]["X-XSRF-TOKEN"] = jeton
        trace: dict[str, Any] = {
            "requete": f"{methode} {destination(httpx.URL(HOTE).join(chemin))}"
        }
        self.rapport["requetes"].append(trace)
        debut = time.monotonic()
        try:
            reponse = self.http.request(methode, chemin, **options)
        except httpx.HTTPError as erreur:
            trace["erreur"] = type(erreur).__name__
            raise
        finally:
            trace["duree_s"] = round(time.monotonic() - debut, 1)
        trace.update(
            {
                "statut": reponse.status_code,
                "type": reponse.headers.get("content-type"),
                "cookies_recus": sorted(reponse.cookies.keys()),
            }
        )
        if reponse.has_redirect_location:
            trace["redirection"] = destination(reponse.url.join(reponse.headers["location"]))
        return reponse

    def suivre(self, reponse: httpx.Response, **options: Any) -> httpx.Response:
        """Suit au plus 5 redirections, uniquement en HTTPS vers le site ENSAP."""
        for _ in range(5):
            if not reponse.has_redirect_location:
                break
            cible = reponse.url.join(reponse.headers["location"])
            if (cible.scheme, cible.host, cible.port) != ("https", "ensap.gouv.fr", None):
                raise Arret(f"Redirection hors du site, non suivie : {destination(cible)}")
            reponse = self.requete("GET", str(cible), **options)
        return reponse

    def json(self, methode: str, chemin: str, **options: Any) -> Any:
        reponse = self.requete(methode, chemin, **options)
        try:
            donnees = reponse.json()
        except ValueError:
            raise Arret(f"{chemin} : réponse non JSON (HTTP {reponse.status_code}).") from None
        self.rapport["requetes"][-1]["structure"] = structure(donnees)
        return donnees if reponse.is_success else self._refus(chemin, reponse, donnees)

    @staticmethod
    def _refus(chemin: str, reponse: httpx.Response, donnees: Any) -> Any:
        code = donnees.get("code") if isinstance(donnees, dict) else None
        raise Arret(f"{chemin} : HTTP {reponse.status_code}, {CODES.get(code, f'code {code}')}.")

    def captcha(self) -> tuple[str, bytes, bytes]:
        donnees = self.json("GET", "/public/captcha/v1")
        # Le serveur encode deux fois en base64.
        image, audio = (base64.b64decode(base64.b64decode(donnees[c])) for c in ("image", "audio"))
        if not image.startswith(b"\x89PNG"):
            raise Arret("Le captcha reçu n'est pas une image PNG : le format a changé.")
        return donnees["uuid"], image, audio

    def connecter(self, identifiant: str, mot_de_passe: str, code: str, uuid_: str) -> None:
        corps = {
            "identifiant": identifiant,
            "secret": encoder_secret(mot_de_passe),
            "code": code,
            "uuid": uuid_,
        }
        donnees = self.json("POST", "/public/connexion/v1", json=corps)
        resultat = donnees.get("code") if isinstance(donnees, dict) else None
        self.rapport["code_connexion"] = resultat
        if resultat != 60:
            raise Arret(f"Connexion refusée : {CODES.get(resultat, f'code inconnu {resultat}')}.")

    def session_active(self) -> bool:
        reponse = self.requete("POST", "/prive/verifiersession/v1", json={})
        if reponse.is_success:
            return True
        if reponse.status_code == 401:
            return False
        raise Arret(f"Vérification de session non concluante (HTTP {reponse.status_code}).")


def trouver_documents(donnees: Any) -> list[dict[str, Any]]:
    """Accepte une liste directe ou une liste placée dans un objet."""
    candidats = [donnees, *(donnees.values() if isinstance(donnees, dict) else ())]
    for candidat in candidats:
        if not isinstance(candidat, list) or not candidat:
            continue
        if isinstance(candidat[0], dict) and "documentUuid" in candidat[0]:
            return candidat
    return []


def telecharger(ensap: Ensap, documents: list[dict[str, Any]], sortie: Path) -> Path:
    """Essaie deux documents, comme le site : session vérifiée, puis navigation ordinaire."""
    ensap.json("GET", "/prive/verifiersession/v1")
    options: dict[str, Any] = {
        "headers": {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
        "timeout": httpx.Timeout(30, read=ATTENTE_PDF_S),
    }
    for numero, document in enumerate(documents[:2], start=1):
        identifiant = str(uuid.UUID(str(document["documentUuid"])))
        print(f"Téléchargement, essai {numero} (jusqu'à {ATTENTE_PDF_S} s)...", flush=True)
        try:
            reponse = ensap.requete(
                "GET",
                "/prive/telechargerremunerationpaie/v1",
                params={"documentUuid": identifiant},
                **options,
            )
            ensap.rapport["requetes"][-1]["motif_corps"] = motif(reponse.text[:60])
            reponse = ensap.suivre(reponse, **options)
        except httpx.TimeoutException:
            print("  pas de réponse à temps")
            continue
        trace = ensap.rapport["requetes"][-1]
        trace["octets"] = len(reponse.content)
        trace["motif_disposition"] = motif(reponse.headers.get("content-disposition"))
        if reponse.is_success and reponse.content.startswith(b"%PDF"):
            # Nom fixe : le nom fourni par le serveur n'est pas utilisé comme chemin.
            chemin = sortie / "document-test.pdf"
            chemin.write_bytes(reponse.content)
            chemin.chmod(0o600)
            return chemin
        print(f"  la réponse n'est pas un PDF (HTTP {reponse.status_code})")
    raise Arret("Connexion et liste réussies, mais aucun PDF obtenu.")


def parcours(ensap: Ensap, sortie: Path) -> None:
    """Étapes qui suivent la connexion."""
    habilitation = ensap.json("POST", "/prive/initialiserhabilitation/v1", json={})
    if isinstance(habilitation, dict) and habilitation.get("nouveauNir"):
        raise Arret("Le site demande de confirmer un nouveau NIR : faites-le dans le navigateur.")
    print("Connecté.")

    reponse = ensap.json("GET", "/prive/listeranneeremunerationpaie/v1")
    annees = sorted(int(a) for a in reponse["listeAnnee"])
    if not annees:
        raise Arret("Aucune année de rémunération disponible sur ce compte.")
    print(f"Années disponibles : {annees[0]} à {annees[-1]}")

    # L'année la plus récente peut encore être vide en janvier.
    for annee in reversed(annees[-2:]):
        documents = trouver_documents(
            ensap.json("GET", "/prive/remunerationpaie/v1", params={"annee": annee})
        )
        if documents:
            break
    else:
        raise Arret("Aucun document trouvé sur les deux dernières années.")
    print(f"{len(documents)} document(s) en {annee}")
    ensap.rapport["documents"] = {
        "codes": sorted({str(d.get("codeSousThemeGed")) for d in documents}),
        "motifs_nom": sorted({motif(d.get("nomDocument")) for d in documents}),
        "motifs_date": sorted({motif(d.get("dateDocument")) for d in documents}),
    }

    chemin = telecharger(ensap, documents, sortie)
    ensap.rapport["pdf_valide"] = True
    print(f"PDF valide enregistré : {chemin}")


def mesurer_session(ensap: Ensap) -> None:
    """Allonge les pauses : chaque appel peut relancer le délai d'inactivité."""
    mesures = ensap.rapport["session"] = []
    print("Mesure de la session (2 h 20 au maximum, Ctrl+C pour arrêter, Mac éveillé).")
    for minutes in PAUSES_MIN:
        print(f"  pause de {minutes} min...", flush=True)
        debut = time.time()
        time.sleep(minutes * 60)
        active = ensap.session_active()
        mesures.append({"inactivite_min": round((time.time() - debut) / 60, 1), "active": active})
        print("  session toujours active" if active else "  session expirée")
        if not active:
            return


def saisir(ensap: Ensap) -> tuple[str, str, str, str]:
    identifiant = re.sub(r"\s", "", input("Numéro de sécurité sociale (15 caractères) : ")).upper()
    if not re.fullmatch(r"[0-9A-Z]{15}", identifiant):
        raise Arret("Le numéro doit comporter 15 caractères. Rien n'a été envoyé.")
    mot_de_passe = getpass.getpass("Mot de passe ENSAP (non affiché) : ")
    if not mot_de_passe:
        raise Arret("Mot de passe vide. Rien n'a été envoyé.")

    with tempfile.TemporaryDirectory(prefix="ensap-captcha-") as dossier:
        while True:
            uuid_, image, audio = ensap.captcha()
            fichier_image, fichier_audio = (
                Path(dossier, "captcha.png"),
                Path(dossier, "captcha.wav"),
            )
            fichier_image.write_bytes(image)
            fichier_audio.write_bytes(audio)
            print(f"Captcha : {fichier_image}\nVersion audio : {fichier_audio}")
            if sys.platform == "darwin":
                subprocess.run(["open", str(fichier_image)], check=False)
            code = input("Caractères du captcha (Entrée pour une autre image) : ").strip()
            if code:
                return identifiant, mot_de_passe, code, uuid_


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Valide le parcours de connexion ENSAP.")
    analyseur.add_argument(
        "--mesurer-session", action="store_true", help="mesurer ensuite la durée de session"
    )
    options = analyseur.parse_args()

    SORTIE.mkdir(mode=0o700, exist_ok=True)
    rapport: dict[str, Any] = {"requetes": [], "resultat": "interrompu"}
    ensap = Ensap(rapport)
    tentative = False
    try:
        saisie = saisir(ensap)
        tentative = True
        ensap.connecter(*saisie)
        parcours(ensap, SORTIE)
        rapport["resultat"] = "succès"
        if options.mesurer_session:
            mesurer_session(ensap)
    except Arret as erreur:
        rapport["resultat"] = f"arrêt : {erreur}"
        print(f"\n{erreur}", file=sys.stderr)
    except httpx.HTTPError as erreur:
        rapport["resultat"] = f"erreur réseau : {type(erreur).__name__}"
        print(f"\nErreur réseau : {type(erreur).__name__}", file=sys.stderr)
    except (KeyError, TypeError, ValueError) as erreur:
        # Le message pourrait citer une valeur reçue : on ne garde que le type.
        rapport["resultat"] = f"format inattendu : {type(erreur).__name__}"
        print("\nFormat de réponse inattendu, voir le rapport.", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompu.", file=sys.stderr)
    finally:
        if rapport.get("code_connexion") == 60:
            try:
                ensap.requete("POST", "/prive/deconnexion/v1", json={})
            except httpx.HTTPError:
                print("Déconnexion non confirmée.", file=sys.stderr)
        elif tentative:
            print("Ne relancez pas en boucle : blocage après 3 échecs.", file=sys.stderr)
        ensap.http.close()
        fichier = SORTIE / "rapport.json"
        fichier.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Rapport sans donnée personnelle : {fichier}")
    return 0 if rapport["resultat"] == "succès" else 1


if __name__ == "__main__":
    raise SystemExit(main())
