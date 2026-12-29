"""Enregistrement local des documents."""

import os
import tempfile
from pathlib import Path

from ensap.models import Document


def document_path(document: Document, folder: Path) -> Path:
    """Chemin d'un document, par exemple « 2024/2024-01_bulletin_1a2b3c4d.pdf ».

    Seules des valeurs validées (nombres, type connu, UUID) entrent dans le chemin :
    aucun texte du serveur ne peut faire écrire hors du dossier choisi.
    """
    period = f"{document.year}"
    if document.month is not None:
        period += f"-{document.month:02d}"
    name = f"{period}_{document.type}_{document.uuid.hex[:8]}.pdf"
    return folder / str(document.year) / name


def save_document(document: Document, content: bytes, folder: Path) -> Path:
    """Enregistre le PDF et renvoie son chemin."""
    target = document_path(document, folder)
    write_private(target, content)
    return target


def write_private(target: Path, content: bytes) -> None:
    """Écrit un fichier en une opération atomique, lisible par l'utilisateur seul.

    Sous Windows, la protection vient des droits du dossier de l'utilisateur.
    """
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkstemp crée le fichier avec les droits 0600.
    descriptor, name = tempfile.mkstemp(dir=target.parent, prefix=".ensap-", suffix=".part")
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
