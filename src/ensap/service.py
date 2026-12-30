"""Opérations sur la session et les documents, indépendantes de l'affichage."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

import platformdirs

from ensap.client import Cookie, EnsapClient
from ensap.errors import EnsapError, ServiceUnavailableError, SessionExpiredError
from ensap.models import Document, DocumentType
from ensap.session import SessionStore
from ensap.storage import document_path, save_document

# Chaque échec peut prendre une minute : inutile d'insister pendant un incident.
MAX_CONSECUTIVE_FAILURES = 3
LOGIN_HINT = "Session absente ou expirée. Lancez : ensap login"


class DocumentSummary(TypedDict):
    """Description d'un document. Omet les libellés secondaires, au contenu non garanti."""

    id: str
    year: int
    month: int | None
    type: str
    label: str


@dataclass
class FetchResult:
    folder: Path
    missing: list[Path] = field(default_factory=list)
    downloaded: list[Path] = field(default_factory=list)
    already_present: int = 0
    failed: list[str] = field(default_factory=list)


def new_client(cookies: list[Cookie] | None = None) -> EnsapClient:
    return EnsapClient(cookies=cookies)


def default_folder() -> Path:
    return platformdirs.user_documents_path() / "ensap"


@contextmanager
def open_session() -> Iterator[EnsapClient]:
    """Client utilisant la session enregistrée, tenue à jour après usage."""
    store = SessionStore()
    session = store.load()
    if session is None:
        raise SessionExpiredError(LOGIN_HINT)
    client = new_client(session.cookies)
    try:
        yield client
        store.save(client.export_cookies(), session.opened_at)
    except SessionExpiredError:
        store.clear()
        raise SessionExpiredError(LOGIN_HINT) from None
    finally:
        client.close()


def select(
    client: EnsapClient,
    year: int | None = None,
    month: int | None = None,
    kind: DocumentType | None = None,
) -> list[Document]:
    """Documents correspondant aux filtres, du plus ancien au plus récent."""
    documents = [
        document
        for current in client.list_years()
        if year is None or current == year
        for document in client.list_documents(current)
        if (month is None or document.month == month) and (kind is None or document.type is kind)
    ]
    return sorted(documents, key=lambda d: (d.year, d.month or 0, d.type, d.uuid))


def find(client: EnsapClient, ids: Iterable[str]) -> list[Document]:
    """Retrouve des documents par identifiant, complet ou réduit à 8 caractères au moins."""
    wanted = dict.fromkeys(value.replace("-", "").lower() for value in ids)
    if any(len(value) < 8 for value in wanted):
        raise ValueError("Un identifiant comporte au moins 8 caractères.")
    documents = select(client)
    chosen: dict[str, Document] = {}
    for value in wanted:
        matches = [d for d in documents if d.uuid.hex.startswith(value)]
        if len(matches) != 1:
            raise EnsapError(f"Identifiant introuvable ou ambigu : {value}")
        chosen[matches[0].uuid.hex] = matches[0]
    return list(chosen.values())


def fetch(
    client: EnsapClient,
    documents: list[Document],
    folder: Path,
    *,
    dry_run: bool = False,
    notify: Callable[[str], None] = lambda _message: None,
) -> FetchResult:
    """Télécharge les documents absents du dossier."""
    folder = folder.expanduser()
    missing = [d for d in documents if not document_path(d, folder).exists()]
    result = FetchResult(
        folder=folder,
        missing=[document_path(d, folder) for d in missing],
        already_present=len(documents) - len(missing),
    )
    consecutive = 0
    for number, document in enumerate([] if dry_run else missing, start=1):
        notify(f"[{number}/{len(missing)}] {document_path(document, folder).name}")
        try:
            path = save_document(document, client.download(document), folder)
        except ServiceUnavailableError as error:
            notify(f"  échec : {error}")
            result.failed.append(str(document.uuid))
            consecutive += 1
            if consecutive == MAX_CONSECUTIVE_FAILURES:
                notify("Trop d'échecs à la suite, arrêt.")
                break
            continue
        consecutive = 0
        result.downloaded.append(path)
    return result


def summarize(document: Document) -> DocumentSummary:
    return {
        "id": str(document.uuid),
        "year": document.year,
        "month": document.month,
        "type": document.type.value,
        "label": document.label,
    }
