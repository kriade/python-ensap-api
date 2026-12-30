"""Client HTTP du site ENSAP (client web v12)."""

import base64
import binascii
import contextlib
import re
from types import TracebackType
from typing import Any, Self, TypedDict
from urllib.parse import quote

import httpx
from pydantic import TypeAdapter, ValidationError

from ensap.errors import (
    AccountActionRequiredError,
    AccountLockedError,
    ApiChangedError,
    EnsapError,
    InvalidCaptchaError,
    InvalidCredentialsError,
    LoginError,
    ServiceUnavailableError,
    SessionExpiredError,
)
from ensap.models import Captcha, Document

BASE_URL = "https://ensap.gouv.fr"
LOGIN_SUCCESS = 60
# La préparation d'un PDF par le site peut dépasser 30 secondes.
DOWNLOAD_TIMEOUT = httpx.Timeout(30, read=120)

_LOGIN_ERRORS: dict[int, tuple[type[LoginError], str]] = {
    61: (InvalidCredentialsError, "Identifiant ou mot de passe refusé."),
    62: (AccountLockedError, "Identification refusée, accès momentanément bloqué."),
    63: (InvalidCredentialsError, "Identifiant absent."),
    64: (AccountLockedError, "Accès momentanément bloqué."),
    65: (AccountActionRequiredError, "Plusieurs comptes correspondent à cet identifiant."),
    76: (InvalidCaptchaError, "Captcha invalide."),
}
_DOCUMENTS = TypeAdapter(list[Document])
_YEARS = TypeAdapter(list[int])


class Cookie(TypedDict):
    name: str
    value: str
    domain: str
    path: str


