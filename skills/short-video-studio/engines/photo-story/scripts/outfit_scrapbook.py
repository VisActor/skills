"""Compile the outfit four-part plan through its HTML scrapbook mechanism."""

import copy
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from build_scrapbook import build
from curated_palettes import resolve_palette
from music_library import bundled_file, require_eligible
from prepare_audio import prepare as prepare_audio
from video_font_resources import configure_fonts, package_fonts

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("title", "quote", "note", "bubble", "caption")


def canonical(text):
    return "".join(str(text).split())


def recipe_from_plan(plan, base, font_config, workspace):
    if (
        plan.get("version") != 2
        or plan.get("presentation", {}).get("primaryMechanism") != "scrapbook"
    ):
        raise ValueError(
            "HTML scrapbook needs a version 2 outfit plan and an explicit scrapbook presentation"
        )
    if plan["presentation"].get("purpose") not in (
        "showcase",
        "tutorial",
        "photo-story",
    ) or not plan["presentation"].get("reason"):
        raise ValueError("author a viewing purpose and presentation reason")
    draft = plan.get("copy", {})
    body = draft.get("body", "")
    sections = {s["id"]: s["text"] for s in draft.get("sections", [])}
    if not body or not sections or len(sections) != len(draft["sections"]):
        raise ValueError(
            "save the complete finalized copy and uniquely identified sections before storyboarding"
        )
    if canonical(body) != canonical("".join(sections.values())):
        raise ValueError("copy.body must preserve all ordered section text")
    visual = plan["global"]["visual"]
    music = plan["global"]["music"]
    voice = plan["global"].get("voice", {})
    mode = voice.get("mode", "narrated")
    if mode not in ("narrated", "music_only", "silent"):
        raise ValueError("invalid explicit voice mode")
    if mode == "narrated":
        preset = voice.get("preset", "low-chat")
        spd = voice.get("speed", 1.0)
        if preset not in ("low-chat", "edge", "host-tts"):
            raise ValueError(
                "supported outfit narration presets are low-chat, edge, or host-tts; do not silently discard voice settings"
            )
        if preset == "low-chat" and spd != 1.0:
            raise ValueError(
                "low-chat preset currently requires speed 1.0; do not silently discard voice settings"
            )
        if not isinstance(spd, (int, float)) or isinstance(spd, bool) or not 0.5 <= spd <= 2.0:
            raise ValueError("voice speed must be between 0.5 and 2.0")
    if mode in ("music_only", "silent") and not voice.get("reason"):
        raise ValueError("no-voice or silent mode needs the actual user choice")
    theme_colors, palette_meta = resolve_palette(visual)
    recipe = {
        "version": 1,
        "title": plan["title"],
        "canvas": plan.get("canvas", {"width": 1080, "height": 1440, "fps": 30}),
        "sound_mode": mode,
        "audio_required": mode != "silent",
        "assets": {},
        "scenes": [],
        "captions": [],
        "audio": [],
        "theme": theme_colors,
        "palette_meta": palette_meta,
        "sfx": music.get("sfx", {"enabled": True}),
        "transitions": music.get("transitions", {"style": "page-turn"}),
    }
    if mode == "silent":
        recipe["silent_reason"] = voice["reason"]
    for asset in plan.get("assets", []):
        if not asset.get("source") or not asset.get("credit"):
            raise ValueError("every source image needs provenance and credit")
        if asset["id"] in recipe["assets"]:
            raise ValueError("duplicate asset id")
        path = (base / asset["src"]).resolve()
        if not path.is_file():
            raise ValueError("missing actual image: " + asset["src"])
        recipe["assets"][asset["id"]] = {
            "kind": "image",
            "path": str(path),
            "source": asset["source"] + " ; " + asset["credit"],
        }
    fonts = configure_fonts(plan, font_config, extra_roles=ROLES)
    if fonts["mode"] != "files":
        raise ValueError(
            "portable HTML scrapbook needs actual environment font files and license statements"
        )
    resolved = package_fonts(fonts, plan, workspace)
    recipe["font_roles"] = {}
    for role in ROLES:
        faces = []
        for i, f in enumerate(resolved["roles"][role]["faces"]):
            aid = "font-" + role + "-" + str(i)
            recipe["assets"][aid] = {
                "kind": "font",
                "path": str(workspace / f["src"]),
                "source": f["source"],
                "license_file": str(workspace / f["license"]),
            }
            faces.append(
                {
                    "asset": aid,
                    "weight": f["weight"],
                    "style": f["style"],
                    "unicodeRange": f.get("unicodeRange", ""),
                }
            )
        recipe["font_roles"][role] = faces
    stages = [{**plan["opening"], "id": "opening", "function": "opening"}] + plan["scenes"]
    elapsed = 0
    spoken = []
    for stage in stages:
        sid = stage["id"]
        d = stage["duration"]
        if not isinstance(d, (int, float)) or isinstance(d, bool) or not math.isfinite(d) or d <= 0:
            raise ValueError("stage duration must be finite and positive")
        if stage.get("design", {}).get("mechanism", "scrapbook") != "scrapbook":
            raise ValueError(
                'HTML scrapbook stages require mechanism:"scrapbook"; use the composition renderer for the other mechanisms'
            )
        if max(stage.get("readingSeconds", 0), stage.get("actionSeconds", 0)) > d:
            raise ValueError("stage duration must contain reading and action holds")
        scene = {
            "id": sid,
            "start": elapsed,
            "end": elapsed + d,
            "role": stage["function"],
            "purpose": stage.get("purpose", ""),
            "background": stage.get("background", "paper"),
            "elements": copy.deepcopy(stage.get("design", {}).get("elements", [])),
        }
        if stage.get("transition"):
            scene["transition"] = stage["transition"]
        recipe["scenes"].append(scene)
        for c in stage.get("captions", []):
            refs = c.get("sourceRefs", [])
            if not refs or any(ref not in sections for ref in refs):
                raise ValueError("caption must bind to finalized copy.sections")
            if canonical(c["text"]) not in canonical("".join(sections[ref] for ref in refs)):
                raise ValueError("caption text differs from its finalized source")
            if not 0 <= c["start"] < c["end"] <= d:
                raise ValueError("caption interval must fit its authored stage")
            recipe["captions"].append(
                {
                    **{k: v for k, v in c.items() if k in ("id", "text", "box", "font_size")},
                    "id": c["id"],
                    "start": elapsed + c["start"],
                    "end": elapsed + c["end"],
                }
            )
            spoken.append(c["text"])
        elapsed += d
    if canonical("".join(spoken)) != canonical(body):
        raise ValueError("actual video captions must preserve the complete finalized copy in order")
    if mode != "silent":
        catalog = json.loads((ROOT / "assets/music/catalog.json").read_text())
        track = next((t for t in catalog["tracks"] if t["id"] == music.get("trackId")), None)
        if track is None:
            raise ValueError("select an actual trackId from the outfit music catalog")
        require_eligible(track)
        path = bundled_file(ROOT, track)
        recipe["assets"]["selected-bgm"] = {
            "kind": "audio",
            "role": "music",
            "path": str(path),
            "source": track["credit"],
        }
        recipe["audio"] = [
            {
                "id": "selected-bgm",
                "asset": "selected-bgm",
                "role": "music",
                "start": 0,
                "end": elapsed,
                "source_start": music.get("offset", 0),
                "gain": 0.18,
            }
        ]
    return recipe, resolved


