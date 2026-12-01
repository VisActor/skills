"""Copied-installation regressions for actionable failures and confirmed-output safety."""

import builtins
import copy
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    target = tmp_path_factory.mktemp("guarded install") / "notes"
    shutil.copytree(ROOT / "skills/self-media-note-maker", target)
    return target


def run(installed, script, *args, cwd):
    return subprocess.run(
        [sys.executable, str(installed / script), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def load(installed, relative):
    path = installed / relative
    spec = importlib.util.spec_from_file_location("guarded_helper", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "style", ["photo-recipe", "photo-collage", "illustrated-recipe", "cream-soft"]
)
@pytest.mark.parametrize("value", [None, [], "invalid", 1, True])
def test_bad_food_roots_fail_without_traceback(installed, tmp_path, style, value):
    source, output = tmp_path / "input.json", tmp_path / "artwork"
    source.write_text(json.dumps(value))
    result = run(
        installed,
        "references/modules/food/scripts/build.py",
        "--input",
        source,
        "--out",
        output,
        "--style",
        style,
        cwd=tmp_path,
    )
    assert result.returncode and "JSON root" in result.stderr
    assert "Traceback" not in result.stderr and not output.exists()


def test_missing_pillow_requires_recovery_without_guessed_layout(installed, tmp_path):
    module = load(installed, "references/modules/emotion/scripts/backgrounds.py")
    image = tmp_path / "paper.png"
    Image.new("RGB", (100, 140), "#eeeecc").save(image)
    original_import = builtins.__import__

    def no_pillow(name, *args, **kwargs):
        if name == "PIL" or name.startswith("PIL."):
            raise ImportError("controlled missing dependency")
        return original_import(name, *args, **kwargs)

    page = {"type": "excerpt", "text": "Take your time."}
    original = copy.deepcopy(page)
    with patch("builtins.__import__", no_pillow):
        with pytest.raises(ValueError, match="Pillow") as failure:
            module.composition(page, image)
        assert "position" in str(failure.value) and "ink" in str(failure.value)
        assert page == original
        page.update(position="center", ink="dark")
        module.composition(page, image)
    assert page["background_analysis"]["status"] == "manual"
    automatic = copy.deepcopy(original)
    module.composition(automatic, image)
    assert automatic["background_analysis"]["status"] == "analyzed"


def test_atomic_output_preserves_concurrent_writer(installed, tmp_path):
    writer = load(installed, "scripts/file_output.py")
    output = tmp_path / "confirmed.txt"
    real_link = writer.os.link

    def compete(staged, target):
        Path(target).write_bytes(b"confirmed concurrent output")
        real_link(staged, target)

    with patch.object(writer.os, "link", compete):
        with pytest.raises(ValueError, match="new filename"):
            writer.write_new(output, "replacement")
    assert output.read_bytes() == b"confirmed concurrent output"
    assert list(tmp_path.iterdir()) == [output]


def test_map_cli_rejects_shapes_and_preserves_success(installed, tmp_path):
    source, output = tmp_path / "map.json", tmp_path / "map.svg"
    valid = {
        "source": {
            "name": "Local fixture",
            "url": "https://example.org/map",
            "attribution": "Synthetic test geometry",
            "retrieved": "test",
        },
        "bbox": [0, 0, 2, 2],
        "stops": [{"id": "a", "label": "A", "source": "fixture", "coordinates": [1, 1]}],
        "features": [
            {
                "properties": {"kind": "road"},
                "geometry": {"type": "LineString", "coordinates": [[0, 0], [2, 2]]},
            }
        ],
    }
    source.write_text(json.dumps(valid))
    script = "references/modules/travel/scripts/geo_map.py"
    result = run(installed, script, "--input", source, "--output", output, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    original = output.read_bytes()
    repeated = run(installed, script, "--input", source, "--output", output, cwd=tmp_path)
    assert repeated.returncode and "already exists" in repeated.stderr
    assert "new --output filename" in repeated.stderr
    assert output.read_bytes() == original
    for index, invalid in enumerate(
        [None, [], dict(valid, source=None), dict(valid, stops=[None])]
    ):
        source.write_text(json.dumps(invalid))
        target = tmp_path / f"invalid-{index}.svg"
        result = run(installed, script, "--input", source, "--output", target, cwd=tmp_path)
        assert result.returncode and "Traceback" not in result.stderr and not target.exists()


def test_bound_storyboard_preserves_text_and_existing_output(installed, tmp_path):
    source, assets, output = [
        tmp_path / name for name in ("script.json", "assets.json", "bound.json")
    ]
    draft = {
        "pages": [
            {
                "role": "breakdown",
                "title": "Collar",
                "line": "Original line.",
                "hero_query": "full",
                "items": [{"label": "Collar", "text": "Leave room.", "image_query": "collar"}],
            }
        ]
    }
    source.write_text(json.dumps(draft))
    assets.write_text(
        json.dumps({"full": "person", "collar": {"image": "person", "crop": [0.2, 0.1, 0.3, 0.2]}})
    )
    args = ["--script", source, "--assets", assets, "--output", output]
    script = "references/modules/outfit/scripts/bind_storyboard.py"
    result = run(installed, script, *args, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    result_page = json.loads(output.read_text())["pages"][0]
    assert (
        result_page["dek"] == "Original line." and result_page["items"][0]["text"] == "Leave room."
    )
    original = output.read_bytes()
    result = run(installed, script, *args, cwd=tmp_path)
    assert result.returncode and output.read_bytes() == original


def meal_plan():
    return {
        "title": "Original post",
        "body": "Confirmed original body.",
        "tags": [],
        "sources": [],
        "pages": [
            {
                "type": "meal-plan",
                "title": "Original page",
                "servings": "1 person",
                "columns": ["Lunch"],
                "rows": [{"day": "Monday", "meals": ["Rice and eggs"]}],
                "shopping": "Buy what is needed.",
            }
        ],
    }


def file_bytes(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "style", ["photo-recipe", "photo-collage", "illustrated-recipe", "cream-soft"]
)
def test_rebuilding_food_refuses_to_change_confirmed_output(installed, tmp_path, style):
    source, output = tmp_path / "input.json", tmp_path / "confirmed"
    output.mkdir()  # An explicitly created empty folder remains supported.
    draft = meal_plan()
    source.write_text(json.dumps(draft))
    args = ["--input", source, "--out", output, "--style", style, "--new-post"]
    first = run(installed, "references/modules/food/scripts/build.py", *args, cwd=tmp_path)
    assert first.returncode == 0, first.stderr
    original = file_bytes(output)
    draft["title"] = "Replacement post"
    draft["pages"][0]["title"] = "Replacement page"
    source.write_text(json.dumps(draft))
    second = run(installed, "references/modules/food/scripts/build.py", *args, cwd=tmp_path)
    assert second.returncode and "new --out directory" in second.stderr
    assert "Traceback" not in second.stderr and file_bytes(output) == original


def test_direct_cream_cli_checks_output_before_copying_design(installed, tmp_path):
    source, output = tmp_path / "input.json", tmp_path / "confirmed"
    source.write_text(json.dumps(meal_plan()))
    (output / "assets/design").mkdir(parents=True)
    (output / "assets/design/style.css").write_text("confirmed original CSS")
    original = file_bytes(output)
    result = run(
        installed,
        "references/modules/food/scripts/build_cream_soft.py",
        "--input",
        source,
        "--out",
        output,
        cwd=tmp_path,
    )
    assert result.returncode and "new --out directory" in result.stderr
    assert file_bytes(output) == original
