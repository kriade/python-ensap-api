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
    """Écrit le PDF en une opération atomique, lisible par l'utilisateur seul."""
    target = document_path(document, folder)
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
    return target
