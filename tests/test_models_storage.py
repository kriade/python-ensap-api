import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fake_site import PDF, raw_document
from pydantic import ValidationError

from ensap import Document, DocumentType, document_path, previous_month, save_document
from ensap.dates import MONTHS, month_from_label


def document(**fields: Any) -> Document:
    return Document.model_validate(raw_document(**fields))


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("43", DocumentType.PAYSLIP),
        ("45", DocumentType.TAX_CERTIFICATE),
        ("47", DocumentType.BACK_PAY),
        ("99", DocumentType.OTHER),
        (None, DocumentType.OTHER),
    ],
)
def test_type_selon_le_code_du_site(code: str | None, expected: DocumentType) -> None:
    assert document(codeSousThemeGed=code).type is expected


def test_date_du_site() -> None:
    parsed = document().date
    assert parsed is not None
    assert parsed.isoformat() == "2024-01-28T10:00:00+01:00"


@pytest.mark.parametrize(
    ("label", "month"),
    [
        *((name, number) for number, name in enumerate(MONTHS, start=1)),
        ("FÉVRIER 2024", 2),
        ("Août 2024", 8),
        ("De\u0301cembre 2024", 12),
        ("Bulletin de mars 2024", 3),
        ("Rappel 2024", None),
        ("Maintenance 2024", None),
        ("", None),
    ],
)
def test_mois_du_libelle(label: str, month: int | None) -> None:
    assert month_from_label(label) == month


@pytest.mark.parametrize(
    ("today", "expected"),
    [(date(2026, 1, 15), (2025, 12)), (date(2026, 3, 31), (2026, 2))],
)
def test_mois_precedent(today: date, expected: tuple[int, int]) -> None:
    assert previous_month(today) == expected


def test_chemin(tmp_path: Path) -> None:
    assert document_path(document(), tmp_path) == (
        tmp_path / "2024" / "2024-01_bulletin_1a2b3c4d.pdf"
    )
    annual = document(codeSousThemeGed="45", libelle1="Attestation fiscale")
    assert document_path(annual, tmp_path).name == "2024_attestation-fiscale_1a2b3c4d.pdf"


def test_libelle_hostile_reste_dans_le_dossier(tmp_path: Path) -> None:
    hostile = document(libelle1="../../etc/passwd")
    assert document_path(hostile, tmp_path).parent == tmp_path / "2024"
    with pytest.raises(ValidationError):
        document(documentUuid="../../etc/passwd")


def test_enregistrement(tmp_path: Path) -> None:
    path = save_document(document(), PDF, tmp_path / "ensap")

    assert path.read_bytes() == PDF
    if sys.platform != "win32":
        assert path.stat().st_mode & 0o777 == 0o600
    assert list(path.parent.iterdir()) == [path]


def test_ecriture_interrompue_garde_l_ancien_fichier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_document(document(), PDF, tmp_path)

    def fail(_descriptor: int) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr("os.fsync", fail)
    with pytest.raises(OSError, match="disque plein"):
        save_document(document(), b"%PDF- autre", tmp_path)

    assert path.read_bytes() == PDF
    assert list(path.parent.iterdir()) == [path]
