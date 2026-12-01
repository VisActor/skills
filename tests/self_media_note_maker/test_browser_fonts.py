"""Real FontFace decoding with deterministic transport; no model or CDN dependency."""

import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/self-media-note-maker"
FIXTURE = Path(__file__).parent / "fixtures"
spec = importlib.util.spec_from_file_location("note_fonts", SKILL / "scripts/font_resources.py")
fonts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fonts)


@pytest.fixture
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        options = {"headless": True}
        if os.getenv("NOTE_FONT_BROWSER"):
            options["executable_path"] = os.environ["NOTE_FONT_BROWSER"]
        try:
            instance = pw.chromium.launch(**options)
        except api.Error as exc:
            pytest.skip(f"Chromium not installed: {exc}")
        yield instance
        instance.close()


def document(bootstrap):
    return (
        '<html><body><section class="page" style="font-family:Barlow;font-weight:700">Hello world</section>'
        + bootstrap
        + "</body></html>"
    )


def locked_bootstrap(timeout=2):
    """Use a licensed test face with a fixed digest, without editing runtime locks."""
    bootstrap = fonts.bootstrap(["Barlow"], timeout=timeout)
    match = re.search(
        r'(<script id="note-font-config" type="application/json">)(.*?)(</script>)', bootstrap
    )
    config = json.loads(match.group(2))
    config["lockedFaces"] = [
        {
            "family": "Barlow",
            "weight": "700",
            "style": "normal",
            "unicodeRange": "",
            "url": "https://font.test/test.woff2",
            "sha256": hashlib.sha256((FIXTURE / "barlow.woff2").read_bytes()).hexdigest(),
        }
    ]
    return bootstrap[: match.start(2)] + json.dumps(config) + bootstrap[match.end(2) :]


def show_html(page, content):
    # A secure synthetic document gives the real loader its browser Web Crypto API.
    page.route(
        "https://artwork.test/", lambda route: route.fulfill(body=content, content_type="text/html")
    )
    page.goto("https://artwork.test/")


def test_cdn_fonts_freeze_into_html_and_reopen_without_network(browser):
    page = browser.new_page()
    requests = []

    def route(request):
        requests.append(request.request.url)
        request.fulfill(
            body=(FIXTURE / "barlow.woff2").read_bytes(),
            content_type="font/woff2",
            headers={"Access-Control-Allow-Origin": "*"},
        )

    page.route("https://font.test/**", route)
    show_html(page, document(locked_bootstrap()))
    result = fonts.freeze(page)
    assert result[0]["source"] == "cdn" and result[0]["status"] == "loaded"
    assert requests == ["https://font.test/test.woff2"]
    frozen = page.content()
    assert "data:application/octet-stream;base64," in frozen
    assert not page.locator("script[data-note-font-loader]").count()
    page.close()
    offline = browser.new_page()
    offline.route("**/*", lambda route: pytest.fail("Frozen font requested network"))
    show_html(offline, frozen)
    assert offline.evaluate(
        'async()=> (await document.fonts.load(\'700 24px "Barlow"\',"Hello")).length'
    )
    offline.close()


def test_cdn_failure_uses_licensed_local_font(browser):
    page = browser.new_page()
    page.route("https://**/*", lambda route: route.abort())
    # pytest temporary paths are unnecessary: the existing fixture is the only optional face.
    config = fonts.bootstrap(["Barlow"], timeout=2)
    local = {"family": "Barlow", "weight": "700", "file": "barlow.woff2", "licenseFile": "OFL.txt"}
    # Create the manifest in a temporary directory owned by this test.
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        for file in ("barlow.woff2", "OFL.txt"):
            shutil.copyfile(FIXTURE / file, directory / file)
        (directory / "fonts.json").write_text(json.dumps([local]))
        config = fonts.bootstrap(["Barlow"], directory, timeout=2)
    show_html(page, document(config))
    result = fonts.freeze(page)
    assert result[0]["source"] == "local-woff2" and "cdn:" in result[0]["reason"]
    assert "SIL OPEN FONT LICENSE" in page.content()
    page.close()


def test_empty_cdn_response_falls_back_without_remote_faces(browser):
    page = browser.new_page()
    page.route(
        "https://**/*",
        lambda route: route.fulfill(body="", headers={"Access-Control-Allow-Origin": "*"}),
    )
    show_html(page, document(locked_bootstrap(timeout=0.3)))
    result = fonts.freeze(page)
    assert result[0]["source"] == "system" and result[0]["status"] == "fallback"
    assert page.evaluate("document.fonts.size") == 0
    assert not page.locator('link[rel="stylesheet"]').count()
    page.close()


def test_font_timeout_does_not_install_a_late_face(browser):
    import time

    page = browser.new_page()

    def route(request):
        time.sleep(0.25)
        try:
            request.fulfill(
                body=(FIXTURE / "barlow.woff2").read_bytes(),
                headers={"Access-Control-Allow-Origin": "*"},
            )
        except Exception:
            pass  # A timeout-aborted request may no longer accept a response.

    page.route("https://font.test/**", route)
    show_html(page, document(locked_bootstrap(timeout=0.05)))
    result = fonts.freeze(page)
    assert result[0]["status"] == "fallback" and "timed out" in result[0]["reason"].lower()
    page.wait_for_timeout(350)
    assert page.evaluate("document.fonts.size") == 0
    assert not page.locator("style[data-note-fonts]").count()
    page.close()


def test_corrupt_pinned_font_is_rejected_without_installing_a_face(browser):
    page = browser.new_page()
    page.route(
        "https://font.test/**",
        lambda route: route.fulfill(
            body=b"changed resource", headers={"Access-Control-Allow-Origin": "*"}
        ),
    )
    show_html(page, document(locked_bootstrap()))
    result = fonts.freeze(page)
    assert result[0]["status"] == "fallback" and "SHA256 mismatch" in result[0]["reason"]
    assert page.evaluate("document.fonts.size") == 0
    page.close()
