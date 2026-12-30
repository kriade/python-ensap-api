import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fake_site import CODE, DOCUMENTS, DOWNLOAD, IDENTIFIER, LOGIN, LOGOUT, PASSWORD, PDF, FakeSite
from fake_site import raw_document as raw
from test_captcha import transparent_png
from typer.testing import CliRunner, Result

from ensap import EnsapClient, cli, service
from ensap.session import SessionStore

UUID = "1a2b3c4d-0000-4000-8000-000000000001"


class Terminal:
    """Lance la commande « ensap » contre le faux site."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.store = SessionStore()

    def run(self, *arguments: str, typed: str = "") -> Result:
        return CliRunner().invoke(
            cli.app, arguments, input=typed, env={"ENSAP_FOLDER": str(self.folder)}
        )

    def login(self, code: str = CODE) -> Result:
        return self.run("login", typed=f"{IDENTIFIER}\n{code}\n")


@pytest.fixture
def terminal(site: FakeSite, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Terminal:
    monkeypatch.setattr(
        "platformdirs.user_state_path", lambda *_args, **_options: tmp_path / "state"
    )
    monkeypatch.setattr(
        service, "new_client", lambda cookies=None: EnsapClient(httpx.MockTransport(site), cookies)
    )
    monkeypatch.setattr(cli, "is_interactive", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda _prompt: PASSWORD)
    monkeypatch.setattr("ensap.captcha.has_desktop", lambda: False)
    site.captcha_image = transparent_png()
    return Terminal(tmp_path / "documents")


def test_parcours_complet(terminal: Terminal, site: FakeSite) -> None:
    result = terminal.login()
    assert result.exit_code == 0, result.output
    assert "\u28ff" in result.stderr  # captcha dessiné, faute de bureau

    saved = terminal.store.path.read_text(encoding="utf-8")
    assert PASSWORD not in saved
    assert IDENTIFIER not in saved

    assert terminal.run("status").exit_code == 0
    first = terminal.run("sync", "--json")
    assert first.exit_code == 0, first.output
    [path] = json.loads(first.stdout)["downloaded"]
    assert Path(path).read_bytes() == PDF

    second = json.loads(terminal.run("sync", "--json").stdout)
    assert (second["downloaded"], second["already_present"]) == ([], 1)
    assert site.paths().count(DOWNLOAD) == 1

    assert terminal.run("logout").exit_code == 0
    assert site.paths()[-1] == LOGOUT
    assert not terminal.store.path.exists()
    assert terminal.run("status").exit_code == cli.EXIT_LOGIN_REQUIRED


@pytest.mark.parametrize("domain", ["", "; Domain=ensap.gouv.fr", "; Domain=.gouv.fr"])
def test_session_reprise_selon_le_domaine_du_cookie(
    terminal: Terminal, site: FakeSite, domain: str
) -> None:
    """Régression du 2026-12-30 : cookie perdu entre « login » et « list »."""
    site.cookie_domain = domain
    assert terminal.login().exit_code == 0

    # Deux commandes : la session doit aussi survivre à son réenregistrement.
    for _ in range(2):
        result = terminal.run("list", "--year", "2024")
        assert result.exit_code == 0, result.output


def test_connexion_deja_ouverte(terminal: Terminal, site: FakeSite) -> None:
    terminal.login()
    assert terminal.run("login").exit_code == 0
    assert site.paths().count(LOGIN) == 1


def test_connexion_refusee(terminal: Terminal, site: FakeSite) -> None:
    result = terminal.login("faux")

    assert result.exit_code == cli.EXIT_ERROR
    assert "3 échecs" in result.stderr
    assert site.paths().count(LOGIN) == 1
    assert not terminal.store.path.exists()
    assert PASSWORD not in result.output


def test_changement_de_captcha(terminal: Terminal, site: FakeSite) -> None:
    result = terminal.run("login", typed=f"{IDENTIFIER}\n\n{CODE}\n")

    assert result.exit_code == 0, result.output
    assert site.paths().count("/public/captcha/v1") == 2


def test_connexion_impossible_sans_terminal(
    terminal: Terminal, site: FakeSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "is_interactive", lambda: False)

    assert terminal.login().exit_code == cli.EXIT_USAGE
    assert site.requests == []


@pytest.mark.parametrize("command", [["list"], ["sync"], ["download", UUID]])
def test_sans_session(terminal: Terminal, site: FakeSite, command: list[str]) -> None:
    result = terminal.run(*command)

    assert result.exit_code == cli.EXIT_LOGIN_REQUIRED
    assert "ensap login" in result.stderr
    assert site.requests == []


def test_session_expiree_effacee(terminal: Terminal, site: FakeSite) -> None:
    terminal.login()
    site.logged_in = False

    assert terminal.run("list").exit_code == cli.EXIT_LOGIN_REQUIRED
    assert not terminal.store.path.exists()


def test_fichier_de_session_abime(terminal: Terminal) -> None:
    terminal.store.path.parent.mkdir(parents=True)
    terminal.store.path.write_text("{", encoding="utf-8")

    assert terminal.run("list").exit_code == cli.EXIT_LOGIN_REQUIRED


def test_liste_et_filtres(terminal: Terminal, monkeypatch: pytest.MonkeyPatch) -> None:
    terminal.login()

    def ids(*arguments: str) -> int:
        return len(json.loads(terminal.run("list", "--json", *arguments).stdout))

    assert ids("--year", "2024") == 1
    assert ids("--year", "2024", "--month", "2") == 0
    assert ids("--year", "2024", "--type", "attestation-fiscale") == 0

    class FixedDate(date):
        @classmethod
        def today(cls) -> "FixedDate":
            return cls(2024, 2, 3)

    monkeypatch.setattr(cli, "date", FixedDate)
    assert ids("--last-month") == 1
    assert terminal.run("list", "--last-month", "--year", "2024").exit_code == cli.EXIT_USAGE
    assert "Libellé fictif" not in terminal.run("list", "--json").stdout


def test_simulation(terminal: Terminal, site: FakeSite) -> None:
    terminal.login()
    result = terminal.run("sync", "--year", "2024", "--dry-run")

    assert result.stdout.strip().endswith("2024-01_bulletin_1a2b3c4d.pdf")
    assert DOWNLOAD not in site.paths()
    assert not terminal.folder.exists()


@pytest.mark.parametrize(
    ("identifier", "code"),
    [("1a2b3c4d", 0), (UUID, 0), ("ffffffff", cli.EXIT_ERROR), ("1a", cli.EXIT_USAGE)],
)
def test_telechargement_par_identifiant(
    terminal: Terminal, site: FakeSite, identifier: str, code: int
) -> None:
    by_year(site, {2024: [raw()]})
    terminal.login()

    assert terminal.run("download", identifier).exit_code == code


def test_incident_arrete_apres_trois_echecs(terminal: Terminal, site: FakeSite) -> None:
    documents = [raw(documentUuid=UUID.replace("1a2b", f"000{n}")) for n in range(5)]
    by_year(site, {2024: documents})
    site.reply(DOWNLOAD, httpx.Response(302, headers={"Location": "/erreur"}))
    terminal.login()

    result = terminal.run("sync", "--json")

    assert result.exit_code == cli.EXIT_UNAVAILABLE
    assert len(json.loads(result.stdout)["failed"]) == service.MAX_CONSECUTIVE_FAILURES
    assert site.paths().count(DOWNLOAD) == service.MAX_CONSECUTIVE_FAILURES


def by_year(site: FakeSite, documents: dict[int, list[dict[str, Any]]]) -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=documents.get(int(request.url.params["annee"]), []))

    site.overrides[DOCUMENTS] = reply
