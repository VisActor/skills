"""Package, reopen, and size Hype rhythm-chart video outputs."""

import math
import os
import shutil
from pathlib import Path

from story import read_json, require


def video_size(aspect: str, resolution: int) -> tuple[int, int]:
    """Compute even-pixel (width, height) for any supported aspect ratio & short-edge resolution."""
    a, b = map(int, str(aspect or "3:4").split(":"))
    unit = min(resolution / min(a, b), 3840 / max(a, b))
    return tuple(math.floor(side * unit / 2 + 0.5) * 2 for side in (a, b))


def resolve_chrome_binary() -> str | None:
    """Locate a local Chromium / Chrome executable for Playwright video export."""
    chrome = os.environ.get("RHYTHM_CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
    if chrome:
        return chrome
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return str(mac) if mac.is_file() else None


def render_video_json(source, output):
    """Restore an offline Hype HTML player directly from a Hype Video.json file."""
    document = read_json(source)
    require(
        isinstance(document, dict)
        and document.get("format") == "rhythm-chart-hype"
        and type(document.get("version")) is int
        and document["version"] == 1,
        "仅支持高燃 Hype Video.json（format='rhythm-chart-hype', version=1）。",
    )
    from hype.build import write_player

    write_player(document, output)
