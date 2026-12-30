"""Commande « ensap ».

Les données vont sur la sortie standard, les messages sur la sortie d'erreur.
"""

import getpass
import io
import json
import shutil
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from ensap import captcha as captcha_view
from ensap import service
from ensap.dates import previous_month
from ensap.errors import EnsapError, ServiceUnavailableError, SessionExpiredError
from ensap.models import DocumentType
from ensap.session import SessionStore

EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_LOGIN_REQUIRED = 3
EXIT_UNAVAILABLE = 4

app = typer.Typer(
    help="Télécharge vos documents de rémunération depuis ensap.gouv.fr.",
    epilog="Codes de sortie : 0 succès, 1 erreur, 2 mauvaise utilisation, "
    "3 connexion nécessaire, 4 site indisponible.",
    no_args_is_help=True,
    # Une trace détaillée pourrait afficher le mot de passe.
    pretty_exceptions_enable=False,
)

JsonOption = Annotated[bool, typer.Option("--json", help="Sortie JSON.")]
YearOption = Annotated[int | None, typer.Option("--year", "-y", help="Année.")]
MonthOption = Annotated[int | None, typer.Option("--month", "-m", min=1, max=12, help="Mois.")]
TypeOption = Annotated[DocumentType | None, typer.Option("--type", "-t", help="Type de document.")]
LastMonthOption = Annotated[bool, typer.Option("--last-month", help="Mois précédent seulement.")]
FolderOption = Annotated[
    Path | None,
    typer.Option(
        "--folder", "-f", envvar="ENSAP_FOLDER", help="Destination. Par défaut : Documents/ensap."
    ),
]


def info(message: str) -> None:
    typer.echo(message, err=True)


def fail(message: str, code: int) -> NoReturn:
    info(message)
    raise typer.Exit(code)


def print_json(data: Any) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@contextmanager
def handle_errors() -> Iterator[None]:
    try:
        yield
    except SessionExpiredError as error:
        fail(str(error), EXIT_LOGIN_REQUIRED)
    except ServiceUnavailableError as error:
        fail(f"{error} Réessayez plus tard.", EXIT_UNAVAILABLE)
    except (EnsapError, OSError) as error:
        fail(str(error), EXIT_ERROR)


def period(year: int | None, month: int | None, last_month: bool) -> tuple[int | None, int | None]:
    if not last_month:
        return year, month
    if year is not None or month is not None:
        fail("--last-month ne se combine pas avec --year ou --month.", EXIT_USAGE)
    return previous_month(date.today())


def report(result: service.FetchResult, dry_run: bool, as_json: bool) -> None:
    if as_json:
        print_json(
            {
                "folder": str(result.folder),
                "dry_run": dry_run,
                "to_download": [str(path) for path in result.missing],
                "downloaded": [str(path) for path in result.downloaded],
                "already_present": result.already_present,
                "failed": result.failed,
            }
        )
    else:
        for path in result.missing if dry_run else result.downloaded:
            typer.echo(path)
    done = f"{len(result.missing)} à télécharger" if dry_run else None
    done = done or f"{len(result.downloaded)} téléchargé(s)"
    info(f"{done}, {result.already_present} déjà présent(s), {len(result.failed)} en échec.")
    if result.failed:
        raise typer.Exit(EXIT_UNAVAILABLE)


def is_interactive() -> bool:
    return sys.stdin.isatty()


def ask_captcha(image: bytes, audio: bytes) -> str:
    with tempfile.TemporaryDirectory(
        prefix="ensap-captcha-",
        ignore_cleanup_errors=True,  # Windows : la visionneuse peut encore tenir le fichier
    ) as folder:
        image_path, audio_path = Path(folder, "captcha.png"), Path(folder, "captcha.wav")
        image_path.write_bytes(captcha_view.to_png(image))
        audio_path.write_bytes(audio)
        if not (captcha_view.has_desktop() and captcha_view.open_image(image_path)):
            info(captcha_view.to_terminal(image, shutil.get_terminal_size().columns))
            info("Agrandissez le terminal et demandez un autre captcha si l'image est illisible.")
        info(f"Image : {image_path}\nAudio : {audio_path}")
        answer: str = typer.prompt(
            "Caractères du captcha (Entrée pour en changer)",
            default="",
            show_default=False,
            err=True,
        )
        return answer.strip()


