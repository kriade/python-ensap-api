"""Comportement de l'ancien connecteur, à préserver ou à corriger en phase 2.

Les défauts connus sont marqués « xfail » strict : le test signalera leur correction.
Toutes les données sont fictives.
"""

from typing import Any
from unittest.mock import MagicMock

import pytest

from ensap.connector import Connector


def document(**champs: Any) -> dict[str, Any]:
    return {
        "documentUuid": "00000000-0000-4000-8000-000000000001",
        "nomDocument": "2024_01_BP_test.pdf",
        "annee": 2024,
        "libelle1": "Janvier 2024",
        "libelle3": "Employeur fictif",
        **champs,
    }


@pytest.mark.parametrize(("code", "attendu"), [(60, True), (61, False), (68, False)])
def test_code_de_connexion(code: int, attendu: bool) -> None:
    connecteur = Connector()
    connecteur.s = MagicMock()
    connecteur.s.post.return_value.json.return_value = {"code": code}

    assert connecteur.is_authenticate("identifiant", "secret") is attendu


@pytest.mark.parametrize(
    ("libelle", "mois"),
    [("Janvier 2024", 1), ("Février 2024", 2), ("Août 2024", 8), ("Décembre 2024", 12)],
)
def test_bulletin_mois_en_francais(libelle: str, mois: int) -> None:
    [resultat] = Connector().parse_documents([document(libelle1=libelle)])

    assert (resultat["tag"], resultat["month"]) == ("BP", mois)
    assert resultat["filename"] == "2024_01_Bulletin_de_paie_test.pdf"


def test_attestation_fiscale_sans_mois() -> None:
    [resultat] = Connector().parse_documents([document(libelle3=None)])

    assert (resultat["tag"], resultat["month"]) == ("AF", "")


def test_filtre_par_mois() -> None:
    documents = [{"month": 1}, {"month": 2}, {"month": ""}]

    assert Connector().filter_by_month(documents, 2) == [{"month": 2}]


@pytest.mark.xfail(raises=AttributeError, reason="défaut connu : libellé sans mois")
def test_libelle_sans_mois() -> None:
    Connector().parse_documents([document(libelle1="Rappel 2024")])


@pytest.mark.xfail(raises=AssertionError, reason="défaut connu : rappel classé en bulletin")
def test_decompte_de_rappel() -> None:
    [resultat] = Connector().parse_documents([document(codeSousThemeGed="47")])

    assert resultat["tag"] == "DR"


@pytest.mark.xfail(raises=KeyError, reason="défaut connu : nomDocument absent du site actuel")
def test_reponse_actuelle_sans_nom_de_document() -> None:
    actuel = document()
    del actuel["nomDocument"]

    Connector().parse_documents([actuel])
