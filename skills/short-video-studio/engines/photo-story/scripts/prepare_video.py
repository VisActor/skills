#!/usr/bin/env python3
"""Package a native outfit video design from one AI-authored plan."""

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from music_library import export_credits
from video_captions import validate_captions, validate_snapshot
from video_font_resources import configure_fonts, package_fonts
from video_policy import package_policy, validate_policy

FUNCTIONS = {"overview", "detail", "compare", "advice", "confirm", "look"}

ROOT = Path(__file__).resolve().parents[1]


def load_asset(value, base):
    p = (base / value).resolve()
    if not p.is_file():
        raise ValueError(f"Asset missing: {value}")
    return p


def validate(plan, base, style=None):
    from PIL import Image
    from street_camera import validate_scenes

    if not plan.get("title") or not isinstance(plan.get("actors"), list) or not plan.get("shots"):
        raise ValueError("title, actors and shots are required")
    if plan.get("fps", 30) not in (24, 25, 30, 60):
        raise ValueError("fps must be 24, 25, 30 or 60")
    lookup, dimensions = {}, {}
    for a in plan["actors"]:
        key = a["id"]
        if not key or key in lookup:
            raise ValueError("Actor IDs must be nonempty and unique")
        lookup[key] = a
        with Image.open(load_asset(a["photo"], base)) as im:
            dimensions[key] = im.size
        if a.get("cutout"):
            with Image.open(load_asset(a["cutout"], base)) as im:
                if im.mode != "RGBA" or im.getchannel("A").getextrema()[0] == 255:
                    raise ValueError(f"{key}: cutout must have a real alpha mask")
                b = a.get("bbox")
                if not b or len(b) != 4 or b[2:] != list(im.size):
                    raise ValueError(f"{key}: bbox is [x,y,width,height], sized to the cutout")
                w, h = dimensions[key]
                if min(b) < 0 or b[0] + b[2] > w or b[1] + b[3] > h:
                    raise ValueError(f"{key}: bbox outside original photo")
        else:
            raise ValueError(f"{key}: both designs require a verified transparent cutout")
    for actor in plan["actors"]:
        w, h = dimensions[actor["id"]]
        for item in actor.get("pieces", []):
            x, y, cw, ch = item["rect"]
            b = actor["bbox"]
            if (
                cw <= 0
                or ch <= 0
                or x < b[0]
                or y < b[1]
                or x + cw > b[0] + b[2]
                or y + ch > b[1] + b[3]
            ):
                raise ValueError("Item crop must stay inside its matched cutout bounds")
    seen, previous = set(), set()
    for index, s in enumerate(plan["shots"]):
        key, fn = s["id"], s["function"]
        if key in seen:
            raise ValueError(f"Duplicate shot ID: {key}")
        seen.add(key)
        if fn not in FUNCTIONS:
            raise ValueError(
                f"Unsupported function {fn}; implement it explicitly rather than relabeling a template"
            )
        duration, transition = s["duration"], s.get("transition", 1.5) if index else 0
        if not isinstance(duration, (float, int)) or not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"{key}: duration must be finite and positive")
        if not 0 <= transition < duration:
            raise ValueError(f"{key}: transition must fit inside the shot")
        if not math.isfinite(transition):
            raise ValueError(f"{key}: transition must be finite")
        if not s.get("title"):
            raise ValueError(f"{key}: title required")
        ids = s.get("actorIds", [])
        carry = s.get("carry", [])
        if len(set(ids)) != len(ids) or not set(ids + carry) <= set(lookup):
            raise ValueError(f"{key}: unknown or duplicate actor ID")
        if not set(carry) <= previous:
            raise ValueError(f"{key}: carry must come from the previous stage")
        counts = {
            "overview": (1, 4),
            "detail": (1, 1),
            "look": (1, 1),
            "compare": (2, 2),
            "advice": (1, 4),
            "confirm": (1, 1),
            "sequence": (1, 3),
            "text": (0, 1),
        }
        lo, hi = counts[fn]
        if not lo <= len(ids) <= hi:
            raise ValueError(f"{key}: {fn} supports {lo}–{hi} subjects; split the shot")
        if s.get("selected") and s["selected"] not in ids:
            raise ValueError(f"{key}: selected actor must be in this shot")
        if fn in ("advice", "compare", "sequence") and len(s.get("items", [])) != len(ids):
            raise ValueError(f"{key}: each visible subject needs a corresponding item")
        if fn == "detail":
            if not 1 <= len(s.get("details", [])) <= 2:
                raise ValueError(f"{key}: detail needs 1–2 explicit original-photo crops")
            w, h = dimensions[ids[0]]
            for d in s["details"]:
                x, y, cw, ch = d["rect"]
                if x < 0 or y < 0 or cw <= 0 or ch <= 0 or x + cw > w or y + ch > h:
                    raise ValueError(f"{key}: detail crop outside original photo")
            if duration - transition < 2.2:
                raise ValueError(f"{key}: detail needs time to expand and read")
        if "selectAt" in s and not 0 <= s["selectAt"] < duration - transition:
            raise ValueError(f"{key}: selection outside hold time")
        if s.get("button") and not 0 <= s["button"]["at"] < duration - transition:
            raise ValueError(f"{key}: button outside hold time")
        if s.get("zoom"):
            z = s["zoom"]
            if fn != "compare" or not 0 <= z["at"] < z["until"] < duration - transition - 0.35:
                raise ValueError(f"{key}: invalid comparison zoom range")
            if set(z["focus"]) != set(ids):
                raise ValueError(f"{key}: both comparison subjects need their own focus")
            for actor_id, point in z["focus"].items():
                w, h = dimensions[actor_id]
                if len(point) != 2 or not 0 <= point[0] <= w or not 0 <= point[1] <= h:
                    raise ValueError(f"{key}: focus outside {actor_id} photo")
        cycle = s.get("displayCycle", [])
        if cycle and fn != "overview":
            raise ValueError("Display cycle belongs to overview")
        times = [v["at"] for v in cycle]
        if (
            any(not math.isfinite(v) or v < 0 or v >= duration for v in times)
            or times != sorted(set(times))
            or any(v["actor"] not in ids for v in cycle)
        ):
            raise ValueError("Display cycle needs ordered in-shot times and bound actors")
        previous = set(ids + carry)
    for track in plan.get("audio", []):
        load_asset(track["src"], base)
        if track.get("start", 0) < 0 or not 0 <= track.get("volume", 0.15) <= 1:
            raise ValueError("Audio start or volume invalid")
    if style == "snapshot-paper":
        validate_snapshot(plan, base)
    elif plan.get("scenes"):
        validate_scenes(plan, base)
    validate_captions(plan)


