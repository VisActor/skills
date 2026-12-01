"""Standalone editing keeps both HTML and SVG raster media after relocation."""

import base64
import importlib.util
import json
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

MODULE = (
    Path(__file__).resolve().parents[2] / "skills/self-media-note-maker/references/modules/food"
)


def standalone(root):
    spec = importlib.util.spec_from_file_location("portable_media", MODULE / "scripts/portable.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.standalone(root)


@pytest.mark.parametrize("style", ["photo-recipe", "photo-collage", "illustrated-recipe"])
def test_cropped_photo_decodes_after_moving_single_editable_html(browser, tmp_path, style):
    photo = tmp_path / "photo.png"
    Image.new("RGB", (160, 200), "#8ea77a").save(photo)
    data = {
        "title": "Local recipe",
        "body": "Original copy.",
        "tags": [],
        "sources": [],
        "pages": [
            {
                "type": "overview",
                "title": "Original page",
                "photos": [
                    {
                        "src": "photo.png",
                        "alt": "Synthetic fixture",
                        "source": "Local test",
                        "crop": [0.1, 0.1, 0.8, 0.8],
                    }
                ],
                "points": [{"label": "One", "text": "Original sentence."}],
            }
        ],
    }
    source, output = tmp_path / "input.json", tmp_path / "build"
    source.write_text(json.dumps(data))
    result = subprocess.run(
        [
            sys.executable,
            str(MODULE / "scripts/build.py"),
            "--input",
            str(source),
            "--out",
            str(output),
            "--style",
            style,
            "--new-post",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    moved = tmp_path / "elsewhere"
    moved.mkdir()
    editable = moved / "editable.html"
    editable.write_text(standalone(output))
    assert not (moved / "assets").exists()
    page = browser.new_page()
    failed = []
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.goto(editable.as_uri())
    image = page.frame_locator("iframe").locator("svg image").first
    image.wait_for(state="attached")
    href = image.get_attribute("href")
    assert href.startswith("data:image/png;base64,")
    assert base64.b64decode(href.split(",", 1)[1]) == photo.read_bytes()
    size = image.evaluate(
        "async el=>{const img=new Image();img.src=el.getAttribute('href');await img.decode();return [img.naturalWidth,img.naturalHeight]}"
    )
    assert size == [160, 200] and failed == []
    page.close()


def test_standalone_embeds_href_and_xlink_without_changing_bytes(tmp_path):
    photo = tmp_path / "photo.png"
    Image.new("RGB", (20, 30), "#c48d64").save(photo)
    (tmp_path / "artwork.html").write_text(
        """<img src="photo.png"><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><image href='photo.png'/><image xlink:href="photo.png"/></svg>"""
    )
    found = []

    class Images(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in ("img", "image"):
                found.extend(value for key, value in attrs if key in ("src", "href", "xlink:href"))

    parser = Images()
    parser.feed(standalone(tmp_path))
    assert len(found) == 3
    assert all(base64.b64decode(ref.split(",", 1)[1]) == photo.read_bytes() for ref in found)
