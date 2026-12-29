from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fake_site import (
    CAPTCHA,
    CODE,
    DOCUMENTS,
    DOWNLOAD,
    IDENTIFIER,
    LOGIN,
    LOGOUT,
    PASSWORD,
    PDF,
    RIGHTS,
    SESSION,
    YEARS,
    FakeSite,
    raw_document,
)

import ensap
from ensap import Document, EnsapClient


def test_parcours_complet(site: FakeSite) -> None:
    with EnsapClient(transport=httpx.MockTransport(site)) as client:
        captcha = client.get_captcha()
        assert captcha.image.startswith(b"\x89PNG")
        assert captcha.audio.startswith(b"RIFF")
        client.login("1 99 01 75 123 456 78", PASSWORD, captcha, f" {CODE} ")
        assert client.is_session_active()
        assert client.list_years() == [2023, 2024]
        [document] = client.list_documents(2024)
        assert client.download(document) == PDF

    assert site.requests[-1].url.path == LOGOUT
    assert site.requests[-1].headers["X-XSRF-TOKEN"] == "jeton"
    assert not site.logged_in


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (200, 61, ensap.InvalidCredentialsError),
        (401, 61, ensap.InvalidCredentialsError),
        (200, 62, ensap.AccountLockedError),
        (200, 64, ensap.AccountLockedError),
        (200, 65, ensap.AccountActionRequiredError),
        (200, 66, ensap.ServiceUnavailableError),
        (400, 76, ensap.InvalidCaptchaError),
        (200, 99, ensap.LoginError),
    ],
)
def test_refus_de_connexion_sans_nouvel_essai(
    client: EnsapClient, site: FakeSite, status: int, code: int, error: type[Exception]
) -> None:
    site.reply(LOGIN, httpx.Response(status, json={"code": code}))

    with pytest.raises(error) as caught:
        client.login(IDENTIFIER, PASSWORD, client.get_captcha(), CODE)

    assert caught.type is error
    assert site.paths() == [CAPTCHA, LOGIN]
    assert IDENTIFIER not in str(caught.value)


def test_connexion_refusee_par_la_page_de_maintenance(client: EnsapClient, site: FakeSite) -> None:
    site.reply(LOGIN, httpx.Response(403, text="<!DOCTYPE html>"))

    with pytest.raises(ensap.ServiceUnavailableError):
        client.login(IDENTIFIER, PASSWORD, client.get_captcha(), CODE)


@pytest.mark.parametrize(
    ("identifier", "password", "code"),
    [("123", PASSWORD, CODE), (IDENTIFIER, "", CODE), (IDENTIFIER, PASSWORD, "  ")],
)
def test_saisie_invalide_jamais_envoyee(
    client: EnsapClient, site: FakeSite, identifier: str, password: str, code: str
) -> None:
    captcha = client.get_captcha()

    with pytest.raises(ValueError, match=r"doit|obligatoires"):
        client.login(identifier, password, captcha, code)

    assert LOGIN not in site.paths()


def test_nouveau_nir_a_confirmer_ferme_la_session(client: EnsapClient, site: FakeSite) -> None:
    site.reply(RIGHTS, httpx.Response(200, json={"nouveauNir": "fictif"}))

    with pytest.raises(ensap.AccountActionRequiredError):
        client.login(IDENTIFIER, PASSWORD, client.get_captcha(), CODE)

    assert site.paths()[-1] == LOGOUT


@pytest.mark.parametrize("body", [{}, {"uuid": "x", "image": "%", "audio": "%"}, []])
def test_captcha_au_format_inattendu(client: EnsapClient, site: FakeSite, body: Any) -> None:
    site.reply(CAPTCHA, httpx.Response(200, json=body))

    with pytest.raises(ensap.ApiChangedError):
        client.get_captcha()


def test_session_absente(client: EnsapClient) -> None:
    assert not client.is_session_active()
    with pytest.raises(ensap.SessionExpiredError):
        client.list_years()


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(200, text="<html>"), ensap.ApiChangedError),
        (httpx.Response(200, json={"autre": 1}), ensap.ApiChangedError),
        (httpx.Response(404), ensap.ApiChangedError),
        (httpx.Response(503), ensap.ServiceUnavailableError),
        (httpx.Response(403), ensap.ServiceUnavailableError),
    ],
)
@pytest.mark.parametrize(
    ("path", "call"),
    [(YEARS, EnsapClient.list_years), (DOCUMENTS, lambda c: c.list_documents(2024))],
)
def test_listes_en_erreur(
    session: EnsapClient,
    site: FakeSite,
    path: str,
    call: Callable[[EnsapClient], object],
    response: httpx.Response,
    error: type[Exception],
) -> None:
    site.reply(path, response)

    with pytest.raises(error):
        call(session)


def test_document_invalide_sans_fuite_de_valeur(session: EnsapClient, site: FakeSite) -> None:
    site.reply(DOCUMENTS, httpx.Response(200, json=[raw_document(annee="DUPONT")]))

    with pytest.raises(ensap.ApiChangedError) as caught:
        session.list_documents(2024)

    assert "DUPONT" not in str(caught.value)
    assert caught.value.__cause__ is None


def test_incident_de_telechargement(session: EnsapClient, site: FakeSite) -> None:
    """Cas relevé en réel le 2026-12-29 : redirection sans PDF, session toujours active."""
    site.reply(DOWNLOAD, httpx.Response(302, headers={"Location": "/erreur"}))

    with pytest.raises(ensap.ServiceUnavailableError):
        session.download(Document.model_validate(raw_document()))

    assert site.paths()[-2:] == [DOWNLOAD, SESSION]


def test_telechargement_session_expiree(session: EnsapClient, site: FakeSite) -> None:
    site.reply(DOWNLOAD, httpx.Response(302, headers={"Location": "/"}))
    site.logged_in = False

    with pytest.raises(ensap.SessionExpiredError):
        session.download(Document.model_validate(raw_document()))


def test_page_html_jamais_prise_pour_un_pdf(session: EnsapClient, site: FakeSite) -> None:
    site.reply(DOWNLOAD, httpx.Response(200, text="<html>incident</html>"))

    with pytest.raises(ensap.ServiceUnavailableError):
        session.download(Document.model_validate(raw_document()))


def test_erreurs_reseau(session: EnsapClient, site: FakeSite) -> None:
    def timeout(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("fictif")

    site.overrides[YEARS] = timeout

    with pytest.raises(ensap.ServiceUnavailableError):
        session.list_years()


def test_echec_de_deconnexion_ne_masque_pas_l_erreur(site: FakeSite) -> None:
    site.reply(LOGOUT, httpx.Response(503))

    def scenario() -> None:
        with EnsapClient(transport=httpx.MockTransport(site)) as client:
            client.login(IDENTIFIER, PASSWORD, client.get_captcha(), CODE)
            raise RuntimeError("erreur d'origine")

    with pytest.raises(RuntimeError, match="origine"):
        scenario()
    assert site.paths()[-1] == LOGOUT
