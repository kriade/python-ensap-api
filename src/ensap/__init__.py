"""Accès aux documents de rémunération de l'espace ENSAP."""

from ensap.client import EnsapClient
from ensap.dates import previous_month
from ensap.errors import (
    AccountActionRequiredError,
    AccountLockedError,
    ApiChangedError,
    EnsapError,
    InvalidCaptchaError,
    InvalidCredentialsError,
    LoginError,
    ServiceUnavailableError,
    SessionExpiredError,
)
from ensap.models import Captcha, Document, DocumentType
from ensap.storage import document_path, save_document

__all__ = [
    "AccountActionRequiredError",
    "AccountLockedError",
    "ApiChangedError",
    "Captcha",
    "Document",
    "DocumentType",
    "EnsapClient",
    "EnsapError",
    "InvalidCaptchaError",
    "InvalidCredentialsError",
    "LoginError",
    "ServiceUnavailableError",
    "SessionExpiredError",
    "document_path",
    "previous_month",
    "save_document",
]
