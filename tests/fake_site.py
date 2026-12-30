"""Faux site ENSAP en mémoire. Toutes les données sont fictives."""

import base64
import json
from collections.abc import Callable
from typing import Any

import httpx

IDENTIFIER = "199017512345678"
PASSWORD = "p@ss é+%'"
CODE = "AbC12"
CAPTCHA_UUID = "00000000-0000-4000-8000-00000000000c"
PDF = b"%PDF-1.7 fictif"

LOGIN = "/public/connexion/v1"
RIGHTS = "/prive/initialiserhabilitation/v1"
YEARS = "/prive/listeranneeremunerationpaie/v1"
DOCUMENTS = "/prive/remunerationpaie/v1"
DOWNLOAD = "/prive/telechargerremunerationpaie/v1"
SESSION = "/prive/verifiersession/v1"
LOGOUT = "/prive/deconnexion/v1"
CAPTCHA = "/public/captcha/v1"

Handler = Callable[[httpx.Request], httpx.Response]


def raw_document(**fields: Any) -> dict[str, Any]:
    """Même structure que la réponse relevée sur le site le 2026-12-29."""
    return {
        "annee": 2024,
        "codeSousThemeGed": "43",
        "dateDocument": "2024-01-28T10:00:00.000+0100",
        "documentUuid": "1a2b3c4d-0000-4000-8000-000000000001",
        "libelle1": "Janvier 2024",
        "libelle2": "Employeur fictif",
        "libelle3": "Libellé fictif",
        **fields,
    }


def twice_b64(content: bytes) -> str:
    return base64.b64encode(base64.b64encode(content)).decode()


class FakeSite:
    """Sert le parcours nominal ; « overrides » remplace la réponse d'un chemin."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.overrides: dict[str, Handler] = {}
        self.logged_in = False
        self.cookie_domain = "; Domain=ensap.gouv.fr"
        self.captcha_image = b"\x89PNG fictif"

    def reply(self, path: str, response: httpx.Response) -> None:
        self.overrides[path] = lambda _request: response

    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.method == "POST" and request.headers.get("Origin") != "https://ensap.gouv.fr":
            return httpx.Response(403, text="<!DOCTYPE html>")
        if path in self.overrides:
            return self.overrides[path](request)
        if path == CAPTCHA:
            body = {
                "uuid": CAPTCHA_UUID,
                "image": twice_b64(self.captcha_image),
                "audio": twice_b64(b"RIFF fictif"),
            }
            return httpx.Response(200, json=body)
        if path == LOGIN:
            return self._login(request)
        if not self.logged_in or "lemonap=fictif" not in request.headers.get("Cookie", ""):
            return httpx.Response(401, json={"code": 68, "message": "Authentification requise"})
        return self._private(request)

    def _login(self, request: httpx.Request) -> httpx.Response:
        expected = {
            "identifiant": IDENTIFIER,
            "secret": "p%40ss%20%C3%A9%2B%25'",
            "code": CODE,
            "uuid": CAPTCHA_UUID,
        }
        if json.loads(request.content) != expected:
            return httpx.Response(200, json={"code": 61})
        self.logged_in = True
        cookie = {"Set-Cookie": "lemonap=fictif; Path=/; Secure; HttpOnly" + self.cookie_domain}
        return httpx.Response(200, json={"code": 60}, headers=cookie)

    def _private(self, request: httpx.Request) -> httpx.Response:
        match request.url.path:
            case "/prive/initialiserhabilitation/v1":
                cookie = {"Set-Cookie": "XSRF-TOKEN=jeton; Path=/; Secure"}
                return httpx.Response(200, json={"listeService": {}}, headers=cookie)
            case "/prive/listeranneeremunerationpaie/v1":
                return httpx.Response(200, json={"listeAnnee": [2024, 2023]})
            case "/prive/remunerationpaie/v1":
                year = request.url.params["annee"]
                return httpx.Response(200, json=[raw_document()] if year == "2024" else [])
            case "/prive/telechargerremunerationpaie/v1":
                return httpx.Response(200, content=PDF)
            case "/prive/verifiersession/v1":
                return httpx.Response(200, json={})
            case "/prive/deconnexion/v1":
                self.logged_in = False
                return httpx.Response(302, headers={"Location": "/"})
        return httpx.Response(404)
