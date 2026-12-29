"""Données renvoyées par ENSAP."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ensap.dates import month_from_label


@dataclass(frozen=True)
class Captcha:
    """Captcha à présenter à l'utilisateur."""

    uuid: str
    image: bytes = field(repr=False)  # PNG
    audio: bytes = field(repr=False)  # WAV


class DocumentType(StrEnum):
    PAYSLIP = "bulletin"
    TAX_CERTIFICATE = "attestation-fiscale"
    BACK_PAY = "decompte-rappel"
    OTHER = "autre"


_TYPES = {
    "43": DocumentType.PAYSLIP,
    "45": DocumentType.TAX_CERTIFICATE,
    "47": DocumentType.BACK_PAY,
}


class Document(BaseModel):
    """Document de rémunération, tel que listé par le site."""

    model_config = ConfigDict(frozen=True, validate_by_name=True, validate_by_alias=True)

    uuid: UUID = Field(alias="documentUuid")
    year: int = Field(alias="annee", ge=1900, le=9999)
    type_code: str | None = Field(default=None, alias="codeSousThemeGed")
    label: str = Field(alias="libelle1")
    label2: str | None = Field(default=None, alias="libelle2")
    label3: str | None = Field(default=None, alias="libelle3")
    date: datetime | None = Field(default=None, alias="dateDocument")

    @property
    def type(self) -> DocumentType:
        return _TYPES.get(self.type_code or "", DocumentType.OTHER)

    @property
    def month(self) -> int | None:
        """Mois cité dans le libellé, ou None (attestation annuelle par exemple)."""
        return month_from_label(self.label)
