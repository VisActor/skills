#!/usr/bin/env python3
# ruff: noqa: E402
"""Compile a photo-explainer recipe to editable, seekable HyperFrames HTML."""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from audio_contract import check_tracks
from check_project import inspect
from curated_palettes import resolve_palette
from scrapbook_packaging import (
    markup as text_markup,
)
from scrapbook_packaging import (
    prepare as prepare_packaging,
)
from scrapbook_packaging import (
    transition_nodes,
    transition_plan,
    typography,
)

_STUDIO_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "templates/scrapbook"
COLORS = {
    "paper": "#F9EDE5",
    "pink": "#ECC9D1",
    "green": "#9AA77A",
    "highlight": "#EFF39B",
    "ink": "#24281E",
    "caption-bg": "#FFF6D9",
}


def num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"expected a finite number, got {value!r}")
    return value


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", value):
        raise ValueError(f"use an ASCII identifier starting with a letter: {value!r}")
    return value


def js(value):
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("text must be a nonempty string")
    return html.escape(value).replace("\n", "<br>")


def template(name, values):
    content = (PROFILE / name).read_text(encoding="utf-8")
    return re.sub(r"__[A-Z_]+__", lambda match: str(values[match.group(0)]), content)


def box_style(box):
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("box must be [x,y,width,height] in output pixels")
    x, y, w, h = [num(n) for n in box]
    if w <= 0 or h <= 0:
        raise ValueError("box width and height must be positive")
    return f"position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px"