@app.command()
def login(
    force: Annotated[bool, typer.Option("--force", help="Remplacer la session en cours.")] = False,
) -> None:
    """Ouvre une session (numéro de sécurité sociale, mot de passe, captcha)."""
    if not is_interactive():
        fail("La connexion demande un terminal interactif : le captcha se saisit.", EXIT_USAGE)
    store = SessionStore()
    with handle_errors():
        session = store.load()
        if session and not force:
            current = service.new_client(session.cookies)
            try:
                active = current.is_session_active()
            finally:
                current.close()
            if active:
                info("Une session est déjà ouverte (--force pour la remplacer).")
                return

        client = service.new_client()
        try:
            identifier: str = typer.prompt("Numéro de sécurité sociale (15 caractères)", err=True)
            password = getpass.getpass("Mot de passe ENSAP (non affiché) : ")
            code = ""
            while not code:
                captcha = client.get_captcha()
                code = ask_captcha(captcha.image, captcha.audio)
            try:
                client.login(identifier, password, captcha, code)
            except ValueError as error:
                fail(f"{error} Rien n'a été envoyé.", EXIT_USAGE)
            except EnsapError:
                info("Le site bloque l'accès après 3 échecs : vérifiez avant de recommencer.")
                raise
            store.save(client.export_cookies())
        finally:
            client.close()
    info("Connecté.")


@app.command()
def logout() -> None:
    """Ferme la session et efface les cookies enregistrés."""
    store = SessionStore()
    session = store.load()
    store.clear()
    if session is None:
        info("Aucune session enregistrée.")
        return
    with handle_errors():
        client = service.new_client(session.cookies)
        try:
            client.logout()
        finally:
            client.close()
    info("Déconnecté.")


@app.command()
def status(as_json: JsonOption = False) -> None:
    """Indique si la session est active. Code de sortie 3 sinon."""
    store = SessionStore()
    session = store.load()
    active = False
    if session:
        with handle_errors():
            client = service.new_client(session.cookies)
            try:
                active = client.is_session_active()
            finally:
                client.close()
    minutes = (
        int((datetime.now(UTC) - session.opened_at).total_seconds() // 60) if session else None
    )
    if as_json:
        print_json({"active": active, "opened_minutes_ago": minutes})
    elif active:
        typer.echo(f"Session active, ouverte il y a {minutes} min.")
    elif session:
        typer.echo(f"Session expirée, ouverte il y a {minutes} min. Lancez : ensap login")
    else:
        typer.echo("Aucune session. Lancez : ensap login")
    if not active:
        store.clear()
        raise typer.Exit(EXIT_LOGIN_REQUIRED)


@app.command("list")
def list_command(
    year: YearOption = None,
    month: MonthOption = None,
    kind: TypeOption = None,
    last_month: LastMonthOption = False,
    as_json: JsonOption = False,
) -> None:
    """Liste les documents disponibles."""
    year, month = period(year, month, last_month)
    with handle_errors(), service.open_session() as client:
        documents = service.select(client, year, month, kind)
    if as_json:
        print_json([service.summarize(d) for d in documents])
        return
    for d in documents:
        when = f"{d.year}-{d.month:02d}" if d.month else f"{d.year}   "
        typer.echo(f"{d.uuid.hex[:8]}  {when}  {d.type.value:<20}{d.label}")
    info(f"{len(documents)} document(s).")


@app.command()
def sync(
    folder: FolderOption = None,
    year: YearOption = None,
    month: MonthOption = None,
    kind: TypeOption = None,
    last_month: LastMonthOption = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Montrer sans rien télécharger.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Télécharge les documents qui manquent dans le dossier."""
    year, month = period(year, month, last_month)
    with handle_errors(), service.open_session() as client:
        documents = service.select(client, year, month, kind)
        target = folder or service.default_folder()
        result = service.fetch(client, documents, target, dry_run=dry_run, notify=info)
    report(result, dry_run, as_json)


@app.command()
def download(
    ids: Annotated[list[str], typer.Argument(help="Identifiants donnés par « ensap list ».")],
    folder: FolderOption = None,
    as_json: JsonOption = False,
) -> None:
    """Télécharge des documents précis."""
    with handle_errors(), service.open_session() as client:
        try:
            documents = service.find(client, ids)
        except ValueError as error:
            fail(str(error), EXIT_USAGE)
        result = service.fetch(client, documents, folder or service.default_folder(), notify=info)
    report(result, False, as_json)


@app.command()
def mcp(folder: FolderOption = None) -> None:
    """Lance le serveur MCP local, pour les assistants sans terminal."""
    try:
        from ensap.mcp_server import build_server
    except ModuleNotFoundError as error:
        if error.name != "mcp":
            raise
        fail("Module MCP absent. Installez l'option « mcp » : uv sync --extra mcp", EXIT_ERROR)
    build_server(folder or service.default_folder()).run("stdio")


def show_version(value: bool) -> None:
    if value:
        typer.echo(version("python-ensap-api"))
        raise typer.Exit


@app.callback()
def options(
    _version: Annotated[
        bool, typer.Option("--version", callback=show_version, is_eager=True, help="Version.")
    ] = False,
) -> None:
    pass


def main() -> None:
    # Sous Windows, une sortie redirigée n'est pas en UTF-8 par défaut.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    app()
