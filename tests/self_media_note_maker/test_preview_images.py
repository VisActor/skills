"""Real-browser checks for binary-only preview media, copy and offline downloads."""

import base64
import importlib.util
import io
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2] / "skills/self-media-note-maker/references/modules"
SCENES = ("outfit", "travel", "food", "emotion")


def publisher(scene):
    spec = importlib.util.spec_from_file_location(
        "preview_publisher", ROOT / scene / "scripts/publish_images.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png(color):
    stream = io.BytesIO()
    Image.new("RGB", (32, 48), color).save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize("scene", SCENES)
def test_preview_keeps_copy_and_png_bytes_across_views(browser, tmp_path, scene):
    originals = [png("#db8a65"), png("#5c997b")]
    payload = (
        '<img src=x onerror="window.previewXSS=1"> & </script><script>window.previewXSS=2</script>'
    )
    data = {
        "label": scene,
        "title": payload,
        "body": "Keep this exact line.\n" + payload,
        "tags": [payload],
        "images": [base64.b64encode(raw).decode() for raw in originals],
    }
    target = tmp_path / "preview.html"
    target.write_text(publisher(scene).render_preview(data))
    page = browser.new_page(accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(target.as_uri())
    page.wait_for_function("document.getElementById('hero').naturalWidth === 32")
    assert page.locator("#post-title").text_content() == data["title"]
    assert page.locator("#post-body").text_content() == data["body"]
    assert page.locator("#hero").get_attribute("src").startswith("blob:")
    page.locator("#next").click()
    assert page.locator("#page-count").text_content() == "2 / 2"
    page.locator("#zoom-image").click()
    assert page.locator("#viewer-image").get_attribute("src").startswith("blob:")
    page.locator("#close-image").click()
    page.locator("#open-preview").click()
    frame = page.frame_locator("#preview-frame")
    frame.locator("#hero").wait_for()
    page.wait_for_function(
        "document.getElementById('preview-frame').contentDocument.getElementById('hero').naturalWidth === 32"
    )
    assert frame.locator("#hero").get_attribute("src").startswith("blob:")
    assert frame.locator("#title").text_content() == data["title"]
    assert (
        frame.locator("#body-opening").text_content() + frame.locator("#body-rest").text_content()
        == data["body"]
    )
    assert frame.locator("#count").text_content() == "2 / 2"
    frame.locator("#prev").click()
    page.wait_for_function("document.getElementById('page-count').textContent === '1 / 2'")
    page.locator("#close-preview").click()
    page.locator("#download-menu summary").click()
    with page.expect_download() as download:
        page.locator("#download-one").click()
    assert Path(download.value.path()).read_bytes() == originals[0]
    page.locator("#download-menu summary").click()
    with page.expect_download() as download:
        page.locator("#download-all").click()
    with ZipFile(download.value.path()) as archive:
        assert [archive.read(name) for name in archive.namelist()] == originals
    assert page.evaluate("window.previewXSS") is None
    assert errors == []
    page.close()


@pytest.mark.parametrize("scene", SCENES)
@pytest.mark.parametrize(
    "image",
    ["<svg onload=alert(1)>", base64.b64encode(b"<html>not a PNG</html>").decode(), "AA=A", "===="],
)
def test_preview_rejects_non_png_media_before_assigning_a_source(browser, tmp_path, scene, image):
    data = {"label": scene, "title": "Title", "body": "Body", "tags": [], "images": [image]}
    target = tmp_path / "invalid.html"
    target.write_text(publisher(scene).render_preview(data))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(target.as_uri())
    assert any("Invalid" in error for error in errors)
    assert page.locator("#hero").get_attribute("src") is None
    assert page.locator("#thumbs img").count() == 0
    page.close()


@pytest.fixture(scope="module")
def large_png():
    # No committed image fixture: deterministic incompressible pixels exercise the
    # actual post resolution rather than a tiny color block that misses V8 limits.
    import random

    stream = io.BytesIO()
    Image.frombytes("RGBA", (1080, 1440), random.Random(7).randbytes(1080 * 1440 * 4)).save(
        stream, format="PNG"
    )
    raw = stream.getvalue()
    assert len(raw) > 6_000_000
    return raw


@pytest.mark.parametrize("scene", SCENES)
def test_full_resolution_png_opens_in_both_views_and_downloads(browser, tmp_path, scene, large_png):
    data = {
        "label": scene,
        "title": "Large image",
        "body": "Keep original pixels.",
        "tags": [],
        "images": [base64.b64encode(large_png).decode()],
    }
    target = tmp_path / "large.html"
    target.write_text(publisher(scene).render_preview(data))
    page = browser.new_page(accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(target.as_uri())
    page.wait_for_function("document.getElementById('hero').naturalWidth === 1080")
    page.locator("#open-preview").click()
    page.frame_locator("#preview-frame").locator("#hero").wait_for()
    page.wait_for_function(
        "document.getElementById('preview-frame').contentDocument.getElementById('hero').naturalWidth === 1080"
    )
    page.locator("#close-preview").click()
    page.locator("#download-menu summary").click()
    with page.expect_download() as download:
        page.locator("#download-one").click()
    assert Path(download.value.path()).read_bytes() == large_png
    assert errors == []
    page.close()