def compile_to(recipe, base, dest):
    if not isinstance(recipe, dict):
        raise ValueError("recipe must be an object")
    if recipe.get("version") != 1:
        raise ValueError("recipe version must be 1")
    recipe = prepare_packaging(recipe)
    required_audio = check_tracks(recipe)
    canvas = recipe.get("canvas", {"width": 1080, "height": 1440, "fps": 30})
    w, h, fps = (num(canvas[k]) for k in ("width", "height", "fps"))
    if not all(isinstance(v, int) and v > 0 for v in (w, h)) or fps <= 0:
        raise ValueError("positive integer canvas dimensions and positive fps required")
    scenes = recipe.get("scenes", [])
    if not scenes:
        raise ValueError("at least one scene is required")
    total = num(scenes[-1]["end"])
    manifest = {
        "version": 1,
        "status": "production",
        "title": recipe.get("title", "图文讲解"),
        "canvas": canvas,
        "duration": total,
        "audio_required": recipe.get("audio_required", True),
        "assets": [],
        "scenes": [],
        "events": [],
        "markers": recipe.get("markers", []),
    }
    manifest.update(
        sound_mode=recipe.get("sound_mode", "narrated"), audio_requirements=required_audio
    )
    if "silent_reason" in recipe:
        manifest["silent_reason"] = recipe["silent_reason"]
    seed = ROOT / "templates/html-project"
    for name in ("package.json", "package-lock.json", "hyperframes.json"):
        shutil.copyfile(seed / name, dest / name)
    for name in ("assets", "compositions"):
        (dest / name).mkdir()
    (dest / "assets/fonts").mkdir()
    shutil.copyfile(PROFILE / "theme.css", dest / "theme.css")
    asset_map = {}
    audio_durations = {}
    for aid, info in recipe.get("assets", {}).items():
        ident(aid)
        src = (base / info["path"]).resolve()
        if not src.is_file() or src.stat().st_size == 0:
            raise ValueError(f"missing or empty input asset {aid}: {src}")
        target = f"assets/{aid}{src.suffix.lower()}"
        shutil.copyfile(src, dest / target)
        row = {
            "id": aid,
            "kind": info["kind"],
            "role": info.get("role", "evidence"),
            "path": target,
        }
        if info["kind"] == "font":
            if not info.get("license_file"):
                raise ValueError("environment font requires license_file: " + aid)
            license_path = (base / info["license_file"]).resolve()
            copied_license = f"assets/{aid}.license.txt"
            shutil.copyfile(license_path, dest / copied_license)
            row["license_file"] = copied_license
        if info.get("source"):
            row["source"] = info["source"]
        manifest["assets"].append(row)
        asset_map[aid] = row
        if row["kind"] == "audio" and shutil.which("ffprobe"):
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "json",
                    str(src),
                ],
                check=True,
                text=True,
                capture_output=True,
                timeout=30,
            )
            audio_durations[aid] = float(json.loads(probe.stdout)["format"]["duration"])
    raw_theme = recipe.get("theme")
    if isinstance(raw_theme, dict) and raw_theme:
        colors = dict(COLORS)
        for key, value in raw_theme.items():
            if (
                key not in colors
                or not isinstance(value, str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)
            ):
                raise ValueError(
                    f"unsupported theme color {key}: use a documented role and six-digit hex"
                )
            colors[key] = value
    else:
        colors, palette_meta = resolve_palette({"palette": raw_theme})
        recipe["theme"] = colors
        recipe.setdefault("palette_meta", palette_meta)
    css = (
        "#root{"
        + ";".join(f"--{k}:{v}" for k, v in colors.items())
        + "}"
        + (PROFILE / "theme.css").read_text(encoding="utf-8")
        + typography(recipe, asset_map)
    )

    def media(aid):
        if aid not in asset_map or asset_map[aid]["kind"] != "image":
            raise ValueError(f"visual element needs an image asset: {aid}")
        return html.escape(asset_map[aid]["path"], quote=True)

    def write_scene(sid, nodes, motion, local_css=css):
        page = template(
            "scene.html",
            {
                "__CSS__": local_css,
                "__SCENE_ID__": sid,
                "__WIDTH__": w,
                "__HEIGHT__": h,
                "__ELEMENTS__": "".join(nodes),
                "__TWEENS__": "".join(motion),
                "__SCENE_ID_JSON__": js(sid),
            },
        )
        (dest / "compositions" / f"{sid}.html").write_text(page, encoding="utf-8")

    svg_defs = (
        '<svg width="0" height="0" style="position:absolute;pointer-events:none" aria-hidden="true">'
        '<defs><filter id="scrapbook-torn-outline" x="-18%" y="-18%" width="136%" height="136%" color-interpolation-filters="sRGB">'
        '<feMorphology in="SourceAlpha" operator="dilate" radius="14" result="dilated"/>'
        '<feTurbulence type="fractalNoise" baseFrequency="0.045" numOctaves="3" seed="7" result="noise"/>'
        '<feDisplacementMap in="dilated" in2="noise" scale="18" xChannelSelector="R" yChannelSelector="G" result="torn"/>'
        '<feFlood flood-color="#FFFDF7" result="paperColor"/>'
        '<feComposite in="paperColor" in2="torn" operator="in" result="paperEdge"/>'
        '<feDropShadow in="paperEdge" dx="6" dy="10" stdDeviation="8" flood-color="#24281E" flood-opacity="0.28" result="shadowedEdge"/>'
        '<feMerge><feMergeNode in="shadowedEdge"/><feMergeNode in="SourceGraphic"/></feMerge>'
        "</filter></defs></svg>"
    )
    hosts = []
    scene_snapshots = {}
    reserved = {"main", "captions", "transitions"}
    for scene in scenes:
        sid = ident(scene["id"])
        if sid in reserved:
            raise ValueError(f"reserved or duplicate scene ID: {sid}")
        reserved.add(sid)
        start, end = num(scene["start"]), num(scene["end"])
        duration = end - start
        manifest["scenes"].append(
            {k: scene[k] for k in ("id", "start", "end", "role", "purpose") if k in scene}
        )
        bg_html = (
            '<div class="bg'
            + (" stripes" if scene.get("background") == "stripes" else "")
            + '"></div>'
        )
        nodes = [svg_defs, bg_html]
        start_snap = [bg_html]
        end_snap = [bg_html]
        thumb_src = ""
        motion = []
        for element in scene.get("elements", []):
            eid = sid + "-" + ident(element["id"])
            child = eid + "-inner"
            a, b = num(element.get("start", 0)), num(element.get("end", duration))
            if not 0 <= a < b <= duration:
                raise ValueError(f"{eid}: element interval must fit its scene")
            kind = element["type"]
            if element.get("motion") == "typewriter" and kind != "text":
                raise ValueError("typewriter is only supported on text elements")
            record = {
                "id": eid,
                "type": "text" if kind == "text" else "image",
                "start": start + a,
                "end": start + b,
                "scene_ids": [sid],
                "design": element.get("motion", "rise"),
            }
            if kind == "text":
                markup, reveal_motion = text_markup(element, eid, a, b)
                snap_markup, _ = text_markup({**element, "motion": "none"}, eid + "-snap", 0, 1)
                motion.append(reveal_motion)
                record["text"] = element["text"]
            elif kind in ("photo", "cutout", "detail"):
                aid = element["asset"]
                src = media(aid)
                if not thumb_src:
                    thumb_src = asset_map[aid]["path"]
                record["asset_id"] = aid
                if kind == "photo":
                    frame = element.get("frame", "paper")
                    if frame not in ("paper", "full", "sticker", "polaroid"):
                        raise ValueError(f"{eid}: unsupported photo frame: {frame}")
                    fit = element.get("fit", "cover" if frame in ("full", "sticker") else "contain")
                    if fit not in ("contain", "cover"):
                        raise ValueError(f"{eid}: unsupported photo fit: {fit}")
                    pos = str(element.get("object_position", "center center"))
                    if any(ch in pos for ch in ';{}<>"'):
                        raise ValueError(f"{eid}: invalid object_position")
                    frame_cls = "paper" if frame == "paper" else f"frame-{frame}"
                    img_cls = "photo photo-cover" if fit == "cover" else "photo"
                    img_style = (
                        f' style="object-position:{html.escape(pos, quote=True)}"'
                        if pos != "center center"
                        else ""
                    )
                    markup = f'<div class="{frame_cls}"><img class="{img_cls}" src="{src}"{img_style}></div>'
                elif kind == "cutout":
                    outline = element.get("outline", "none")
                    if outline not in ("none", "torn-paper", "sticker"):
                        raise ValueError(f"{eid}: unsupported cutout outline: {outline}")
                    cut_cls = (
                        "cutout"
                        if outline == "none"
                        else (
                            "cutout cutout-torn"
                            if outline == "torn-paper"
                            else "cutout cutout-sticker"
                        )
                    )
                    markup = f'<img class="{cut_cls}" src="{src}">'
                else:
                    c = element["crop"]
                    if num(c["width"]) <= 0 or num(c["height"]) <= 0:
                        raise ValueError(f"{eid}: detail crop width/height must be positive")
                    frame = element.get("frame", "paper")
                    if frame not in ("paper", "full", "sticker"):
                        raise ValueError(f"{eid}: unsupported detail frame: {frame}")
                    frame_cls = "paper" if frame == "paper" else f"frame-{frame}"
                    position = ";".join(
                        f"{k}:{num(c[k])}px" for k in ("width", "height", "left", "top")
                    )
                    markup = f'<div class="{frame_cls}" style="overflow:hidden" data-layout-allow-overflow><img data-layout-allow-overflow src="{src}" style="position:absolute;max-width:none;{position}"></div>'
                snap_markup = markup
            else:
                raise ValueError(f"unsupported visual element: {kind}")
            z = num(element.get("z", 5 if kind == "text" else 3))
            if int(z) != z:
                raise ValueError(f"{eid}: z must be an integer layer index")
            z = int(z)
            hold = (
                ' data-hold="' + html.escape(str(element["holdReason"]), quote=True) + '"'
                if element.get("holdReason")
                else ""
            )
            nodes.append(
                f'<div id="{eid}" class="clip"{hold} data-start="{a}" data-duration="{b - a}" data-layout-allow-overlap style="{box_style(element["box"])};z-index:{z}"><div id="{child}" style="width:100%;height:100%">{markup}</div></div>'
            )
            move, rotation = element.get("motion", "rise"), num(element.get("rotation", 0))
            snap_node = f'<div data-layout-ignore style="{box_style(element["box"])};z-index:{z};transform:rotate({rotation}deg)">{snap_markup}</div>'
            if a <= 0.05:
                start_snap.append(snap_node)
            if b >= duration - 0.30:
                end_snap.append(snap_node)
            target = js("#" + child)
            # Frame-0 rule: opening scene text/photo anchors start visible at t=0.00s (no blank first frame!)
            is_frame0_anchor = start <= 0.05 and a <= 0.05 and kind in ("text", "photo")
            if move in ("none", "typewriter") or is_frame0_anchor:
                motion.append(
                    f"tl.fromTo({target},{{scale:0.97,rotation:{rotation},opacity:1}},{{scale:1,rotation:{rotation},opacity:1,duration:0.20,ease:'power2.out'}},{a});"
                )
            elif move == "snap":
                motion.append(
                    f"tl.fromTo({target},{{scale:0.9,y:16,rotation:{rotation - 3},opacity:0}},{{scale:1,y:0,rotation:{rotation},opacity:1,duration:0.18,ease:'back.out(1.6)'}},{a});"
                )
            else:
                if move not in ("rise", "left", "right", "pop", "stamp", "paper"):
                    raise ValueError(f"unsupported entry motion: {move}")
                dx, dy = {
                    "rise": (0, 55),
                    "left": (-90, 0),
                    "right": (90, 0),
                    "pop": (0, 15),
                    "stamp": (0, -12),
                    "paper": (80, 35),
                }[move]
                scale = 0.84 if move in ("pop", "stamp") else 1
                motion.append(
                    f"tl.fromTo({target},{{x:{dx},y:{dy},scale:{scale},rotation:{rotation - 2},opacity:0}},{{x:0,y:0,scale:1,rotation:{rotation},opacity:1,duration:0.32,ease:'power3.out'}},{a});"
                )
            if b < duration - 0.1:
                motion.append(
                    f"tl.to({target},{{opacity:0,y:-18,duration:0.17}},{max(a, b - 0.18)});"
                )
            manifest["events"].append(record)
        scene_snapshots[sid] = {
            "start_html": "".join(start_snap),
            "end_html": "".join(end_snap),
            "thumb_src": thumb_src,
        }
        write_scene(sid, nodes, motion)
        hosts.append(
            f'<div id="{sid}" class="clip" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" data-start="{start}" data-duration="{duration}" data-width="{w}" data-height="{h}" data-track-index="1" data-track-kind="graphics"></div>'
        )

    caption_nodes = []
    for i, c in enumerate(recipe.get("captions", [])):
        eid = "caption-" + ident(c.get("id", "line" + str(i)))
        a, b = num(c["start"]), num(c["end"])
        box = c.get("box", [w * 0.08, h * 0.75, w * 0.84, 110])
        size = num(c.get("font_size", 42))
        placement = box_style(box).replace(";height:", ";min-height:")
        caption_nodes.append(
            f'<div id="{eid}" class="clip" data-start="{a}" data-duration="{b - a}" style="{placement}" data-layout-allow-overlap><div class="caption-wrap"><div class="caption" style="font-size:{size}px">{text(c["text"])}</div></div></div>'
        )
        manifest["events"].append(
            {"id": eid, "type": "text", "start": a, "end": b, "text": c["text"]}
        )
    if caption_nodes:
        write_scene("captions", caption_nodes, [])
        hosts.append(
            f'<div id="captions" class="clip" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{total}" data-width="{w}" data-height="{h}" data-track-index="8" data-track-kind="captions" style="z-index:8"></div>'
        )

    # Reusable short-video Like / Save / Follow CTA outro template in final ~2.4s (sits cleanly below y=0.75h captions)
    cta_html = render_cta_bar_html(
        recipe, default_prompt="点赞收藏，干货随时翻看", floating=True, compact=True, bottom_px=34
    )
    if cta_html and total >= 4.0:
        cta_dur = min(2.6, max(1.8, total * 0.14))
        cta_start = round(max(0.0, total - cta_dur), 3)
        write_scene(
            "cta-outro", [cta_html], [render_cta_gsap_js("0")], css + "\n" + SHORTVIDEO_FX_CSS
        )
        hosts.append(
            f'<div id="cta-outro" class="clip" data-composition-id="cta-outro" data-composition-src="compositions/cta-outro.html" data-start="{cta_start}" data-duration="{round(cta_dur, 3)}" data-width="{w}" data-height="{h}" data-track-index="9" data-track-kind="graphics" style="z-index:9"></div>'
        )

    plan = transition_plan(recipe)
    if plan:
        nodes, motion, events, transition_css = transition_nodes(
            plan, w, h, colors, scene_snapshots
        )
        manifest["events"].extend(events)
        write_scene("transitions", [svg_defs] + nodes, motion, css + transition_css)
        hosts.append(
            f'<div id="transitions" class="clip" data-composition-id="transitions" data-composition-src="compositions/transitions.html" data-start="0" data-duration="{total}" data-width="{w}" data-height="{h}" data-track-index="7" data-track-kind="graphics" style="z-index:7"></div>'
        )

    audio_nodes = []
    for i, audio in enumerate(recipe.get("audio", [])):
        aid, eid = audio["asset"], "audio-" + ident(audio["id"])
        if aid not in asset_map or asset_map[aid]["kind"] != "audio":
            raise ValueError(f"audio track needs an audio asset: {aid}")
        role = audio["role"]
        if role not in ("music", "narration", "sfx"):
            raise ValueError(f"unsupported audio role: {role}")
        a, b, source_start = (
            num(audio["start"]),
            num(audio["end"]),
            num(audio.get("source_start", 0)),
        )
        gain = num(audio.get("gain", 1))
        if source_start < 0 or not 0 <= gain <= 3.98:
            raise ValueError(f"{eid}: invalid source_start or gain")
        if aid in audio_durations and source_start + b - a > audio_durations[aid] + 0.05:
            raise ValueError(f"{eid}: source segment exceeds the actual audio length")
        fade_in, fade_out = num(audio.get("fade_in", 0)), num(audio.get("fade_out", 0))
        if min(fade_in, fade_out) < 0 or fade_in + fade_out > b - a:
            raise ValueError(f"{eid}: invalid audio fades")
        audio_nodes.append(
            f'<audio id="{eid}" class="clip" src="{html.escape(asset_map[aid]["path"], quote=True)}" data-start="{a}" data-duration="{b - a}" data-media-start="{source_start}" data-volume="{gain}" data-fade-in="{fade_in}" data-fade-out="{fade_out}" data-timeline-role="{role}" data-track-index="{10 + i}"></audio>'
        )
        event = {
            "id": eid,
            "type": "voice" if role == "narration" else role,
            "start": a,
            "end": b,
            "source_start": source_start,
            "asset_id": aid,
            "gain": gain,
        }
        if role == "narration":
            event.update(speaker=audio.get("speaker", "narrator"), text=audio.get("text", ""))
        for key in ("trigger_event", "cue", "packaging_generated"):
            if key in audio:
                event[key] = audio[key]
        manifest["events"].append(event)
    errors, warnings = inspect(manifest, dest, local=True)
    if errors:
        raise ValueError("; ".join(errors))
    page = template(
        "root.html",
        {
            "__WIDTH__": w,
            "__HEIGHT__": h,
            "__TITLE__": html.escape(str(manifest["title"])),
            "__BACKGROUND__": colors["pink"],
            "__DURATION__": total,
            "__FPS__": fps,
            "__HOSTS__": "".join(hosts),
            "__AUDIO__": "".join(audio_nodes),
        },
    )
    (dest / "index.html").write_text(page, encoding="utf-8")
    (dest / "timeline.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # Save a portable recipe: copied assets use paths relative to the generated project.
    portable = dict(recipe)
    portable["assets"] = {
        aid: {
            **recipe["assets"][aid],
            "path": row["path"],
            **({"license_file": row["license_file"]} if "license_file" in row else {}),
        }
        for aid, row in asset_map.items()
    }
    (dest / "recipe.json").write_text(
        json.dumps(portable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copyfile(ROOT / "assets/audio/SFX-CREDITS.md", dest / "SFX-CREDITS.md")
    (dest / "CREDITS.md").write_text(
        "# 素材与模板\n\n"
        + "\n".join(
            f"- {aid}: {row.get('source', '来源由项目提供者登记')}"
            for aid, row in asset_map.items()
        )
        + "\n\n模板：人物拼贴、照片纸片、便签、气泡、同图检视、独立字幕与六纸条转场。转场机制参考 HyperFrames paper-collage-reveal 后改编。字体：按本次环境配置复制，来源与许可见font-resolution.json及fonts或assets目录。音效来源与CC0说明见 SFX-CREDITS.md。逐字光标、撕纸边与气泡动效参考HyperFrames typewriter/torn-paper-rip/chat-message机制后改编。\n",
        encoding="utf-8",
    )
    return {
        "project": str(dest),
        "duration": total,
        "scenes": len(scenes),
        "events": len(manifest["events"]),
        "warnings": warnings,
    }


def build(config, project):
    config, project = Path(config).resolve(), Path(project).resolve()
    if project.exists():
        raise ValueError("project already exists; choose a new output directory or edit its HTML")
    recipe = json.loads(config.read_text(encoding="utf-8"))
    project.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".html-build-", dir=project.parent) as temp:
        result = compile_to(recipe, config.parent, Path(temp))
        # Failed inputs never replace or leave a half-built target directory.
        shutil.move(str(Path(temp)), str(project))
    result["project"] = str(project)
    return result