def prepare_scrapbook(
    plan_path,
    output,
    font_config=None,
    voice_model=None,
    voice_lines=None,
    install=False,
    tts="auto",
):
    if output.exists():
        raise ValueError("output must be a new directory")
    plan = json.loads(plan_path.read_text())
    output.parent.mkdir(parents=True, exist_ok=True)
    if font_config is None and plan.get("font_config"):
        font_config = plan_path.parent / plan["font_config"]
    voice_cfg = plan.get("global", {}).get("voice", {})
    with tempfile.TemporaryDirectory(prefix=".outfit-scrapbook-", dir=output.parent) as t:
        temp = Path(t)
        recipe, fonts = recipe_from_plan(plan, plan_path.parent, font_config, temp)
        source = temp / "recipe.json"
        source.write_text(json.dumps(recipe, ensure_ascii=False, indent=2))
        if recipe["sound_mode"] == "silent":
            ready = source
        else:
            stage = temp / "sound"
            stage.mkdir()
            if voice_lines or recipe["sound_mode"] == "music_only":
                chosen_tts = "none"
            elif tts != "auto":
                chosen_tts = tts
            else:
                chosen_tts = "auto"
            args = SimpleNamespace(
                recipe=source,
                out=stage / "recipe.json",
                tts=chosen_tts,
                voice_lines=voice_lines,
                voice_file=None,
                voice_start=0,
                bgm=None,
                music_only=recipe["sound_mode"] == "music_only",
                profile=None,
                model=voice_model,
                voice_api_url=voice_cfg.get("apiUrl"),
                speed=voice_cfg.get("speed", 1.0),
                no_duck=False,
                voice=None,
                pitch="+0Hz",
                voice_gender=voice_cfg.get("gender", "female"),
                rate=voice_cfg.get("rate"),
                timeout=45,
            )
            prepare_audio(args, stage)
            ready = stage / "recipe.json"
        dest = temp / "project"
        result = build(ready, dest)
        # Keep final words and the four-part authoring plan in the delivered project.
        (dest / "copy.txt").write_text(plan["copy"]["body"] + "\n")
        portable = copy.deepcopy(plan)
        portable["assets"] = [
            {**a, "src": json.loads((dest / "recipe.json").read_text())["assets"][a["id"]]["path"]}
            for a in plan["assets"]
        ]
        final_recipe = json.loads((dest / "recipe.json").read_text())
        portable["font_config"] = "font-config.json"
        portable.setdefault("global", {}).setdefault("visual", {})["palette"] = final_recipe[
            "theme"
        ]
        portable["global"]["visual"]["paletteMeta"] = recipe.get("palette_meta")
        selected_faces = []
        selected_face_keys = set()
        font_report = {
            "mode": "files",
            "roles": {},
            "origin": "portable selected work-environment fonts",
        }
        for role, setting in fonts["roles"].items():
            if role not in ROLES:
                continue
            font_report["roles"][role] = {
                "family": setting["family"],
                "weight": setting["weight"],
                "style": setting["style"],
                "faces": [],
            }
            for i, face in enumerate(setting["faces"]):
                aid = "font-" + role + "-" + str(i)
                a = final_recipe["assets"][aid]
                portable_face = {
                    "family": setting["family"],
                    "weight": face["weight"],
                    "style": face["style"],
                    "file": a["path"],
                    "licenseFile": a["license_file"],
                    "source": face["source"],
                    "unicodeRange": face.get("unicodeRange", ""),
                }
                face_key = (
                    face["sha256"],
                    setting["family"],
                    face["weight"],
                    face["style"],
                    face.get("unicodeRange", ""),
                )
                if face_key not in selected_face_keys:
                    selected_faces.append(portable_face)
                    selected_face_keys.add(face_key)
                font_report["roles"][role]["faces"].append(
                    {"src": a["path"], "license": a["license_file"], "sha256": face["sha256"]}
                )
        roles = {
            role: {"family": v["family"], "weight": v["weight"], "style": v["style"]}
            for role, v in fonts["roles"].items()
        }
        roles["body"] = dict(roles["caption"])
        roles["heading"] = dict(roles["title"])
        roles["numeral"] = dict(roles["bubble"])
        (dest / "font-config.json").write_text(
            json.dumps(
                {"mode": "files", "roles": roles, "faces": selected_faces},
                ensure_ascii=False,
                indent=2,
            )
        )
        (dest / "font-resolution.json").write_text(
            json.dumps(font_report, ensure_ascii=False, indent=2)
        )
        (dest / "authored-plan.json").write_text(json.dumps(portable, ensure_ascii=False, indent=2))
        narration = [t for t in final_recipe["audio"] if t["role"] == "narration"]
        prep_meta = final_recipe.get("audio_preparation", {})
        actual_preset = prep_meta.get("voice") or voice_cfg.get("preset", "low-chat")
        actual_backend = prep_meta.get("voice_provider")
        if narration:
            (dest / "voice-lines.json").write_text(
                json.dumps(
                    {
                        "preset": voice_cfg.get("preset", "low-chat"),
                        "backend": actual_backend,
                        "voice": actual_preset,
                        "speed": voice_cfg.get("speed", 1.0),
                        "lines": [
                            {
                                "id": c["id"],
                                "text": c["text"],
                                "path": final_recipe["assets"][t["asset"]]["path"],
                                **(
                                    {
                                        "raw": final_recipe["assets"]["prepared-raw-" + str(i)][
                                            "path"
                                        ]
                                    }
                                    if "prepared-raw-" + str(i) in final_recipe["assets"]
                                    else {}
                                ),
                            }
                            for i, (c, t) in enumerate(zip(final_recipe["captions"], narration))
                        ],
                        "generation": prep_meta.get("generation"),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        receipt = {
            "renderer": "html-scrapbook",
            "palette": recipe.get("palette_meta"),
            "source_plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
            "copy_sha256": hashlib.sha256(plan["copy"]["body"].encode()).hexdigest(),
            "duration": result["duration"],
            "mode": recipe["sound_mode"],
            "voice": actual_preset if recipe["sound_mode"] == "narrated" else None,
            "voice_provider": actual_backend,
            "speed": voice_cfg.get("speed", 1.0),
        }
        (dest / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
        if install:
            from html_pipeline import install as install_dependencies

            install_dependencies(dest)
        shutil.move(str(dest), str(output))
    print(
        json.dumps(
            {**result, "project": str(output), "renderer": "html-scrapbook"}, ensure_ascii=False
        )
    )