STYLES = {"fashion-collage", "snapshot-paper"}


def prepare(
    plan_path,
    output,
    style,
    legacy_reexport=False,
    font_config=None,
    voice_model=None,
    voice_lines=None,
    install=False,
    tts="auto",
):
    primary_mech = (
        json.loads(plan_path.read_text()).get("presentation", {}).get("primaryMechanism")
        if style == "composition"
        else None
    )
    if style == "composition" and primary_mech == "scrapbook":
        from outfit_scrapbook import prepare_scrapbook

        return prepare_scrapbook(
            plan_path, output, font_config, voice_model, voice_lines, install, tts=tts
        )
    if style == "composition" and primary_mech == "ins-blogger":
        from outfit_ins_blogger import prepare_ins_blogger

        return prepare_ins_blogger(
            plan_path, output, font_config, voice_model, voice_lines, install, tts=tts
        )
    if style == "composition" and primary_mech == "color-formula":
        from outfit_color_formula import prepare_color_formula

        return prepare_color_formula(
            plan_path, output, font_config, voice_model, voice_lines, install, tts=tts
        )
    if style == "composition":
        from video_structure import prepare_structure

        return prepare_structure(
            plan_path,
            output,
            font_config,
            legacy=legacy_reexport,
            voice_model=voice_model,
            voice_lines=voice_lines,
            tts=tts,
        )
    from street_camera import package_camera

    if style not in STYLES:
        raise ValueError("Unknown outfit design")
    raw = plan_path.read_bytes()
    original = json.loads(raw)
    base = plan_path.parent
    validate(original, base, style)
    if not legacy_reexport:
        validate_policy(original, base, style, STYLES, "outfit")
    fonts = configure_fonts(original, font_config)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output must be empty")
    output.mkdir(parents=True, exist_ok=True)
    (output / "assets").mkdir()
    (output / "authored-plan.json").write_bytes(raw)
    movie = json.loads(raw)
    movie["fontConfig"] = package_fonts(fonts, original, output)
    movie.update(
        style=style,
        designMode="legacy" if legacy_reexport else "authored",
        width=1080,
        height=1920,
        fps=30,
        duration=sum(s["duration"] for s in movie["shots"]),
    )
    files = {}

    def copy(value):
        source = load_asset(value, base)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        target = "assets/" + digest[:20] + source.suffix.lower()
        shutil.copy2(source, output / target)
        files[target] = digest
        return target

    for a in movie["actors"]:
        for key in ("photo", "cutout"):
            a[key] = copy(a[key])
    if style == "snapshot-paper":
        movie.setdefault("camera", {}).setdefault("sceneId", movie["scenes"][0]["id"])
        package_camera(movie, base, output, copy)
        movie["fontConfig"]["sample"] += "0123456789:.×HDR照片视频人像"
    elif movie.get("scenes"):
        for scene in movie["scenes"]:
            scene["src"] = copy(scene["src"])
    for track in movie.get("audio", []):
        track["src"] = copy(track["src"])
    if not legacy_reexport:
        package_policy(movie, base, output, copy)
    template = ROOT / "assets/video"
    runtime = (
        "snapshot-paper.js"
        if style == "snapshot-paper"
        else ("runtime.js" if legacy_reexport else "photo-first.js")
    )
    shutil.copy2(template / runtime, output / "runtime.js")
    shutil.copy2(template / "player.html", output / "index.html")
    shutil.copy2(template / "appearance.js", output / "appearance.js")
    shutil.copy2(template / "interface-kit.js", output / "interface-kit.js")
    shutil.copy2(template / "video-fonts.js", output / "video-fonts.js")
    shutil.copy2(template / "captions.js", output / "captions.js")
    (output / "movie.json").write_text(json.dumps(movie, ensure_ascii=False, indent=2))
    (output / "movie.js").write_text(
        "window.OUTFIT_MOVIE=" + json.dumps(movie, ensure_ascii=False).replace("<", "\\u003c") + ";"
    )
    for name in ("encode_video.py", "export_video_frames.mjs"):
        shutil.copy2(ROOT / "scripts" / name, output / name)
    export_credits(movie, output)
    receipt = dict(
        style=style,
        designMode=movie["designMode"],
        selection=movie.get("selection"),
        visual=movie.get("visual"),
        pace=movie.get("pace"),
        soundtrack=movie.get("soundtrack"),
        seconds=movie["duration"],
        frames=math.ceil(movie["duration"] * 30 - 1e-7),
        content_sha256=hashlib.sha256(raw).hexdigest(),
        asset_sha256=files,
    )
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    (output / "README.txt").write_text(
        "Serve over HTTP. Before encoding, index.html is a visual preview. After encoding, index.html plays the actual MP4 and editor.html remains the silent visual editor. window.ready and window.renderFrame(seconds) support deterministic frame export through an existing managed Page with export_video_frames.mjs. Then run encode_video.py with ffmpeg and ffprobe on PATH. Actual MP4 includes the audio described in movie.json; canvas preview is silent. authored-plan.json preserves the input bytes; receipt.json records content/media hashes. No browser is launched by these helpers.\n"
    )
    shutil.copy2(output / "index.html", output / "editor.html")
    shutil.copy2(ROOT / "scripts/video_policy.py", output / "video_policy.py")
    shutil.copy2(ROOT / "scripts/synthesize_bgm.py", output / "synthesize_bgm.py")
    shutil.copy2(ROOT / "scripts/inspect_video_fonts.mjs", output / "inspect_video_fonts.mjs")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--style", choices=sorted(STYLES | {"composition"}), default="composition")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--legacy-reexport", action="store_true", help="Only reproduce a previously frozen plan"
    )
    ap.add_argument(
        "--font-config",
        type=Path,
        help="Work-environment font configuration; or SHORT_VIDEO_FONT_CONFIG",
    )
    ap.add_argument(
        "--voice-model",
        type=Path,
        help="Optional cached Qwen Base model for Apple Silicon narration",
    )
    ap.add_argument("--voice-lines", type=Path, help="Approved finalized per-line recordings")
    ap.add_argument(
        "--tts",
        choices=("auto", "edge", "qwen-mlx", "remote"),
        default="auto",
        help="Narration backend: auto (free edge-tts official 2-voice system: female AvaMultilingualNeural +10% / male YunxiNeural +8%), edge, qwen-mlx, or remote",
    )
    ap.add_argument(
        "--install", action="store_true", help="Install pinned HTML renderer dependencies"
    )
    a = ap.parse_args()
    try:
        prepare(
            a.plan.resolve(),
            a.out.resolve(),
            a.style,
            a.legacy_reexport,
            a.font_config,
            a.voice_model,
            a.voice_lines,
            a.install,
            a.tts,
        )
    except (ValueError, KeyError) as e:
        ap.exit(2, str(e) + "\n")
