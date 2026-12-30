import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from fake_site import CODE, DOWNLOAD, IDENTIFIER, PASSWORD, FakeSite
from mcp.client import Client

from ensap import EnsapClient, service
from ensap.mcp_server import build_server
from ensap.session import SessionStore

ID = "1a2b3c4d-0000-4000-8000-000000000001"


@pytest.fixture
def folder(site: FakeSite, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr("platformdirs.user_state_path", lambda *_a, **_k: tmp_path / "state")
    monkeypatch.setattr(
        service, "new_client", lambda cookies=None: EnsapClient(httpx.MockTransport(site), cookies)
    )
    return tmp_path / "documents"


@pytest.fixture
def connected(folder: Path, session: EnsapClient) -> Path:
    SessionStore().save(session.export_cookies())
    return folder


def call(folder: Path, tool: str, **arguments: Any) -> tuple[bool, str]:
    async def run() -> tuple[bool, str]:
        async with Client(build_server(folder)) as client:
            result = await client.call_tool(tool, arguments)
            return bool(result.is_error), result.model_dump_json()

    return asyncio.run(run())


def test_outils_exposes(folder: Path) -> None:
    async def names() -> set[str]:
        async with Client(build_server(folder)) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    assert asyncio.run(names()) == {"session_status", "list_documents", "download_documents"}


def test_sans_session(folder: Path, site: FakeSite) -> None:
    error, content = call(folder, "list_documents")
    assert error
    assert "ensap login" in content

    error, content = call(folder, "session_status")
    assert not error
    assert "ensap login" in content
    assert site.requests == []


def test_liste_puis_telechargement(connected: Path) -> None:
    error, content = call(connected, "list_documents", year=2024)
    assert not error, content
    assert ID in content
    assert "Employeur fictif" not in content
    assert "Libellé fictif" not in content

    error, content = call(connected, "download_documents", ids=[ID])
    assert not error, content
    assert len(list(connected.rglob("*.pdf"))) == 1


def test_aucun_secret_transmis(connected: Path) -> None:
    for tool, arguments in (
        ("session_status", {}),
        ("list_documents", {}),
        ("download_documents", {"ids": [ID]}),
    ):
        _, content = call(connected, tool, **arguments)
        for secret in (IDENTIFIER, PASSWORD, CODE, "lemonap", "%PDF"):
            assert secret not in content


def test_trop_de_telechargements_refuses(connected: Path, site: FakeSite) -> None:
    error, _ = call(connected, "download_documents", ids=[ID] * 13)

    assert error
    assert DOWNLOAD not in site.paths()
