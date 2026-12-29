"""Présentation du captcha à l'utilisateur, avec ou sans bureau graphique."""

import io
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops

# Points d'une cellule braille (2 x 4) : position et bit Unicode correspondant.
_DOTS = (
    (0, 0, 0x01),
    (0, 1, 0x02),
    (0, 2, 0x04),
    (1, 0, 0x08),
    (1, 1, 0x10),
    (1, 2, 0x20),
    (0, 3, 0x40),
    (1, 3, 0x80),
)


def has_desktop() -> bool:
    """Indique si une fenêtre a des chances de s'ouvrir devant l'utilisateur."""
    if os.environ.get("SSH_CONNECTION"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def open_image(path: Path) -> bool:
    """Ouvre l'image avec l'application par défaut du système."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
            return True
        command = "open" if sys.platform == "darwin" else "xdg-open"
        result = subprocess.run(
            [command, str(path)],
            check=False,
            timeout=10,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return True  # certaines visionneuses gardent la main tant qu'elles sont ouvertes
    except OSError:
        return False
    return result.returncode == 0


def flatten(image: bytes) -> Image.Image:
    """Pose l'image sur un fond blanc : le site l'envoie noire sur fond transparent."""
    source = Image.open(io.BytesIO(image)).convert("RGBA")
    background = Image.new("RGBA", source.size, "white")
    return Image.alpha_composite(background, source).convert("L")


def to_png(image: bytes) -> bytes:
    """Image recomposée, lisible aussi dans une visionneuse à fond sombre."""
    output = io.BytesIO()
    flatten(image).save(output, format="PNG")
    return output.getvalue()


def to_terminal(image: bytes, columns: int) -> str:
    """Dessine l'image en caractères braille, sur la largeur demandée."""
    ink = ImageChops.invert(flatten(image))
    ink = ink.crop(ink.point(lambda value: 255 if value > 96 else 0).getbbox())
    width = min(ink.width, max(columns, 20) * 2)
    height = max(1, round(ink.height * width / ink.width))
    ink = ink.resize((width, height), Image.Resampling.BOX)

    lines = []
    for top in range(0, height, 4):
        cells = []
        for left in range(0, width, 2):
            bits = 0
            for x, y, bit in _DOTS:
                inside = left + x < width and top + y < height
                pixel = ink.getpixel((left + x, top + y)) if inside else 0
                if isinstance(pixel, int | float) and pixel > 96:
                    bits |= bit
            cells.append(chr(0x2800 + bits))
        lines.append("".join(cells))
    return "\n".join(lines)
