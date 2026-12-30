"""Serveur MCP local. Il ne permet ni de se connecter, ni de lire le contenu des documents."""

from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from ensap import service
from ensap.client import EnsapClient
from ensap.errors import EnsapError, SessionExpiredError
from ensap.models import DocumentType

INSTRUCTIONS = """\
Documents de rémunération de l'utilisateur sur ensap.gouv.fr.
La connexion exige un captcha : seul l'utilisateur peut la faire, en lançant « ensap login »
dans son terminal. Ne demandez jamais son numéro de sécurité sociale, son mot de passe
ou le captcha.
Les outils ne donnent pas le contenu des PDF, seulement leur emplacement.
"""
MAX_DOWNLOADS = 12


class Status(TypedDict):
    active: bool
    hint: str


class Downloads(TypedDict):
    downloaded: list[str]
    already_present: int
    failed: list[str]


@contextmanager
def open_session() -> Iterator[EnsapClient]:
    """Transmet nos messages d'erreur, que le SDK masquerait sinon à l'assistant."""
    try:
        with service.open_session() as client:
            yield client
    except (EnsapError, ValueError) as error:
        raise ToolError(str(error)) from None


def build_server(folder: Path) -> MCPServer:
    """Le dossier est fixé au lancement : l'assistant ne choisit pas où écrire."""
    server = MCPServer(
        "ensap", instructions=INSTRUCTIONS, version=version("python-ensap-api"), log_level="WARNING"
    )

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def session_status() -> Status:
        """Indique si la session ENSAP est active."""
        try:
            with service.open_session() as client:
                active = client.is_session_active()
        except SessionExpiredError:
            active = False
        return {"active": active, "hint": "" if active else service.LOGIN_HINT}

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def list_documents(
        year: int | None = None,
        month: Annotated[int | None, Field(ge=1, le=12)] = None,
        kind: DocumentType | None = None,
    ) -> list[service.DocumentSummary]:
        """Liste les documents disponibles. Préciser l'année est plus rapide."""
        with open_session() as client:
            return [service.summarize(d) for d in service.select(client, year, month, kind)]

    @server.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=True))
    def download_documents(
        ids: Annotated[list[str], Field(min_length=1, max_length=MAX_DOWNLOADS)],
    ) -> Downloads:
        """Télécharge des documents sur l'ordinateur de l'utilisateur, d'après leur « id »."""
        with open_session() as client:
            result = service.fetch(client, service.find(client, ids), folder)
        return {
            "downloaded": [str(path) for path in result.downloaded],
            "already_present": result.already_present,
            "failed": result.failed,
        }

    return server
