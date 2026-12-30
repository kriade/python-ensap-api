"""Garde-fou commun : aucun test ne doit contacter le réseau."""

import socket
from collections.abc import Iterator
from typing import Any, NoReturn

import httpx
import pytest
from fake_site import CODE, IDENTIFIER, PASSWORD, FakeSite

from ensap import EnsapClient


@pytest.fixture(autouse=True)
def reseau_interdit(monkeypatch: pytest.MonkeyPatch) -> None:
    connect = socket.socket.connect

    def local_seulement(self: socket.socket, address: Any) -> None:
        # Sous Windows, asyncio se connecte à lui-même par l'adresse locale.
        if not isinstance(address, tuple) or address[0] not in ("127.0.0.1", "::1"):
            pytest.fail("Un test a tenté d'accéder au réseau.")
        connect(self, address)

    def refuser(*_args: Any, **_kwargs: Any) -> NoReturn:
        pytest.fail("Un test a tenté d'accéder au réseau.")

    monkeypatch.setattr(socket.socket, "connect", local_seulement)
    monkeypatch.setattr(socket, "getaddrinfo", refuser)


@pytest.fixture
def site() -> FakeSite:
    return FakeSite()


@pytest.fixture
def client(site: FakeSite) -> Iterator[EnsapClient]:
    """Client non connecté, branché sur le faux site."""
    with EnsapClient(transport=httpx.MockTransport(site)) as instance:
        yield instance


@pytest.fixture
def session(client: EnsapClient) -> EnsapClient:
    """Client connecté."""
    client.login(IDENTIFIER, PASSWORD, client.get_captcha(), CODE)
    return client
