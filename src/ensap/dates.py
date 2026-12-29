"""Mois en français et calculs de période."""

import re
import unicodedata
from datetime import date

MONTHS = (
    "janvier",
    "fevrier",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "aout",
    "septembre",
    "octobre",
    "novembre",
    "decembre",
)


def month_from_label(label: str) -> int | None:
    """Numéro du premier mois cité dans un libellé, sans tenir compte des accents."""
    decomposed = unicodedata.normalize("NFKD", label.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    for word in re.findall(r"[a-z]+", plain):
        if word in MONTHS:
            return MONTHS.index(word) + 1
    return None


def previous_month(today: date) -> tuple[int, int]:
    """Année et mois précédents : en janvier, décembre de l'année d'avant."""
    return (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
