"""Portable font bootstrap: CDN, optional licensed local WOFF2, system fallback."""

import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def bootstrap(families, assets=None, mode="auto", timeout=20, licenses=None):
    if mode not in {"auto", "offline", "system"} or not 0 < timeout <= 60:
        raise ValueError("Invalid font mode or timeout")
    local = []
    assets = Path(assets).resolve() if assets else None
    manifest = assets / "fonts.json" if assets else None
    if manifest and manifest.exists():
        for spec in json.loads(manifest.read_text(encoding="utf-8")):
            file = (assets / spec["file"]).resolve(strict=True)
            license_file = (assets / spec["licenseFile"]).resolve(strict=True)
            if not all(p.is_relative_to(assets) and p.is_file() for p in (file, license_file)):
                raise ValueError("Font and license must be inside font assets")
            if file.suffix != ".woff2" or file.read_bytes()[:4] != b"wOF2":
                raise ValueError("Local font must be WOFF2")
            license_text = license_file.read_text(encoding="utf-8")
            if not license_text.strip():
                raise ValueError("Font license must not be empty")
            local.append(
                {
                    "family": spec["family"],
                    "weight": str(spec.get("weight", "400")),
                    "style": spec.get("style", "normal"),
                    "unicodeRange": spec.get("unicodeRange", ""),
                    "src": 'url("data:font/woff2;base64,'
                    + base64.b64encode(file.read_bytes()).decode()
                    + '")',
                    "license": license_text,
                }
            )
    config = {
        "families": families,
        "local": local,
        "licenses": licenses or {},
        "lockedFaces": json.loads((ROOT / "assets/font-lock.json").read_text())["faces"],
        "mode": mode,
        "timeout": timeout,
    }
    payload = json.dumps(config, ensure_ascii=False).replace("<", "\\u003c")
    code = (ROOT / "scripts/font-loader.js").read_text(encoding="utf-8")
    return (
        '<script id="note-font-config" type="application/json">'
        + payload
        + "</script><script data-note-font-loader>"
        + code
        + "</script>"
    )


def freeze(page):
    """Await the bootstrap, retain embedded font styles/config licenses, remove executable loader."""
    records = page.evaluate(
        "async()=>await (window.__NOTE_FONTS_READY__ || JSON.parse(document.querySelector('meta[name=\"note-font-status\"]')?.content || '[]'))"
    )
    page.evaluate("document.querySelector('script[data-note-font-loader]')?.remove()")
    return records
