"""Garde-fou commun : aucun test ne doit contacter le réseau."""

import socket
from typing import Any, NoReturn

import pytest


@pytest.fixture(autouse=True)
def reseau_interdit(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuser(*_args: Any, **_kwargs: Any) -> NoReturn:
        pytest.fail("Un test a tenté d'accéder au réseau.")

    monkeypatch.setattr(socket.socket, "connect", refuser)
    monkeypatch.setattr(socket, "getaddrinfo", refuser)
