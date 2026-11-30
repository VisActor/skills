import csv
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SCENES = ("outfit", "travel", "food", "emotion")


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    target = tmp_path_factory.mktemp("installed") / "self media notes"
    shutil.copytree(ROOT / "skills/self-media-note-maker", target)
    return target


def run(script, *args, cwd, check=True):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=check,
    )


@pytest.mark.parametrize("scene", SCENES)
def test_scene_routes_stay_inside_copied_installation(installed, tmp_path, scene):
    result = run(installed / "scripts/scene.py", scene, cwd=tmp_path)
    route = json.loads(result.stdout)
    guide = Path(route["instructions"])
    assert guide.is_relative_to(installed) and guide.is_file()
    assert Path(route["cwd"]) == guide.parent
    assert route["scene"] == scene and route["styles"]


@pytest.mark.parametrize("scene", SCENES)
def test_draft_delivery_preserves_multiline_copy_and_on_image_text(installed, tmp_path, scene):
    draft = {
        "title": "保留这句标题",
        "body": "第一段，有逗号。\n第二段：原样交付。",
        "hashtags": ["日常", "图文"],
        "pages": [
            {
                "function": "overview",
                "on_image_text": "这是一整句。\n不要改写。",
                "visual": "第一张",
            },
            {"function": "detail", "on_image_text": "含有逗号，和引号“原句”。", "visual": "第二张"},
        ],
    }
    source = tmp_path / "draft.json"
    source.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "delivered draft"
    script = installed / "references/modules" / scene / "scripts/deliver_draft.py"
    run(script, source, "--out", output, cwd=tmp_path)
    caption = (output / "文案.txt").read_text(encoding="utf-8")
    assert draft["title"] in caption and draft["body"] in caption
    assert "#日常 #图文" in caption
    with (output / "逐页脚本.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))[1:]
    assert [row[0:2] for row in rows] == [["1", "2"], ["2", "2"]]
    assert [row[3] for row in rows] == [page["on_image_text"] for page in draft["pages"]]
    original = {p.name: p.read_bytes() for p in output.iterdir()}
    rerun = run(script, source, "--out", output, cwd=tmp_path, check=False)
    assert rerun.returncode != 0
    assert {p.name: p.read_bytes() for p in output.iterdir()} == original


@pytest.mark.parametrize("style", ("photo-recipe", "photo-collage", "illustrated-recipe"))
def test_food_html_copies_local_media_and_keeps_copy(installed, tmp_path, style):
    # Synthetic geometry is a packaging fixture, not a real dish or production image.
    Image.new("RGB", (120, 160), "#d48a65").save(tmp_path / "fixture.png")
    content = {
        "title": "本地食谱",
        "body": "保留原稿里的这一句。",
        "tags": ["食谱"],
        "sources": ["Synthetic local fixture"],
        "pages": [
            {
                "type": "overview",
                "title": "先看成品",
                "photos": [{"src": "fixture.png", "alt": "Synthetic fixture", "source": "fixture"}],
                "points": [{"label": "一个要点", "text": "保持原句。"}],
            }
        ],
    }
    source = tmp_path / "content.json"
    source.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "food html"
    run(
        installed / "references/modules/food/scripts/build.py",
        "--input",
        source,
        "--out",
        output,
        "--new-post",
        "--style",
        style,
        cwd=tmp_path,
    )
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["style"] == style and manifest["body"] == content["body"]
    page = (output / "page-01.html").read_text()
    assert content["pages"][0]["title"] in page and "保持原句。" in page
    copied = list((output / "assets/photos").iterdir())
    assert len(copied) == 1 and copied[0].read_bytes() == (tmp_path / "fixture.png").read_bytes()
    if style == "illustrated-recipe":
        assert (output / "assets/design/WenKai.woff2").stat().st_size > 0


def test_handwriting_html_builds_offline_with_bundled_font(installed, tmp_path):
    module = installed / "references/modules/emotion"
    source = module / "assets/paper-handwriting/example.json"
    data = json.loads(source.read_text())
    output = tmp_path / "emotion html"
    run(
        module / "scripts/build.py",
        "--data",
        source,
        "--out",
        output,
        "--new-post",
        "--html-only",
        "--offline",
        cwd=tmp_path,
    )
    result = json.loads((output / "content.json").read_text())
    assert result["post"]["body"] == data["post"]["body"]
    rendered = (output / "artwork.html").read_text()
    assert all(html.escape(line) in rendered for line in data["pages"][1]["text"].splitlines())
    assert (output / "assets/LongCang.woff2").read_bytes() == (
        module / "assets/paper-handwriting/LongCang.woff2"
    ).read_bytes()
    assert "base64," in (output / "editable.html").read_text()