class EnsapClient:
    """Session ENSAP. À utiliser avec « with » : la déconnexion est alors automatique.

    Aucune requête n'est réessayée et aucune redirection n'est suivie.

    Pour garder la session d'un programme à l'autre, conserver export_cookies(), appeler
    close() au lieu d'utiliser « with », puis passer ces cookies au client suivant.
    """

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        cookies: list[Cookie] | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=BASE_URL,
            timeout=30,
            follow_redirects=False,
            headers={"Accept": "application/json"},
            transport=transport,
        )
        for cookie in cookies or []:
            self._http.cookies.set(**cookie)
        self._logged_in = bool(cookies)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        try:
            # Un échec de déconnexion ne doit pas masquer l'erreur d'origine.
            with contextlib.suppress(EnsapError):
                self.logout()
        finally:
            self.close()

    def close(self) -> None:
        """Ferme les connexions réseau sans déconnecter la session."""
        self._http.close()

    def export_cookies(self) -> list[Cookie]:
        """Cookies de session. Ils donnent accès au compte : à garder secrets."""
        return [
            # Le domaine est conservé tel quel : le site peut le déclarer avec un point initial.
            Cookie(name=cookie.name, value=cookie.value, domain=cookie.domain, path=cookie.path)
            for cookie in self._http.cookies.jar
            if cookie.value
        ]

    def get_captcha(self) -> Captcha:
        """Demande un nouveau captcha, à faire recopier par l'utilisateur."""
        data = self._json("GET", "/public/captcha/v1")
        try:
            # Le site encode deux fois en base64.
            image, audio = (
                base64.b64decode(base64.b64decode(data[key])) for key in ("image", "audio")
            )
            captcha = Captcha(uuid=str(data["uuid"]), image=image, audio=audio)
        except (KeyError, TypeError, binascii.Error):
            raise ApiChangedError("Format de captcha inattendu.") from None
        if not image.startswith(b"\x89PNG"):
            raise ApiChangedError("Le captcha n'est pas une image PNG.")
        return captcha

    def login(self, identifier: str, password: str, captcha: Captcha, code: str) -> None:
        """Ouvre une session, en une seule tentative.

        Args:
            identifier: numéro de sécurité sociale, 15 caractères (espaces acceptés).
            password: mot de passe ENSAP.
            captcha: captcha obtenu avec get_captcha().
            code: caractères recopiés par l'utilisateur.
        """
        identifier = re.sub(r"\s", "", identifier).upper()
        if not re.fullmatch(r"[0-9A-Z]{15}", identifier):
            raise ValueError("L'identifiant doit comporter 15 caractères.")
        if not password or not code.strip():
            raise ValueError("Le mot de passe et le code du captcha sont obligatoires.")

        body = {
            "identifiant": identifier,
            # Équivalent de encodeURIComponent, appliqué par le client web.
            "secret": quote(password, safe="!~*'()"),
            "code": code.strip(),
            "uuid": captcha.uuid,
        }
        response = self._request("POST", "/public/connexion/v1", json=body)
        self._check_login(response)
        self._logged_in = True
        try:
            rights = self._json("POST", "/prive/initialiserhabilitation/v1", json={})
            if isinstance(rights, dict) and rights.get("nouveauNir"):
                raise AccountActionRequiredError(
                    "Le site demande de confirmer un nouveau numéro : connectez-vous au navigateur."
                )
        except EnsapError:
            with contextlib.suppress(EnsapError):
                self.logout()
            raise

    def is_session_active(self) -> bool:
        """Interroge le site. Cet appel peut prolonger la session."""
        try:
            self._json("GET", "/prive/verifiersession/v1")
        except SessionExpiredError:
            return False
        return True

    def list_years(self) -> list[int]:
        """Années pour lesquelles des documents existent, de la plus ancienne à la plus récente."""
        data = self._json("GET", "/prive/listeranneeremunerationpaie/v1")
        years = data.get("listeAnnee") if isinstance(data, dict) else None
        try:
            return sorted(_YEARS.validate_python(years))
        except ValidationError:
            raise ApiChangedError("Format de la liste des années inattendu.") from None

    def list_documents(self, year: int) -> list[Document]:
        """Documents de rémunération d'une année."""
        data = self._json("GET", "/prive/remunerationpaie/v1", params={"annee": year})
        try:
            return _DOCUMENTS.validate_python(data)
        except ValidationError:
            # L'erreur d'origine citerait des valeurs personnelles.
            raise ApiChangedError("Format de la liste des documents inattendu.") from None

    def download(self, document: Document) -> bytes:
        """Contenu PDF d'un document. Toute autre réponse lève une erreur."""
        response = self._request(
            "GET",
            "/prive/telechargerremunerationpaie/v1",
            params={"documentUuid": str(document.uuid)},
            headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
            timeout=DOWNLOAD_TIMEOUT,
        )
        if response.is_redirect:
            # Le site redirige en cas d'incident ; une session expirée pourrait faire de même.
            if not self.is_session_active():
                raise SessionExpiredError("Session expirée.")
            raise ServiceUnavailableError("Le site n'a pas pu fournir le document.")
        self._check_status(response)
        if not response.content.startswith(b"%PDF-"):
            raise ServiceUnavailableError("Le site a renvoyé autre chose qu'un PDF.")
        return response.content

    def logout(self) -> None:
        """Ferme la session. Sans effet si aucune session n'est ouverte."""
        if not self._logged_in:
            return
        try:
            response = self._request("POST", "/prive/deconnexion/v1", json={})
            if not response.is_redirect:  # le site répond normalement par une redirection
                self._check_status(response)
        except SessionExpiredError:
            pass
        finally:
            self._logged_in = False
            self._http.cookies.clear()

    def _request(self, method: str, path: str, **options: Any) -> httpx.Response:
        if method == "POST":
            # Sans Origin ni Referer, le site répond 403 à tous les POST.
            headers = {"Origin": BASE_URL}
            for cookie in self._http.cookies.jar:
                if cookie.name == "XSRF-TOKEN" and cookie.value:
                    headers["X-XSRF-TOKEN"] = cookie.value
            options["headers"] = headers
        try:
            return self._http.request(method, path, **options)
        except httpx.TimeoutException:
            raise ServiceUnavailableError("Le site n'a pas répondu à temps.") from None
        except httpx.HTTPError as error:
            raise ServiceUnavailableError(f"Erreur réseau ({type(error).__name__}).") from None

    def _json(self, method: str, path: str, **options: Any) -> Any:
        response = self._request(method, path, **options)
        self._check_status(response)
        return self._decode(response)

    @staticmethod
    def _decode(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError:
            raise ApiChangedError("Le site a renvoyé une réponse non JSON.") from None

    @staticmethod
    def _check_status(response: httpx.Response) -> None:
        status = response.status_code
        if status == 401:
            raise SessionExpiredError("Session absente ou expirée.")
        if status == 403 or status >= 500:
            raise ServiceUnavailableError(f"Site indisponible ou requête refusée (HTTP {status}).")
        if not response.is_success:
            raise ApiChangedError(f"Réponse inattendue du site (HTTP {status}).")

    def _check_login(self, response: httpx.Response) -> None:
        # Le code métier prime sur le statut HTTP, qui varie selon le refus.
        try:
            data = response.json()
        except ValueError:
            data = None
        code = data.get("code") if isinstance(data, dict) else None
        if code == LOGIN_SUCCESS and response.is_success:
            return
        if code == 66:
            raise ServiceUnavailableError("Service d'authentification indisponible.")
        if isinstance(code, int) and code in _LOGIN_ERRORS:
            error, message = _LOGIN_ERRORS[code]
            raise error(message, code)
        if isinstance(code, int):
            raise LoginError(f"Connexion refusée (code {code}).", code)
        if response.status_code != 401:
            self._check_status(response)
        raise ApiChangedError(f"Réponse de connexion inattendue (HTTP {response.status_code}).")
