import io
import subprocess
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from ensap import captcha


def transparent_png() -> bytes:
    """Comme le site : pixels tous noirs, dessin porté par la transparence."""
    image = Image.new("RGBA", (400, 130), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle((100, 30, 300, 100), fill=(0, 0, 0, 255))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_transparence_posee_sur_du_blanc() -> None:
    flat = Image.open(io.BytesIO(captcha.to_png(transparent_png())))

    assert flat.getpixel((0, 0)) == 255
    assert flat.getpixel((200, 60)) == 0


@pytest.mark.parametrize("columns", [40, 80, 300])
def test_dessin_dans_le_terminal(columns: int) -> None:
    lines = captcha.to_terminal(transparent_png(), columns).splitlines()

    assert max(map(len, lines)) <= columns
    assert lines[0].startswith("\u28ff")
    assert set("".join(lines)) != {"\u28ff", "\u2800"} or len(lines) > 3


def test_image_vide_sans_plantage() -> None:
    output = io.BytesIO()
    Image.new("RGBA", (40, 13), (0, 0, 0, 0)).save(output, format="PNG")

    assert captcha.to_terminal(output.getvalue(), 80)


@pytest.mark.parametrize(
    ("platform", "variables", "expected"),
    [
        ("win32", {}, True),
        ("darwin", {}, True),
        ("darwin", {"SSH_CONNECTION": "x"}, False),
        ("linux", {}, False),
        ("linux", {"DISPLAY": ":0"}, True),
        ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, True),
        ("linux", {"DISPLAY": ":10", "SSH_CONNECTION": "x"}, False),
    ],
)
def test_detection_du_bureau(
    monkeypatch: pytest.MonkeyPatch, platform: str, variables: dict[str, str], expected: bool
) -> None:
    for name in ("SSH_CONNECTION", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("sys.platform", platform)

    assert captcha.has_desktop() is expected


@pytest.mark.parametrize(
    ("platform", "command"), [("darwin", "open"), ("linux", "xdg-open"), ("win32", "startfile")]
)
def test_ouverture_selon_le_systeme(
    monkeypatch: pytest.MonkeyPatch, platform: str, command: str
) -> None:
    calls: list[str] = []

    def run(arguments: list[str], **_options: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(arguments[0])
        return subprocess.CompletedProcess(arguments, 0)

    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.setattr("os.startfile", lambda _path: calls.append("startfile"), raising=False)
    monkeypatch.setattr("sys.platform", platform)

    assert captcha.open_image(Path("captcha.png"))
    assert calls == [command]


def test_visionneuse_absente(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(*_args: Any, **_options: Any) -> None:
        raise FileNotFoundError

    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.setattr("sys.platform", "linux")

    assert not captcha.open_image(Path("captcha.png"))
