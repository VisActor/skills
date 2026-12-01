"""Select a supplied or host-managed browser without installing any executable."""

import shutil
from pathlib import Path


def browser_path(explicit=None):
    if explicit:
        return str(explicit)
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ):
        if Path(candidate).is_file():
            return candidate
    # None delegates to the host's Playwright-managed installation; launch errors
    # remain visible in the scene's export report, never install on its behalf.
    return None
