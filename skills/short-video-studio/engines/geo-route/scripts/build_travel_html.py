#!/usr/bin/env python3
# ruff: noqa: E402
"""Compile a travel video recipe to editable, seekable HyperFrames HTML."""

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
from travel_packaging import (
    markup as text_markup,
)
from travel_packaging import (
    prepare as prepare_packaging,
)
from travel_packaging import (
    transition_nodes,
    transition_plan,
    typography,
)

ROOT = Path(__file__).resolve().parents[1]
_STUDIO_SCRIPTS = ROOT.parents[1] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js

PROFILE = ROOT / "templates/travel-html"
COLORS = {
    "paper": "#F7F3EA",
    "pink": "#E8C8C4",
    "green": "#6E8B74",
    "highlight": "#EFF39B",
    "ink": "#1E2320",
    "caption-bg": "#FFF6D9",
}
VALID_BG = ("paper", "stripes", "cinema", "minimal", "doodle-paper", "newsprint")
VALID_FRAMES = (
    "paper",
    "full",
    "bleed",
    "clean",
    "sticker",
    "polaroid",
    "polaroid-tall",
    "postcard",
    "cinema",
    "film",
    "gazette",
    "map",
)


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
        "title": recipe.get("title", "旅行视频"),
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
        "</filter>"
        '<filter id="film-crayon-edge" x="-4%" y="-4%" width="108%" height="108%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.06" numOctaves="3" seed="11" result="cNoise"/>'
        '<feDisplacementMap in="SourceGraphic" in2="cNoise" scale="7" xChannelSelector="R" yChannelSelector="G"/>'
        "</filter>"
        "</defs></svg>"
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
        bg_kind = scene.get("background", "paper")
        if bg_kind not in VALID_BG:
            raise ValueError(f"{sid}: unsupported background: {bg_kind}")
        bg_cls = (
            "bg"
            if bg_kind == "paper"
            else ("doodle-paper-bg" if bg_kind == "doodle-paper" else f"bg {bg_kind}")
        )
        bg_html = f'<div class="{bg_cls}"></div>'
        if bg_kind == "doodle-paper":
            bg_html = (
                '<div class="doodle-paper-bg" data-layout-ignore>'
                '<svg width="1080" height="1920" viewBox="0 0 1080 1920" fill="none" style="position:absolute;inset:0">'
                '<g opacity="0.88">'
                '<path d="M580 98L590 122L616 124L596 140L602 165L580 151L558 165L564 140L544 124L570 122Z" fill="#9BB3C7"/>'
                '<path d="M740 164L746 180L764 182L750 193L754 210L740 200L726 210L730 193L716 182L734 180Z" fill="#A8B8C8"/>'
                '<path d="M620 388L632 414L660 417L638 435L645 462L620 447L595 462L602 435L580 417L608 414Z" fill="#8FA6BA"/>'
                '<path d="M168 1530L184 1564L222 1568L194 1592L202 1628L168 1608L134 1628L142 1592L114 1568L152 1564Z" fill="#B5D0DF"/>'
                '<circle cx="150" cy="128" r="7" fill="#A9C8E4"/><circle cx="310" cy="112" r="9" fill="#B8D4E8"/>'
                '<circle cx="628" cy="198" r="14" fill="#FFF2A6"/><circle cx="792" cy="112" r="8" fill="#F8C8D4"/>'
                '<circle cx="888" cy="240" r="10" fill="#A7C9E2"/><circle cx="940" cy="360" r="8" fill="#F7D59C"/>'
                '<circle cx="688" cy="312" r="10" fill="#B8E0D2"/><circle cx="776" cy="378" r="12" fill="#FFF0A0"/>'
                '<rect x="280" y="1380" width="22" height="22" rx="4" fill="#9CC4E4" transform="rotate(8 280 1380)"/>'
                '<rect x="498" y="1392" width="26" height="26" rx="5" fill="#FFF099" transform="rotate(-6 498 1392)"/>'
                '<rect x="704" y="1396" width="20" height="20" rx="4" fill="#98C4E0" transform="rotate(12 704 1396)"/>'
                '<rect x="896" y="1388" width="28" height="28" rx="5" fill="#FFF099" transform="rotate(-8 896 1388)"/>'
                '<rect x="330" y="1596" width="24" height="24" rx="5" fill="#C4B5E0" transform="rotate(10 330 1596)"/>'
                '<rect x="488" y="1680" width="20" height="20" rx="4" fill="#D5E49E" transform="rotate(-12 488 1680)"/>'
                '<rect x="380" y="1770" width="22" height="22" rx="4" fill="#A4C8E8" transform="rotate(6 380 1770)"/>'
                '<circle cx="948" cy="1660" r="10" fill="#F5C6D6"/><circle cx="842" cy="1760" r="12" fill="#B5DEC8"/>'
                "</g>"
                '<g stroke="#50565E" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="0.82" transform="translate(740,1525)">'
                '<circle cx="96" cy="96" r="58" fill="#FFFDF8"/>'
                '<circle cx="76" cy="86" r="5" fill="#50565E"/><circle cx="116" cy="86" r="5" fill="#50565E"/>'
                '<path d="M84 106Q96 120 108 106" fill="none"/>'
                '<path d="M52 54Q96 16 140 54" fill="none"/>'
                '<path d="M168 48L174 62L188 64L177 73L180 86L168 79L156 86L159 73L148 64L162 62Z" fill="#FFF099" stroke="none"/>'
                "</g></svg></div>"
            )
        cover_asset = scene.get("cover_asset")
        if not cover_asset and not scene.get("backdrop_asset") and scene.get("role") == "opening":
            has_visual = any(
                el.get("type")
                in ("photo", "grid", "globe-route", "sat-flight-map", "route-map", "scenic-tour")
                for el in scene.get("elements", [])
            )
            if not has_visual:
                img_ids = [
                    aid
                    for aid, info in asset_map.items()
                    if info.get("kind") == "image" and not aid.endswith("__detail")
                ]
                non_map = [
                    aid
                    for aid in img_ids
                    if not any(
                        tok in aid.lower() for tok in ("map", "globe", "basemap", "tile", "world")
                    )
                ]
                if non_map or img_ids:
                    cover_asset = (non_map or img_ids)[0]
        cover_motion_js = ""
        if cover_asset:
            csrc = media(cover_asset)
            cover_id = f"{sid}-coverbg"
            bg_html += f'<img id="{cover_id}" class="cover-photo-bg" src="{csrc}" alt="" data-layout-ignore><div class="cover-photo-scrim" data-layout-ignore></div>'
            cover_motion_js = f'tl.fromTo("#{cover_id}",{{scale:1.03}},{{scale:1.11,duration:{duration},ease:"none"}},0);'
        elif scene.get("backdrop_asset"):
            bsrc = media(scene["backdrop_asset"])
            bg_html += f'<img class="photo-blur-bg" src="{bsrc}" alt="" data-layout-ignore>'
        nodes = [svg_defs, bg_html]
        start_snap = [bg_html]
        end_snap = [bg_html]
        motion = [cover_motion_js] if cover_motion_js else []
        overlay = scene.get("overlay")
        if overlay == "rec-hud":
            tc = f"00:00:{int(start):02d}:{int((start % 1) * 30):02d}"
            date_lbl = html.escape(str(scene.get("overlay_date", "2026 · DALI")))
            hud_html = (
                '<div class="rec-hud" data-layout-ignore>'
                '<i class="rec-bracket rec-tl"></i><i class="rec-bracket rec-tr"></i>'
                '<i class="rec-bracket rec-bl"></i><i class="rec-bracket rec-br"></i>'
                f'<div class="rec-top"><span class="rec-dot-wrap"><i class="rec-dot"></i>REC</span><span>{tc}</span></div>'
                '<div class="rec-rail"><span class="rec-pill">1×</span><span>AEB</span><span>RAW</span><span>4K</span><span>AUTO</span></div>'
                f'<div class="rec-date">{date_lbl}</div>'
                "</div>"
            )
            nodes.append(hud_html)
            start_snap.append(hud_html)
            end_snap.append(hud_html)
        elif overlay == "film-sprockets":
            holes = "".join('<i class="film-hole"></i>' for _ in range(12))
            code_l = html.escape(
                str(scene.get("overlay_code", f"KODAK 200 · {len(manifest['scenes']):02d}A"))
            )
            code_r = html.escape(str(scene.get("overlay_date", "35MM TRAVEL ROLL")))
            sprocket_html = (
                '<div class="film-sprockets" data-layout-ignore>'
                f'<div class="film-rail film-rail-l">{holes}</div>'
                f'<div class="film-rail film-rail-r">{holes}</div>'
                f'<span class="film-code film-code-l">{code_l}</span>'
                f'<span class="film-code film-code-r">{code_r}</span>'
                "</div>"
            )
            nodes.append(sprocket_html)
            start_snap.append(sprocket_html)
            end_snap.append(sprocket_html)
        elif overlay == "film-sprockets-x":
            holes = "".join('<i class="hfilm-hole"></i>' for _ in range(10))
            hfilm_html = (
                '<div class="hfilm-stage" data-layout-ignore>'
                '<div class="hfilm-frame"></div>'
                f'<div class="hfilm-holes-row hfilm-holes-top">{holes}</div>'
                f'<div class="hfilm-holes-row hfilm-holes-bot">{holes}</div>'
                '<div class="hfilm-bar"></div>'
                "</div>"
            )
            nodes.append(hfilm_html)
            start_snap.append(hfilm_html)
            end_snap.append(hfilm_html)
        elif overlay == "travel-doodles":
            sub_txt = html.escape(str(scene.get("overlay_date", "DALI · TRAVEL FRAGMENTS")))
            doodle_id = f"{sid}-doodle"
            doodle_html = (
                '<div class="doodle-overlay" data-layout-ignore>'
                f'<div id="{doodle_id}-badge" class="doodle-travel-badge">'
                '<svg width="320" height="126" viewBox="0 0 320 126" fill="none">'
                '<g id="d-cloud" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M110 38C110 26 122 20 132 25C138 15 156 16 160 28C170 28 176 38 170 46H112C106 46 104 40 110 38Z" fill="#FFFFFF28"/>'
                "</g>"
                f'<g id="{doodle_id}-star1"><path d="M62 20L67 34L82 36L70 44L73 58L62 50L51 58L54 44L42 36L57 34Z" fill="#FFF3A1" stroke="#FFFFFF" stroke-width="2"/></g>'
                f'<g id="{doodle_id}-star2"><path d="M242 28L246 38L256 40L248 46L250 56L242 50L234 56L236 46L228 40L238 38Z" fill="#A7E8FF" stroke="#FFFFFF" stroke-width="2"/></g>'
                '<text x="24" y="102" fill="#FFFFFF" font-family="Comic Sans MS, Chalkboard SE, sans-serif" font-size="60" font-weight="800" letter-spacing="3" stroke="#1E242B" stroke-width="4" paint-order="stroke fill">Travel</text>'
                f'<g id="{doodle_id}-plane" transform="translate(248,68)"><path d="M0 16L36 2L22 32L15 20Z" fill="#FFFFFF" stroke="#1E242B" stroke-width="2.5"/></g>'
                "</svg></div>"
                f'<div id="{doodle_id}-foot" class="doodle-footer">'
                '<div class="doodle-footer-script">a nice day</div>'
                f'<div class="doodle-footer-sub">{sub_txt}</div>'
                "</div></div>"
            )
            nodes.append(doodle_html)
            start_snap.append(doodle_html)
            end_snap.append(doodle_html)
            # Deterministic GSAP bobbing/twinkling on the scene timeline
            half = max(0.25, duration / 2)
            motion.append(
                f'tl.fromTo("#{doodle_id}-badge",{{y:0,rotation:-2}},{{y:-10,rotation:2,duration:{half},ease:"sine.inOut"}},0);'
                f'tl.to("#{doodle_id}-badge",{{y:0,rotation:-2,duration:{half},ease:"sine.inOut"}},{half});'
                f'tl.fromTo("#{doodle_id}-star1",{{scale:0.85,opacity:0.7}},{{scale:1.18,opacity:1,duration:{half},ease:"sine.inOut"}},0);'
                f'tl.to("#{doodle_id}-star1",{{scale:0.85,opacity:0.7,duration:{half},ease:"sine.inOut"}},{half});'
                f'tl.fromTo("#{doodle_id}-plane",{{x:0,y:0}},{{x:14,y:-10,duration:{duration},ease:"sine.inOut"}},0);'
            )
        elif overlay == "boarding-card":
            b_from = html.escape(str(scene.get("boarding_from", "PEK")))
            b_to = html.escape(str(scene.get("boarding_to", "DLI")))
            b_from_city = html.escape(str(scene.get("boarding_from_city", "BEIJING")))
            b_to_city = html.escape(str(scene.get("boarding_to_city", "DALI · YUNNAN")))
            b_flight = html.escape(str(scene.get("boarding_flight", "MU 5812")))
            b_date = html.escape(str(scene.get("overlay_date", "01 DEC 2026")))
            cid = f"{sid}-bcard"
            bcard_html = (
                '<div class="boarding-hud" data-layout-ignore>'
                f'<div id="{cid}" class="boarding-card-wrap">'
                f'<div class="boarding-card-top"><span>BOARDING PASS</span><span>{b_flight}</span></div>'
                '<div class="boarding-card-body">'
                f'<div class="boarding-codes"><span>{b_from}</span><span style="font-size:56px;color:#153B66">✈</span><span>{b_to}</span></div>'
                f'<div class="boarding-cities"><span>{b_from_city}</span><span>{b_to_city}</span></div>'
                f'<div class="boarding-grid"><div><b>DATE</b><span>{b_date}</span></div><div><b>GATE</b><span>A08</span></div><div><b>SEAT</b><span>12A</span></div></div>'
                '<div class="boarding-barcode"></div>'
                "</div></div></div>"
            )
            nodes.append(bcard_html)
            start_snap.append(bcard_html)
            end_snap.append(bcard_html)
            # Frame-0 rule: opening boarding card visible immediately at t=0.00s (no blank first frame!)
            motion.append(
                f'tl.fromTo("#{cid}",{{y:22,scale:0.96,opacity:1}},{{y:0,scale:1,opacity:1,duration:0.32,ease:"back.out(1.4)"}},0);'
            )
        elif overlay == "boarding-bar":
            b_route = html.escape(str(scene.get("overlay_code", "PEK ✈ DLI")))
            b_meta = html.escape(str(scene.get("overlay_date", "25.60°N 100.26°E · DALI")))
            bbar_html = (
                '<div class="boarding-hud" data-layout-ignore>'
                f'<div class="boarding-bar"><span class="boarding-route">{b_route}</span><span class="boarding-meta">{b_meta}</span></div>'
                "</div>"
            )
            nodes.append(bbar_html)
            start_snap.append(bbar_html)
            end_snap.append(bbar_html)
        elif overlay == "gazette-masthead":
            paper_name = html.escape(str(scene.get("overlay_code", "THE TRAVEL DAILY")))
            paper_date = html.escape(
                str(scene.get("overlay_date", "VOL. 2026 · DALI EDITION · NO. 12"))
            )
            gaz_html = (
                '<div class="gazette-hud" data-layout-ignore>'
                '<div class="gazette-masthead">'
                f'<div class="gazette-paper-name">{paper_name}</div>'
                f'<div class="gazette-subbar"><span>SPECIAL TRAVEL ISSUE</span><span>{paper_date}</span></div>'
                "</div></div>"
            )
            nodes.append(gaz_html)
            start_snap.append(gaz_html)
            end_snap.append(gaz_html)
        thumb_src = ""
        scene_elements = scene.get("elements", [])
        scene_has_globe = any(
            el.get("type") == "globe-route"
            or (
                el.get("type") == "sat-flight-map"
                and el.get("stops")
                and all("lon" in s and "lat" in s for s in el.get("stops", []))
            )
            for el in scene_elements
        )
        hud_hide_windows = []
        docked_ticket_boxes = {}
        if scene_has_globe:
            ticket_slots = []
            for idx_el, el in enumerate(scene_elements):
                et = el.get("type")
                ea, eb = num(el.get("start", 0)), num(el.get("end", duration))
                if et in (
                    "ticket-card",
                    "price-summary",
                    "itinerary-timeline",
                    "budget-bars",
                    "compare-cards",
                ):
                    hud_hide_windows.append((ea, eb))
                if et == "ticket-card" and isinstance(el.get("box"), list) and len(el["box"]) == 4:
                    bx, by, bw, bh = [num(v) for v in el["box"]]
                    # Prevent flight/train ticket cards from covering the center of the 3D Earth:
                    # auto-dock them into compact sleek lower-dock strips scaled cleanly to canvas height.
                    dock_base = 842 if h <= 1500 else 1106
                    dock_h = 150 if h <= 1500 else 162
                    dock_step = 158 if h <= 1500 else 174
                    if 160 <= by <= dock_base + 20 or bh > 190:
                        slot_idx = 0
                        used = {
                            s_idx
                            for (sa, sb, s_idx) in ticket_slots
                            if not (eb <= sa + 0.05 or ea >= sb - 0.05)
                        }
                        while slot_idx in used:
                            slot_idx += 1
                        ticket_slots.append((ea, eb, slot_idx))
                        dock_y = dock_base + (slot_idx % 2) * dock_step
                        docked_ticket_boxes[idx_el] = [44, dock_y, max(300, w - 88), dock_h]

        for el_idx, element in enumerate(scene_elements):
            if el_idx in docked_ticket_boxes:
                element = {**element, "box": docked_ticket_boxes[el_idx]}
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
            extra_motion = []
            if kind == "text":
                markup, reveal_motion = text_markup(element, eid, a, b)
                snap_markup, _ = text_markup({**element, "motion": "none"}, eid + "-snap", 0, 1)
                motion.append(reveal_motion)
                record["text"] = element["text"]
            elif kind == "grid":
                layout = element.get("layout", "3x3")
                if layout not in ("3x3", "2x2", "3row"):
                    raise ValueError(f"{eid}: unsupported grid layout: {layout}")
                g_assets = element.get("assets", [])
                expected = {"3x3": 9, "2x2": 4, "3row": 3}[layout]
                if not isinstance(g_assets, list) or len(g_assets) < 2 or len(g_assets) > expected:
                    raise ValueError(f"{eid}: grid {layout} needs 2..{expected} bound image assets")
                cells = []
                snap_cells = []
                stagger = num(element.get("stagger", 0.08))
                for idx, aid in enumerate(g_assets):
                    src = media(aid)
                    if not thumb_src:
                        thumb_src = asset_map[aid]["path"]
                    cell_id = f"{eid}-cell-{idx}"
                    cells.append(
                        f'<div id="{cell_id}" class="travel-grid-cell"><img src="{src}" alt=""></div>'
                    )
                    snap_cells.append(
                        f'<div class="travel-grid-cell"><img src="{src}" alt=""></div>'
                    )
                    t_cell = a + idx * stagger
                    if t_cell < b - 0.12:
                        extra_motion.append(
                            f'tl.fromTo("#{cell_id}",{{scale:0.84,opacity:0}},{{scale:1,opacity:1,duration:0.24,ease:"back.out(1.4)"}},{t_cell});'
                        )
                bleed_cls = " travel-grid-bleed" if element.get("bleed") else ""
                markup = f'<div class="travel-grid travel-grid-{layout}{bleed_cls}">{"".join(cells)}</div>'
                snap_markup = f'<div class="travel-grid travel-grid-{layout}{bleed_cls}">{"".join(snap_cells)}</div>'
                record["asset_id"] = g_assets[0]
            elif kind in ("photo", "cutout", "detail"):
                aid = element["asset"]
                src = media(aid)
                if not thumb_src:
                    thumb_src = asset_map[aid]["path"]
                record["asset_id"] = aid
                if kind == "photo":
                    frame = element.get("frame", "full")
                    if frame not in VALID_FRAMES:
                        raise ValueError(f"{eid}: unsupported photo frame: {frame}")
                    fit = element.get(
                        "fit",
                        "cover"
                        if frame
                        in (
                            "full",
                            "bleed",
                            "clean",
                            "cinema",
                            "film",
                            "gazette",
                            "polaroid-tall",
                            "sticker",
                            "map",
                        )
                        else "contain",
                    )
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
                    img_id = f"{eid}-img"
                    markup = f'<div class="{frame_cls}"><img id="{img_id}" class="{img_cls}" src="{src}"{img_style}></div>'
                    snap_markup = f'<div class="{frame_cls}"><img class="{img_cls}" src="{src}"{img_style}></div>'
                    if element.get("motion") == "ken-burns":
                        z_from = num(element.get("zoom_from", 1.0))
                        z_to = num(element.get("zoom_to", 1.08))
                        px = num(element.get("pan_x", 0))
                        py = num(element.get("pan_y", -14))
                        extra_motion.append(
                            f'tl.fromTo("#{img_id}",{{scale:{z_from},x:0,y:0}},{{scale:{z_to},x:{px},y:{py},duration:{b - a},ease:"none"}},{a});'
                        )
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
                    snap_markup = markup
                else:
                    c = element["crop"]
                    if num(c["width"]) <= 0 or num(c["height"]) <= 0:
                        raise ValueError(f"{eid}: detail crop width/height must be positive")
                    frame = element.get("frame", "paper")
                    if frame not in ("paper", "full", "clean", "sticker", "map"):
                        raise ValueError(f"{eid}: unsupported detail frame: {frame}")
                    frame_cls = "paper" if frame == "paper" else f"frame-{frame}"
                    position = ";".join(
                        f"{k}:{num(c[k])}px" for k in ("width", "height", "left", "top")
                    )
                    markup = f'<div class="{frame_cls}" style="overflow:hidden" data-layout-allow-overflow><img data-layout-allow-overflow src="{src}" style="position:absolute;max-width:none;{position}"></div>'
                    snap_markup = markup
            elif kind == "route-map":
                src = media(element["asset"])
                if not thumb_src:
                    thumb_src = asset_map[element["asset"]]["path"]
                record["asset_id"] = element["asset"]
                bw, bh = num(element["box"][2]), num(element["box"][3])
                stops = element.get("stops", [])
                legs = element.get("legs", [])
                if len(stops) < 2:
                    raise ValueError(f"{eid}: route-map needs at least 2 stops")
                pts = [(round(num(s["x"]) * bw, 1), round(num(s["y"]) * bh, 1)) for s in stops]
                path_d = " ".join(
                    (f"M {x} {y}" if idx == 0 else f"L {x} {y}") for idx, (x, y) in enumerate(pts)
                )
                total_len = sum(
                    math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                    for i in range(len(pts) - 1)
                )
                total_len = max(10.0, round(total_len, 1))
                path_id = f"{eid}-path"
                pins_html = []
                snap_pins = []
                step_t = max(0.32, (b - a - 0.65) / max(1, len(stops)))
                # 2D bounding-box collision avoidance for stop labels & leg pills
                occupied = [(px - 24, py - 24, px + 24, py + 24) for (px, py) in pts]

                def _overlap_area(box, others):
                    x0, y0, x1, y1 = box
                    area = 0.0
                    for ox0, oy0, ox1, oy1 in others:
                        ix = min(x1, ox1) - max(x0, ox0)
                        iy = min(y1, oy1) - max(y0, oy0)
                        if ix > 0 and iy > 0:
                            area += ix * iy
                    if x0 < 10 or y0 < 10 or x1 > bw - 10 or y1 > bh - 10:
                        area += 40000.0
                    return area

                for idx, (s, (px, py)) in enumerate(zip(stops, pts)):
                    pid = f"{eid}-pin-{idx}"
                    sub_txt = str(s.get("sub") or "")
                    sub = f"<small>{html.escape(sub_txt)}</small>" if sub_txt else ""
                    name_txt = str(s["name"])
                    est_w = max(
                        92.0, min(280.0, max(len(name_txt) * 26.0, len(sub_txt) * 16.0) + 36.0)
                    )
                    est_h = 68.0 if sub_txt else 44.0
                    pref_left = (s.get("align") == "left") or (px > bw * 0.66)
                    cands = [
                        (px - 28 - est_w, py - est_h / 2, True, -28, 0)
                        if pref_left
                        else (px + 28, py - est_h / 2, False, 28, 0),
                        (px + 28, py - est_h / 2, False, 28, 0)
                        if pref_left
                        else (px - 28 - est_w, py - est_h / 2, True, -28, 0),
                        (px + 28, py - est_h - 14, False, 28, -int(est_h / 2 + 14)),
                        (px - 28 - est_w, py - est_h - 14, True, -28, -int(est_h / 2 + 14)),
                        (px + 28, py + 14, False, 28, int(est_h / 2 + 14)),
                        (px - 28 - est_w, py + 14, True, -28, int(est_h / 2 + 14)),
                        (
                            px - est_w / 2,
                            py - est_h - 28,
                            False,
                            -int(est_w / 2),
                            -int(est_h / 2 + 28),
                        ),
                        (px - est_w / 2, py + 28, False, -int(est_w / 2), int(est_h / 2 + 28)),
                    ]
                    best = min(
                        cands,
                        key=lambda c: _overlap_area(
                            (c[0], c[1], c[0] + est_w, c[1] + est_h), occupied
                        ),
                    )
                    bx0, by0, is_l, ox, oy = best
                    occupied.append((bx0 - 6, by0 - 6, bx0 + est_w + 6, by0 + est_h + 6))
                    side = " is-left" if is_l else ""
                    lbl_style = f' style="top:{oy}px"' if oy != 0 else ""
                    if ox not in (28, -28):
                        lbl_style = f' style="left:{ox}px;right:auto;top:{oy}px"'
                        side = ""
                    pin_markup = f'<div id="{pid}" class="rmap-pin{side}" style="left:{px}px;top:{py}px"><div class="rmap-dot">{idx + 1}</div><div class="rmap-label"{lbl_style}>{html.escape(name_txt)}{sub}</div></div>'
                    pins_html.append(pin_markup)
                    snap_pins.append(pin_markup.replace(f'id="{pid}"', ""))
                    t_pin = a + idx * step_t
                    extra_motion.append(
                        f'tl.fromTo("#{pid}",{{scale:0.6,opacity:0}},{{scale:1,opacity:1,duration:0.24,ease:"back.out(1.7)"}},{t_pin});'
                    )
                legs_html = []
                snap_legs = []
                for idx, leg_item in enumerate(legs[: len(pts) - 1]):
                    if isinstance(leg_item, dict):
                        leg_txt = leg_item.get("text", "")
                        ldx, ldy = num(leg_item.get("dx", 0)), num(leg_item.get("dy", 0))
                    else:
                        leg_txt, ldx, ldy = str(leg_item), 0.0, 0.0
                    seg_dx = pts[idx + 1][0] - pts[idx][0]
                    seg_dy = pts[idx + 1][1] - pts[idx][1]
                    seg_dist = math.hypot(seg_dx, seg_dy)
                    if not leg_txt or (seg_dist < 62 and ldx == 0 and ldy == 0):
                        continue
                    mx = (pts[idx][0] + pts[idx + 1][0]) / 2 + ldx
                    my = (pts[idx][1] + pts[idx + 1][1]) / 2 + ldy
                    lw = max(84.0, min(210.0, len(str(leg_txt)) * 18.0 + 32.0))
                    lh = 36.0
                    nx, ny = (-seg_dy / max(1.0, seg_dist), seg_dx / max(1.0, seg_dist))
                    leg_cands = [
                        (mx, my),
                        (mx + nx * 36, my + ny * 36),
                        (mx - nx * 36, my - ny * 36),
                        (mx + nx * 64, my + ny * 64),
                        (mx - nx * 64, my - ny * 64),
                    ]
                    best_leg = min(
                        leg_cands,
                        key=lambda pt: _overlap_area(
                            (pt[0] - lw / 2, pt[1] - lh / 2, pt[0] + lw / 2, pt[1] + lh / 2),
                            occupied,
                        ),
                    )
                    if (
                        _overlap_area(
                            (
                                best_leg[0] - lw / 2,
                                best_leg[1] - lh / 2,
                                best_leg[0] + lw / 2,
                                best_leg[1] + lh / 2,
                            ),
                            occupied,
                        )
                        > 2500.0
                        and ldx == 0
                        and ldy == 0
                    ):
                        continue
                    lx, ly = round(best_leg[0], 1), round(best_leg[1], 1)
                    occupied.append(
                        (lx - lw / 2 - 4, ly - lh / 2 - 4, lx + lw / 2 + 4, ly + lh / 2 + 4)
                    )
                    lid = f"{eid}-leg-{idx}"
                    lm = f'<div id="{lid}" class="rmap-leg" style="left:{lx}px;top:{ly}px">{html.escape(str(leg_txt))}</div>'
                    legs_html.append(lm)
                    snap_legs.append(lm.replace(f'id="{lid}"', ""))
                    extra_motion.append(
                        f'tl.fromTo("#{lid}",{{scale:0.7,opacity:0}},{{scale:1,opacity:1,duration:0.22,ease:"power2.out"}},{a + (idx + 0.5) * step_t});'
                    )
                draw_dur = max(0.6, (len(stops) - 1) * step_t)
                extra_motion.append(
                    f'tl.fromTo("#{path_id}",{{strokeDashoffset:{total_len}}},{{strokeDashoffset:0,duration:{draw_dur},ease:"power1.inOut"}},{a + 0.12});'
                )
                attr = f'<div class="rmap-attr">{html.escape(str(element.get("attribution", "© OpenStreetMap / CARTO")))}</div>'
                svg_route = (
                    f'<svg class="rmap-svg" viewBox="0 0 {bw} {bh}">'
                    f'<path d="{path_d}" fill="none" stroke="#FFFFFF" stroke-width="14" stroke-linecap="round" stroke-linejoin="round" opacity="0.7"/>'
                    f'<path id="{path_id}" d="{path_d}" fill="none" stroke="#E63946" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{total_len}" stroke-dashoffset="{total_len}"/>'
                    "</svg>"
                )
                snap_svg = f'<svg class="rmap-svg" viewBox="0 0 {bw} {bh}"><path d="{path_d}" fill="none" stroke="#FFFFFF" stroke-width="14" stroke-linecap="round" stroke-linejoin="round" opacity="0.7"/><path d="{path_d}" fill="none" stroke="#E63946" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
                markup = f'<div class="rmap-card"><img class="rmap-img" src="{src}" alt="">{svg_route}{"".join(legs_html)}{"".join(pins_html)}{attr}</div>'
                snap_markup = f'<div class="rmap-card"><img class="rmap-img" src="{src}" alt="">{snap_svg}{"".join(snap_legs)}{"".join(snap_pins)}{attr}</div>'
            elif kind == "itinerary-timeline":
                day = html.escape(str(element.get("day", "DAY 01")))
                title_txt = html.escape(str(element.get("title", "行程时间轴")))
                items = element.get("items", [])
                rail_id = f"{eid}-rail"
                rows, snap_rows = [], []
                step_t = max(0.22, min(0.45, (b - a - 0.6) / max(1, len(items))))
                extra_motion.append(
                    f'tl.fromTo("#{rail_id}",{{scaleY:0}},{{scaleY:1,duration:{max(0.4, len(items) * step_t)},ease:"power2.out"}},{a + 0.1});'
                )
                for idx, it in enumerate(items):
                    rid = f"{eid}-row-{idx}"
                    tr = (
                        f'<span class="itin-transit">{html.escape(str(it["transit"]))}</span>'
                        if it.get("transit")
                        else ""
                    )
                    tip = (
                        f'<div class="itin-tip">{html.escape(str(it["tip"]))}</div>'
                        if it.get("tip")
                        else ""
                    )
                    row_m = f'<div id="{rid}" class="itin-row"><i class="itin-node"></i><div class="itin-row-top"><span class="itin-time">{html.escape(str(it["time"]))}</span><span class="itin-place">{html.escape(str(it["place"]))}</span>{tr}</div>{tip}</div>'
                    rows.append(row_m)
                    snap_rows.append(row_m.replace(f'id="{rid}"', ""))
                    extra_motion.append(
                        f'tl.fromTo("#{rid}",{{x:40,opacity:0}},{{x:0,opacity:1,duration:0.28,ease:"power3.out"}},{a + 0.15 + idx * step_t});'
                    )
                markup = f'<div class="card-center-wrap"><div class="itin-card"><div class="itin-head"><span class="itin-title">{title_txt}</span><span class="itin-day">{day}</span></div><div class="itin-list"><div id="{rail_id}" class="itin-rail"></div>{"".join(rows)}</div></div></div>'
                snap_markup = f'<div class="card-center-wrap"><div class="itin-card"><div class="itin-head"><span class="itin-title">{title_txt}</span><span class="itin-day">{day}</span></div><div class="itin-list"><div class="itin-rail"></div>{"".join(snap_rows)}</div></div></div>'
                record["type"] = "text"
                record["text"] = str(element.get("title", "行程时间轴"))
            elif kind == "budget-bars":
                total_lbl = html.escape(str(element.get("total", "¥1,200")))
                sub_lbl = html.escape(str(element.get("subtitle", "人均实测花费拆解")))
                items = element.get("items", [])
                palette_bars = ("#2563EB", "#10B981", "#F59E0B", "#EC4899", "#8B5CF6")
                rows, snap_rows = [], []
                for idx, it in enumerate(items):
                    fid = f"{eid}-fill-{idx}"
                    pct = max(6, min(100, num(it.get("share", 25))))
                    col = html.escape(str(it.get("color", palette_bars[idx % len(palette_bars)])))
                    note_m = (
                        f'<div class="budget-note">{html.escape(str(it["note"]))}</div>'
                        if it.get("note")
                        else ""
                    )
                    row_m = f'<div class="budget-row"><div class="budget-row-top"><span class="budget-lbl">{html.escape(str(it["label"]))}</span><span class="budget-amt">{html.escape(str(it["amount"]))}</span></div><div class="budget-track"><div id="{fid}" class="budget-fill" style="width:{pct}%;background:{col}"></div></div>{note_m}</div>'
                    rows.append(row_m)
                    snap_rows.append(row_m.replace(f'id="{fid}"', ""))
                    extra_motion.append(
                        f'tl.fromTo("#{fid}",{{scaleX:0}},{{scaleX:1,duration:0.45,ease:"power3.out"}},{a + 0.18 + idx * 0.16});'
                    )
                markup = f'<div class="card-center-wrap"><div class="budget-card"><div class="budget-head"><span class="budget-sub">{sub_lbl}</span><span class="budget-total">{total_lbl}</span></div><div class="budget-rows">{"".join(rows)}</div></div></div>'
                snap_markup = f'<div class="card-center-wrap"><div class="budget-card"><div class="budget-head"><span class="budget-sub">{sub_lbl}</span><span class="budget-total">{total_lbl}</span></div><div class="budget-rows">{"".join(snap_rows)}</div></div></div>'
                record["type"] = "text"
                record["text"] = (
                    f"{element.get('subtitle', '人均实测花费拆解')} {element.get('total', '')}".strip()
                )
            elif kind == "compare-cards":
                left = element["left"]
                right = element["right"]
                cols, snap_cols = [], []
                for idx, col in enumerate((left, right)):
                    cid = f"{eid}-col-{idx}"
                    tone = col.get("tone", "good" if idx == 0 else "warn")
                    pts_m = "".join(
                        f'<div class="cmp-pt">{html.escape(str(pt))}</div>'
                        for pt in col.get("points", [])
                    )
                    cm = f'<div id="{cid}" class="cmp-col cmp-{tone}"><span class="cmp-badge">{html.escape(str(col.get("badge", "")))}</span><div class="cmp-title">{html.escape(str(col.get("title", "")))}</div><div class="cmp-pts">{pts_m}</div></div>'
                    cols.append(cm)
                    snap_cols.append(cm.replace(f'id="{cid}"', ""))
                    dx = -60 if idx == 0 else 60
                    extra_motion.append(
                        f'tl.fromTo("#{cid}",{{x:{dx},opacity:0}},{{x:0,opacity:1,duration:0.35,ease:"power3.out"}},{a + 0.1 + idx * 0.18});'
                    )
                markup = f'<div class="cmp-wrap">{"".join(cols)}</div>'
                snap_markup = f'<div class="cmp-wrap">{"".join(snap_cols)}</div>'
                record["type"] = "text"
                record["text"] = f"{left.get('title', '推荐')} vs {right.get('title', '避坑')}"
            elif kind == "globe-route" or (
                kind == "sat-flight-map"
                and element.get("stops")
                and all("lon" in s and "lat" in s for s in element.get("stops", []))
            ):
                src = media(element.get("globe_asset") or element["asset"])
                if not thumb_src:
                    thumb_src = asset_map[element.get("globe_asset") or element["asset"]]["path"]
                record["asset_id"] = element.get("globe_asset") or element["asset"]
                stops = element.get("stops", [])
                if len(stops) < 2:
                    raise ValueError(f"{eid}: globe-route needs at least 2 stops")
                # Compute geographic bounding box & adaptive regional zoom so tight loops (e.g. Sichuan/Yunnan)
                # dive cleanly from space into a crystal-clear regional view instead of staying at whole-Earth scale.
                lons = [num(s["lon"]) for s in stops]
                lats = [num(s["lat"]) for s in stops]
                mid_lon = (min(lons) + max(lons)) * 0.5
                mid_lat = (min(lats) + max(lats)) * 0.5
                cos_lat = max(0.25, math.cos(math.radians(mid_lat)))
                span_x = math.radians(max(0.22, (max(lons) - min(lons)) * cos_lat))
                span_y = math.radians(max(0.22, max(lats) - min(lats)))
                span_rad = math.hypot(span_x, span_y)
                approx_px = 438.6 * 2.0 * math.sin(min(math.pi * 0.45, span_rad * 0.5))
                auto_zoom_to = round(max(1.48, min(22.0, 560.0 / max(1e-3, approx_px))), 2)
                raw_zoom_from = element.get("zoom_from")
                raw_zoom_to = element.get("zoom_to")
                zoom_from = num(raw_zoom_from) if raw_zoom_from is not None else 1.12
                if raw_zoom_to is None:
                    zoom_to = auto_zoom_to
                else:
                    zt = num(raw_zoom_to)
                    # Override stale whole-Earth defaults (<=1.65) when route is clearly regional
                    zoom_to = auto_zoom_to if (zt <= 1.65 and auto_zoom_to >= 2.4) else zt

                # Optional regional HD satellite patch (explicit detail_asset/detail_bbox OR sibling <stem>-detail.jpg)
                detail_src = ""
                detail_bbox = element.get("detail_bbox")
                if element.get("detail_asset") and element["detail_asset"] in asset_map:
                    detail_src = media(element["detail_asset"])
                else:
                    orig_path = (base / recipe["assets"][element["asset"]]["path"]).resolve()
                    cand_img = orig_path.with_name(f"{orig_path.stem}-detail.jpg")
                    cand_meta = cand_img.with_suffix(".json")
                    if cand_img.is_file() and cand_meta.is_file():
                        dst_detail = dest / "assets" / cand_img.name
                        dst_detail.parent.mkdir(parents=True, exist_ok=True)
                        if not dst_detail.exists():
                            shutil.copyfile(cand_img, dst_detail)
                        detail_src = html.escape(f"assets/{cand_img.name}", quote=True)
                        if not detail_bbox:
                            detail_bbox = json.loads(cand_meta.read_text(encoding="utf-8")).get(
                                "bbox"
                            )

                attr = html.escape(str(element.get("attribution", "© Esri World Imagery")))
                cost_label = html.escape(str(element.get("cost_label", "累计穷游交通")))
                # Optional per-stop arrival Polaroid showcase cards (landmark / local food photo popups)
                spot_cards_html = []
                spot_meta = []
                for s_idx, st in enumerate(stops):
                    spot_aid = (
                        st.get("spot_asset")
                        or st.get("photo_asset")
                        or st.get("image_asset")
                        or st.get("landmark_asset")
                    )
                    if spot_aid and spot_aid in asset_map:
                        spot_src = media(spot_aid)
                        spot_title = html.escape(
                            str(
                                st.get("spot_title")
                                or st.get("spot_caption")
                                or st.get("highlight")
                                or st.get("food")
                                or st.get("name", "")
                            )
                        )
                        spot_tag = html.escape(
                            str(st.get("spot_tag") or ("当地美食" if st.get("food") else "必打卡"))
                        )
                        spot_city = html.escape(str(st.get("name", "")))
                        sp_id = f"{eid}-spot-{s_idx}"
                        spot_cards_html.append(
                            f'<div id="{sp_id}" class="globe-spot-card" data-layout-ignore>'
                            f'<div class="globe-spot-img-box"><img class="globe-spot-img" src="{spot_src}" alt=""><span class="globe-spot-tag">{spot_tag}</span></div>'
                            f'<div class="globe-spot-cap"><i class="globe-spot-dot"></i><span>{spot_title}</span></div>'
                            f'<div class="globe-spot-city">{spot_city}</div>'
                            f"</div>"
                        )
                        spot_meta.append(
                            {
                                "stopIdx": s_idx,
                                "domId": sp_id,
                                "side": "left" if (len(spot_meta) % 2 == 0) else "right",
                            }
                        )
                cfg_json = js(
                    {
                        "eid": eid,
                        "stops": stops,
                        "spots": spot_meta,
                        "hasTickets": bool(docked_ticket_boxes),
                        "zoomFrom": zoom_from,
                        "zoomTo": zoom_to,
                        "midLon": round(mid_lon, 5),
                        "midLat": round(mid_lat, 5),
                        "detailBbox": detail_bbox
                        if (detail_src and detail_bbox and len(detail_bbox) == 4)
                        else None,
                    }
                )
                first_stop = html.escape(str(stops[0]["name"]))
                second_stop = html.escape(str(stops[1]["name"]))
                detail_img_tag = (
                    f'<img id="{eid}-dtex" src="{detail_src}" style="display:none" crossorigin="anonymous">'
                    if detail_src
                    else ""
                )
                # High-impact short-video variety intro overlay directly on the spinning 3D Earth (Frame-0 visible!)
                intro_cfg = element.get("intro")
                if (
                    not (isinstance(intro_cfg, dict) and intro_cfg.get("title"))
                    and start <= 0.05
                    and a <= 0.05
                ):
                    fallback_title = str(recipe.get("title") or "").strip()
                    if not fallback_title and recipe.get("captions"):
                        fallback_title = str(recipe["captions"][0].get("text") or "").strip()[:18]
                    if fallback_title:
                        route_badge = (
                            f"{stops[0]['name']} → {stops[-1]['name']}" if len(stops) >= 2 else ""
                        )
                        intro_cfg = {
                            "kicker": "3D 卫星实景路线",
                            "title": fallback_title,
                            "badge": route_badge,
                            "duration": 1.85,
                        }
                intro_html = ""
                if isinstance(intro_cfg, dict) and intro_cfg.get("title"):
                    ik = html.escape(str(intro_cfg.get("kicker") or "3D 卫星实景路线"))
                    it = html.escape(str(intro_cfg["title"]))
                    ib = html.escape(str(intro_cfg.get("badge") or ""))
                    ib_html = f'<div class="globe-intro-badge">{ib}</div>' if ib else ""
                    intro_id = f"{eid}-gintro"
                    intro_html = (
                        f'<div id="{intro_id}" class="globe-intro-overlay" data-layout-ignore>'
                        f'<div class="globe-intro-kicker"><span>{ik}</span></div>'
                        f'<div class="globe-intro-title">{it}</div>'
                        f"{ib_html}"
                        f"</div>"
                    )
                    i_dur = min(1.95, max(1.2, num(intro_cfg.get("duration", 1.80))))
                    # Frame-0 rule: visible immediately at t=0.00s (opacity: 1) so first frame never lacks title text!
                    extra_motion.append(
                        f'tl.fromTo("#{intro_id}",{{scale:0.96,opacity:1}},{{scale:1,opacity:1,duration:0.24,ease:"back.out(1.5)"}},{a});'
                    )
                    extra_motion.append(
                        f'tl.to("#{intro_id}",{{scale:1.12,opacity:0,duration:0.24,ease:"power2.in"}},{a + i_dur});'
                    )
                # Optional timed route banners (for transit-route-3d flight segments on the 3D Earth!)
                gbanners_html = ""
                gbanners = element.get("banners", [])
                if gbanners:
                    gb_nodes = []
                    for b_idx, bn in enumerate(gbanners):
                        bid = f"{eid}-gbn-{b_idx}"
                        b_sub = html.escape(str(bn.get("sub", "")))
                        b_tit = html.escape(str(bn.get("title", "")))
                        gb_nodes.append(
                            f'<div id="{bid}" class="sat-route-banner" style="opacity:0"><small>{b_sub}</small>{b_tit}</div>'
                        )
                        bs, be = a + num(bn["start"]), a + num(bn["end"])
                        extra_motion.append(
                            f'tl.fromTo("#{bid}",{{y:-18,scale:0.9,opacity:0}},{{y:0,scale:1,opacity:1,duration:0.24,ease:"back.out(1.5)"}},{bs});'
                        )
                        if be < b - 0.15:
                            extra_motion.append(
                                f'tl.to("#{bid}",{{opacity:0,y:-12,duration:0.2}},{be});'
                            )
                    gbanners_html = "".join(gb_nodes)
                hud_id = f"{eid}-hud"
                hide_hud = bool(element.get("hide_hud", False))
                hud_style = ' style="opacity:0"' if hide_hud else ""
                if not hide_hud and hud_hide_windows:
                    # Merge overlapping overlay card windows and auto-fade HUD during card overlays
                    merged_w = []
                    for ws, we in sorted(hud_hide_windows):
                        if merged_w and ws <= merged_w[-1][1] + 0.15:
                            merged_w[-1] = (merged_w[-1][0], max(merged_w[-1][1], we))
                        else:
                            merged_w.append((ws, we))
                    for ws, we in merged_w:
                        extra_motion.append(
                            f'tl.to("#{hud_id}",{{opacity:0,duration:0.18}},{max(a, ws - 0.05)});'
                        )
                        if we < b - 0.25:
                            extra_motion.append(
                                f'tl.to("#{hud_id}",{{opacity:1,duration:0.22}},{we + 0.04});'
                            )
                globe_stage_sz = 780 if h <= 1500 else 960
                globe_stage_style = f' style="width:{globe_stage_sz}px;height:{globe_stage_sz}px;top:{39 if h <= 1500 else 41}%"'
                markup = (
                    f'<div class="globe-wrap">'
                    f'<img id="{eid}-tex" src="{src}" style="display:none" crossorigin="anonymous">'
                    f"{detail_img_tag}"
                    f'<canvas id="{eid}-stars" class="globe-stars" width="{w}" height="{h}"></canvas>'
                    f'<div class="globe-stage"{globe_stage_style}>'
                    f'<canvas id="{eid}-gl" class="globe-gl" width="960" height="960"></canvas>'
                    f'<canvas id="{eid}-ov" class="globe-ov" width="960" height="960"></canvas>'
                    f"</div>"
                    f"{''.join(spot_cards_html)}"
                    f"{intro_html}"
                    f"{gbanners_html}"
                    f'<div id="{hud_id}" class="globe-hud"{hud_style}>'
                    f'<div class="globe-stat"><span class="globe-stat-k"><span>当前航段</span></span><span id="{eid}-leg" class="globe-stat-v cyan">{first_stop} → {second_stop}</span></div>'
                    f'<div class="globe-stat"><span class="globe-stat-k"><span>累计里程</span></span><span id="{eid}-km" class="globe-stat-v">0 KM</span></div>'
                    f'<div class="globe-stat"><span class="globe-stat-k"><span>{cost_label}</span></span><span id="{eid}-cost" class="globe-stat-v gold">¥0</span></div>'
                    f"</div>"
                    f'<div class="globe-attr">{attr}</div>'
                    f"</div>"
                )
                snap_preview_src = detail_src or src
                snap_markup = (
                    f'<div class="globe-wrap">'
                    f'<div class="globe-stage" style="display:flex;align-items:center;justify-content:center">'
                    f'<img src="{snap_preview_src}" alt="" style="width:760px;height:760px;object-fit:cover;border-radius:50%;box-shadow:0 0 80px rgba(74,160,255,0.45);filter:brightness(0.95) contrast(1.08)">'
                    f"</div>"
                    f'<div class="globe-hud">'
                    f'<div class="globe-stat"><span class="globe-stat-k">当前航段</span><span class="globe-stat-v cyan">{first_stop} → {second_stop}</span></div>'
                    f'<div class="globe-stat"><span class="globe-stat-k">累计里程</span><span class="globe-stat-v">0 KM</span></div>'
                    f'<div class="globe-stat"><span class="globe-stat-k">{cost_label}</span><span class="globe-stat-v gold">¥0</span></div>'
                    f"</div>"
                    f"</div>"
                )
                globe_js = f"""
(function(){{
  const cfg = {cfg_json};
  const D2R = Math.PI / 180;
  const stops = cfg.stops;
  const state = {{ p: 0 }};
  const texImg = document.getElementById(cfg.eid + "-tex");
  const dtexImg = document.getElementById(cfg.eid + "-dtex");
  const starC = document.getElementById(cfg.eid + "-stars");
  const glC = document.getElementById(cfg.eid + "-gl");
  const ovC = document.getElementById(cfg.eid + "-ov");
  const legEl = document.getElementById(cfg.eid + "-leg");
  const kmEl = document.getElementById(cfg.eid + "-km");
  const costEl = document.getElementById(cfg.eid + "-cost");
  if (!glC || !ovC) return;

  // Deterministic starfield
  const sctx = starC.getContext("2d");
  let seed = 4219;
  const rnd = () => {{ seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }};
  for (let i = 0; i < 220; i++) {{
    const x = rnd() * {w}, y = rnd() * {h}, r = 0.6 + rnd() * 1.9;
    sctx.fillStyle = "rgba(226,232,240," + (0.25 + rnd() * 0.65).toFixed(2) + ")";
    sctx.beginPath(); sctx.arc(x, y, r, 0, Math.PI * 2); sctx.fill();
  }}

  // WebGL1 ray-sphere textured Earth + seamless regional HD satellite patch + Fresnel atmosphere glow
  const gl = glC.getContext("webgl", {{ alpha: true, antialias: true, preserveDrawingBuffer: true }});
  let prog = null, tex = null, dtex = null, uLon0, uLat0, uZoom, uHasDetail, uDetailBbox, texReady = false, detailReady = false, uploadTex = null, uploadDetail = null;
  if (gl) {{
    const vs = "attribute vec2 p;varying vec2 v;void main(){{v=p;gl_Position=vec4(p,0.0,1.0);}}";
    const fs = `
      precision highp float;
      varying vec2 v;
      uniform sampler2D uTex;
      uniform sampler2D uDetailTex;
      uniform float uLon0;
      uniform float uLat0;
      uniform float uZoom;
      uniform float uHasDetail;
      uniform vec4 uDetailBbox;
      void main() {{
        vec2 uv0 = v / (0.86 * uZoom);
        float r2 = dot(uv0, uv0);
        float r = sqrt(r2);
        if (r > 1.14) {{ gl_FragColor = vec4(0.0); return; }}
        if (r > 1.0) {{
          float halo = exp(-(r - 1.0) * 24.0) * 0.85;
          gl_FragColor = vec4(vec3(0.22, 0.72, 1.0) * halo, halo);
          return;
        }}
        float nz = sqrt(max(0.0, 1.0 - r2));
        float c0 = cos(uLat0), s0 = sin(uLat0);
        float lat = asin(clamp(uv0.y * c0 + nz * s0, -1.0, 1.0));
        float lon = uLon0 + atan(uv0.x, nz * c0 - uv0.y * s0);
        vec2 tuv = vec2(fract(lon / 6.28318530718 + 0.5), 0.5 - lat / 3.14159265359);
        vec3 col = texture2D(uTex, tuv).rgb;
        if (uHasDetail > 0.5) {{
          vec2 duv = vec2(
            (lon - uDetailBbox.x) / max(1e-5, uDetailBbox.z - uDetailBbox.x),
            (uDetailBbox.w - lat) / max(1e-5, uDetailBbox.w - uDetailBbox.y)
          );
          float zoomFade = smoothstep(1.5, 2.8, uZoom);
          if (zoomFade > 0.001 && duv.x > 0.0 && duv.x < 1.0 && duv.y > 0.0 && duv.y < 1.0) {{
            float fx = smoothstep(0.0, 0.09, duv.x) * smoothstep(1.0, 0.91, duv.x);
            float fy = smoothstep(0.0, 0.09, duv.y) * smoothstep(1.0, 0.91, duv.y);
            vec3 dcol = texture2D(uDetailTex, duv).rgb;
            col = mix(col, dcol, fx * fy * zoomFade);
          }}
        }}
        vec3 N = normalize(vec3(uv0.x, uv0.y, nz));
        vec3 L = normalize(vec3(-0.42, 0.36, 0.83));
        vec3 V = vec3(0.0, 0.0, 1.0);
        vec3 H = normalize(L + V);
        float diff = max(0.22, dot(N, L));
        float oceanMask = smoothstep(0.02, 0.14, col.b - max(col.r, col.g));
        float spec = pow(max(0.0, dot(N, H)), 20.0) * 0.24 * oceanMask;
        // Subtle curved 15-deg spherical lat/lon graticule reinforces unmistakable 3D curvature
        float glon = abs(fract(lon / 0.2617993878) - 0.5);
        float glat = abs(fract(lat / 0.2617993878) - 0.5);
        float gridLine = (1.0 - smoothstep(0.0, 0.014, min(glon, glat))) * 0.10;
        float rim = pow(1.0 - nz, 2.5);
        vec3 shaded = col * (0.34 + 0.80 * diff) + vec3(0.55, 0.85, 1.0) * spec + vec3(0.35, 0.82, 1.0) * gridLine + vec3(0.24, 0.76, 1.0) * rim * 0.78;
        float aa = smoothstep(1.0, 0.985, r);
        // When zoomed deep into a region, softly feather into a circular space lens with atmospheric rim
        float vr = length(v);
        float lensMix = smoothstep(1.18, 2.2, uZoom);
        float edgeMask = mix(1.0, smoothstep(0.98, 0.72, vr), lensMix);
        float lensRim = smoothstep(0.76, 0.90, vr) * smoothstep(0.99, 0.89, vr) * lensMix * 0.55;
        vec3 finalCol = shaded + vec3(0.24, 0.76, 1.0) * lensRim;
        float alpha = aa * edgeMask;
        gl_FragColor = vec4(finalCol * alpha, alpha);
      }}
    `;
    const compile = (type, src) => {{
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s;
    }};
    prog = gl.createProgram();
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(prog); gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    uLon0 = gl.getUniformLocation(prog, "uLon0");
    uLat0 = gl.getUniformLocation(prog, "uLat0");
    uZoom = gl.getUniformLocation(prog, "uZoom");
    uHasDetail = gl.getUniformLocation(prog, "uHasDetail");
    uDetailBbox = gl.getUniformLocation(prog, "uDetailBbox");
    gl.uniform1i(gl.getUniformLocation(prog, "uTex"), 0);
    gl.uniform1i(gl.getUniformLocation(prog, "uDetailTex"), 1);

    const makeTex = (unit, wrapS) => {{
      const tObj = gl.createTexture();
      gl.activeTexture(unit);
      gl.bindTexture(gl.TEXTURE_2D, tObj);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0,0,0,255]));
      return tObj;
    }};
    tex = makeTex(gl.TEXTURE0, gl.REPEAT);
    dtex = makeTex(gl.TEXTURE1, gl.CLAMP_TO_EDGE);
    uploadTex = () => {{
      if (!texImg || !texImg.complete || !texImg.naturalWidth) return;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, texImg);
      texReady = true;
      if (typeof render === "function") render(state.p);
    }};
    uploadDetail = () => {{
      if (!dtexImg || !dtexImg.complete || !dtexImg.naturalWidth || !cfg.detailBbox) return;
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, dtex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, dtexImg);
      detailReady = true;
      if (typeof render === "function") render(state.p);
    }};
  }}

  const ctx = ovC.getContext("2d");
  const W = 960, H = 960, CX = W / 2, CY = H / 2;
  const STAGE_X = 60, STAGE_Y = 307; // 960x960 stage centered at (540, 41% of 1920 = 787)
  const spotEls = (cfg.spots || []).map(sp => ({{ ...sp, el: document.getElementById(sp.domId) }}));

  function toVec(lonDeg, latDeg) {{
    const lo = lonDeg * D2R, la = latDeg * D2R;
    return [Math.cos(la)*Math.cos(lo), Math.cos(la)*Math.sin(lo), Math.sin(la)];
  }}
  function angDist(s1, s2) {{
    const a = toVec(s1.lon, s1.lat), b = toVec(s2.lon, s2.lat);
    return Math.acos(Math.max(-1, Math.min(1, a[0]*b[0] + a[1]*b[1] + a[2]*b[2])));
  }}
  function slerpDeg(s1, s2, t) {{
    const a = toVec(s1.lon, s1.lat), b = toVec(s2.lon, s2.lat);
    let dot = Math.max(-1, Math.min(1, a[0]*b[0] + a[1]*b[1] + a[2]*b[2]));
    const omega = Math.acos(dot);
    let v;
    if (omega < 1e-4) v = a;
    else {{
      const s = Math.sin(omega), wa = Math.sin((1-t)*omega)/s, wb = Math.sin(t*omega)/s;
      v = [a[0]*wa + b[0]*wb, a[1]*wa + b[1]*wb, a[2]*wa + b[2]*wb];
    }}
    return {{ lon: Math.atan2(v[1], v[0]) / D2R, lat: Math.asin(Math.max(-1, Math.min(1, v[2]))) / D2R }};
  }}
  function proj(lonDeg, latDeg, alt, lon0, lat0, zoom) {{
    const lo = lonDeg * D2R, la = latDeg * D2R;
    const dLo = lo - lon0, cLa = Math.cos(la), sLa = Math.sin(la);
    const c0 = Math.cos(lat0), s0 = Math.sin(lat0);
    const x = alt * cLa * Math.sin(dLo);
    const y = alt * (c0 * sLa - s0 * cLa * Math.cos(dLo));
    const z = alt * (s0 * sLa + c0 * cLa * Math.cos(dLo));
    const R = (W / 2) * 0.86 * zoom;
    return {{ x: CX + x * R, y: CY - y * R, z }};
  }}
  function drawPlane(x, y, ang) {{
    ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#0F172A";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(22, 0);
    ctx.lineTo(6, -5); ctx.lineTo(-4, -20); ctx.lineTo(-9, -20); ctx.lineTo(-3, -5);
    ctx.lineTo(-15, -4); ctx.lineTo(-20, -10); ctx.lineTo(-23, -10); ctx.lineTo(-19, 0);
    ctx.lineTo(-23, 10); ctx.lineTo(-20, 10); ctx.lineTo(-15, 4);
    ctx.lineTo(-3, 5); ctx.lineTo(-9, 20); ctx.lineTo(-4, 20); ctx.lineTo(6, 5);
    ctx.closePath();
    ctx.shadowColor = "#38BDF8"; ctx.shadowBlur = 14;
    ctx.fill(); ctx.stroke();
    ctx.restore();
  }}
  function drawTrain(x, y, ang) {{
    ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
    ctx.fillStyle = "#FBBF24"; ctx.strokeStyle = "#0F172A"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.roundRect(-16, -9, 32, 18, 7);
    ctx.shadowColor = "#FBBF24"; ctx.shadowBlur = 12;
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#0F172A"; ctx.fillRect(6, -5, 6, 10);
    ctx.restore();
  }}

  const nLegs = stops.length - 1;
  const midLon = cfg.midLon;
  const midLat = cfg.midLat;
  const startLon = midLon + (cfg.zoomTo > 2.4 ? 10.0 : 4.0);
  const startLat = Math.max(-55, Math.min(55, midLat - (cfg.zoomTo > 2.4 ? 5.0 : 2.0)));
  const diveEnd = cfg.zoomTo > 2.2 ? 0.20 : 0.35;

  function render(p) {{
    p = Math.max(0, Math.min(1, p));
    const diveU = Math.min(1, p / diveEnd);
    // Exponential zoom curve feels linear to the human eye: shows full Earth at start, dives smoothly into region!
    const diveEase = diveU * diveU * (3 - 2 * diveU);
    const tourU = p <= diveEnd ? 0 : (p - diveEnd) / (1 - diveEnd);

    // Track active leg subtly around regional centroid once zoomed in
    const legF = tourU * nLegs;
    const activeLeg = Math.min(nLegs - 1, Math.floor(legF));
    const localT = Math.min(1, legF - activeLeg);
    const activeGeo = slerpDeg(stops[activeLeg], stops[activeLeg + 1], localT);
    const targetLon = midLon * 0.72 + activeGeo.lon * 0.28;
    const targetLat = midLat * 0.72 + activeGeo.lat * 0.28;

    const lon0 = (startLon + (targetLon - startLon) * diveEase) * D2R;
    const lat0 = (startLat + (targetLat - startLat) * diveEase) * D2R;
    const baseZoom = cfg.zoomFrom * Math.pow(cfg.zoomTo / Math.max(0.5, cfg.zoomFrom), diveEase);
    const zoom = baseZoom * (1 + tourU * 0.08);

    if (gl && prog && texReady) {{
      gl.viewport(0, 0, W, H);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(uLon0, lon0);
      gl.uniform1f(uLat0, lat0);
      gl.uniform1f(uZoom, zoom);
      gl.uniform1f(uHasDetail, detailReady ? 1.0 : 0.0);
      if (detailReady && cfg.detailBbox) {{
        gl.uniform4f(uDetailBbox, cfg.detailBbox[0]*D2R, cfg.detailBbox[1]*D2R, cfg.detailBbox[2]*D2R, cfg.detailBbox[3]*D2R);
      }}
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }}

    ctx.clearRect(0, 0, W, H);

    // Draw planned subtle dotted paths with distance-proportional arc altitude
    for (let i = 0; i < nLegs; i++) {{
      const omega = angDist(stops[i], stops[i + 1]);
      const isPlane = (stops[i + 1].mode === "plane");
      const lift = Math.min(isPlane ? 0.085 : 0.022, omega * (isPlane ? 0.24 : 0.08));
      ctx.beginPath();
      let started = false;
      for (let k = 0; k <= 36; k++) {{
        const t = k / 36;
        const g = slerpDeg(stops[i], stops[i + 1], t);
        const pt = proj(g.lon, g.lat, 1 + Math.sin(t * Math.PI) * lift, lon0, lat0, zoom);
        if (pt.z < 0) continue;
        if (!started) {{ ctx.moveTo(pt.x, pt.y); started = true; }} else ctx.lineTo(pt.x, pt.y);
      }}
      ctx.save();
      ctx.setLineDash([7, 7]);
      ctx.strokeStyle = "rgba(255,255,255,0.34)";
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.restore();
    }}

    // Draw active glowing route arcs + track vehicle
    let vehPt = null, vehAng = 0, vehMode = stops[1].mode || "plane";
    for (let i = 0; i < nLegs; i++) {{
      const segP = Math.max(0, Math.min(1, legF - i));
      if (segP <= 0) continue;
      const omega = angDist(stops[i], stops[i + 1]);
      const isPlane = (stops[i + 1].mode === "plane");
      const lift = Math.min(isPlane ? 0.085 : 0.022, omega * (isPlane ? 0.24 : 0.08));
      const steps = Math.max(2, Math.round(48 * segP));
      const pts = [];
      for (let k = 0; k <= steps; k++) {{
        const t = (k / steps) * segP;
        const g = slerpDeg(stops[i], stops[i + 1], t);
        pts.push(proj(g.lon, g.lat, 1 + Math.sin(t * Math.PI) * lift, lon0, lat0, zoom));
      }}
      ctx.save();
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.beginPath();
      pts.forEach((pt, idx) => idx === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y));
      ctx.strokeStyle = isPlane ? "rgba(251,191,36,0.45)" : "rgba(56,189,248,0.45)";
      ctx.lineWidth = 13; ctx.stroke();
      ctx.strokeStyle = isPlane ? "#FBBF24" : "#38BDF8";
      ctx.lineWidth = 5.5; ctx.stroke();
      ctx.restore();

      if (i === activeLeg && pts.length >= 2) {{
        const last = pts[pts.length - 1], prev = pts[pts.length - 2];
        vehPt = last;
        vehAng = Math.atan2(last.y - prev.y, last.x - prev.x);
        vehMode = stops[i + 1].mode || "plane";
      }}
    }}

    // Draw city pins & collision-avoiding labels for reached stops
    const placedBoxes = [];
    for (let i = 0; i < stops.length; i++) {{
      const s = stops[i];
      const reached = (i === 0) || (legF >= i - 0.04);
      const pt = proj(s.lon, s.lat, 1.002, lon0, lat0, zoom);
      if (pt.z < 0) continue;
      ctx.save();
      if (reached) {{
        ctx.beginPath(); ctx.arc(pt.x, pt.y, 15, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(239,68,68,0.28)"; ctx.fill();
        ctx.beginPath(); ctx.arc(pt.x, pt.y, 8, 0, Math.PI * 2);
        ctx.fillStyle = "#EF4444"; ctx.fill();
        ctx.lineWidth = 3; ctx.strokeStyle = "#FFFFFF"; ctx.stroke();

        const dx = s.dx !== undefined ? s.dx : (pt.x > CX ? 16 : -16);
        const dy = s.dy !== undefined ? s.dy : (pt.y > CY ? 26 : -26);
        const title = s.name + (s.tag ? " · " + s.tag : "");
        ctx.font = "700 22px -apple-system,PingFang SC,sans-serif";
        const tw = ctx.measureText(title).width;
        const bw = tw + 24, bh = 38;
        let bx = dx < 0 ? pt.x + dx - bw : pt.x + dx;
        let by = pt.y + dy - 18;
        bx = Math.max(16, Math.min(W - bw - 16, bx));
        by = Math.max(24, Math.min(H - bh - 24, by));
        for (let attempt = 0; attempt < 5; attempt++) {{
          const hit = placedBoxes.some((b) => !(bx + bw + 6 < b.x || bx > b.x + b.w + 6 || by + bh + 6 < b.y || by > b.y + b.h + 6));
          if (!hit) break;
          by += (attempt % 2 === 0 ? 1 : -1) * (bh + 8) * Math.ceil((attempt + 1) / 2);
          by = Math.max(24, Math.min(H - bh - 24, by));
        }}
        placedBoxes.push({{ x: bx, y: by, w: bw, h: bh }});

        // Short-video native sticker badge (hard ink shadow + vibrant accent strip, zero HTML box feel)
        ctx.fillStyle = "rgba(0,0,0,0.88)";
        ctx.fillRect(bx + 5, by + 5, bw, bh);
        ctx.fillStyle = "#111827";
        ctx.strokeStyle = "#FACC15";
        ctx.lineWidth = 3;
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeRect(bx, by, bw, bh);
        ctx.fillStyle = i === 0 ? "#38BDF8" : "#FACC15";
        ctx.fillRect(bx, by, 8, bh);
        ctx.font = "900 22px -apple-system,PingFang SC,sans-serif";
        ctx.fillStyle = "#FFFFFF";
        ctx.fillText(title, bx + 16, by + 27);
      }} else {{
        ctx.beginPath(); ctx.arc(pt.x, pt.y, 5, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255,255,255,0.65)"; ctx.fill();
      }}
      ctx.restore();
    }}

    if (vehPt) {{
      if (vehMode === "plane") drawPlane(vehPt.x, vehPt.y, vehAng);
      else drawTrain(vehPt.x, vehPt.y, vehAng);
    }}

    // Arrival Landmark / Local Food Polaroid Showcase Popups (non-blocking corner cards + golden leader line!)
    for (let si = 0; si < spotEls.length; si++) {{
      const sp = spotEls[si];
      if (!sp.el) continue;
      const idx = sp.stopIdx;
      let winStart, winEnd;
      if (idx === 0) {{
        winStart = 0.04; winEnd = 0.56;
      }} else if (idx === nLegs) {{
        winStart = nLegs - 0.16; winEnd = nLegs + 0.2;
      }} else {{
        winStart = idx - 0.12; winEnd = idx + 0.62;
      }}
      let alpha = 0;
      if (tourU > 0.005 && legF >= winStart && legF <= winEnd) {{
        const rampIn = Math.min(1, (legF - winStart) / 0.09);
        const rampOut = idx === nLegs ? 1 : Math.min(1, (winEnd - legF) / 0.09);
        alpha = Math.max(0, Math.min(rampIn, rampOut));
      }}
      if (alpha <= 0.01) {{
        sp.el.style.opacity = "0";
        continue;
      }}
      const s = stops[idx];
      const pt = proj(s.lon, s.lat, 1.004, lon0, lat0, zoom);
      // Place Polaroid card in the opposite non-blocking corner of the stop dot
      const onLeft = pt.x > CX;
      const cardX = onLeft ? 34 : 666;
      const cardY = cfg.hasTickets ? 202 : (pt.y > CY ? 206 : 948);
      const tilt = onLeft ? -2.4 : 2.2;
      const sc = 0.86 + 0.14 * alpha;
      sp.el.style.left = cardX + "px";
      sp.el.style.top = cardY + "px";
      sp.el.style.opacity = alpha.toFixed(3);
      sp.el.style.transform = "scale(" + sc.toFixed(3) + ") rotate(" + tilt + "deg)";
      if (pt.z >= 0) {{
        // Convert card anchor corner into 960x960 overlay canvas space
        const ax = (onLeft ? (cardX + 380) : cardX) - STAGE_X;
        const ay = (cardY + (cardY < 500 ? 290 : 40)) - STAGE_Y;
        ctx.save();
        ctx.globalAlpha = alpha * 0.92;
        ctx.setLineDash([8, 6]);
        ctx.strokeStyle = "#FACC15";
        ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(pt.x, pt.y);
        ctx.lineTo(ax, ay);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 18, 0, Math.PI * 2);
        ctx.strokeStyle = "#FACC15";
        ctx.lineWidth = 3.5;
        ctx.stroke();
        ctx.restore();
      }}
    }}

    // Live HUD update
    const sFrom = stops[activeLeg], sTo = stops[activeLeg + 1];
    const curKm = Math.round((sFrom.km || 0) + ((sTo.km || 0) - (sFrom.km || 0)) * localT);
    const curCost = Math.round((sFrom.cost || 0) + ((sTo.cost || 0) - (sFrom.cost || 0)) * localT);
    if (legEl) legEl.textContent = (sTo.day ? sTo.day + " · " : "") + sFrom.name + " → " + sTo.name;
    if (kmEl) kmEl.textContent = curKm.toLocaleString("en-US") + " KM";
    if (costEl) costEl.textContent = "¥" + curCost.toLocaleString("en-US");
  }}

  if (uploadTex) {{
    if (texImg && texImg.complete && texImg.naturalWidth) uploadTex();
    else if (texImg) texImg.addEventListener("load", uploadTex);
  }}
  if (uploadDetail && dtexImg) {{
    if (dtexImg.complete && dtexImg.naturalWidth) uploadDetail();
    else dtexImg.addEventListener("load", uploadDetail);
  }}
  render(0);
  tl.to(state, {{ p: 1, duration: {max(0.8, round(b - a - 0.15, 3))}, ease: "none", onUpdate: () => render(state.p) }}, {a});
}})();
"""
                extra_motion.append(globe_js)
            elif kind == "sat-flight-map":
                src = media(element["asset"])
                if not thumb_src:
                    thumb_src = asset_map[element["asset"]]["path"]
                record["asset_id"] = element["asset"]
                bw, bh = num(element["box"][2]), num(element["box"][3])
                pins = element.get("pins", [])
                arcs = element.get("arcs", [])
                banner = html.escape(str(element.get("banner", "")))
                banner_sub = html.escape(str(element.get("banner_sub", "BUDGET TRANSIT ROUTE")))
                tel_l = html.escape(str(element.get("telemetry_left", "ROUTE // SAT-VIEW")))
                tel_r = html.escape(str(element.get("telemetry_right", "WGS84 · ALT 38,000 FT")))
                pin_nodes, snap_pins = [], []
                for idx, p in enumerate(pins):
                    px, py = round(num(p["x"]) * bw, 1), round(num(p["y"]) * bh, 1)
                    pid = f"{eid}-spin-{idx}"
                    sub_m = f"<small>{html.escape(str(p['sub']))}</small>" if p.get("sub") else ""
                    pm = (
                        f'<div id="{pid}" class="sat-pin" data-layout-ignore style="left:{px}px;top:{py}px">'
                        '<div class="sat-radar2"></div><div class="sat-radar"></div><div class="sat-dot"></div>'
                        '<div class="sat-pillar"></div>'
                        f'<div class="sat-plaque">• {html.escape(str(p["name"]))}{sub_m}</div>'
                        "</div>"
                    )
                    pin_nodes.append(pm)
                    snap_pins.append(pm.replace(f'id="{pid}"', ""))
                    p_start = a + num(p.get("start", idx * 0.16))
                    extra_motion.append(
                        f'tl.fromTo("#{pid}",{{opacity:0}},{{opacity:1,duration:0.32,ease:"power2.out"}},{p_start});'
                    )
                    if "end" in p:
                        extra_motion.append(
                            f'tl.to("#{pid}",{{opacity:0,duration:0.25}},{a + num(p["end"])});'
                        )
                svg_paths, snap_paths, plane_nodes, arc_tags = [], [], [], []
                for idx, arc in enumerate(arcs):
                    x0, y0 = round(num(arc["from"][0]) * bw, 1), round(num(arc["from"][1]) * bh, 1)
                    x2, y2 = round(num(arc["to"][0]) * bw, 1), round(num(arc["to"][1]) * bh, 1)
                    mx, my = (x0 + x2) / 2, (y0 + y2) / 2
                    dx, dy = x2 - x0, y2 - y0
                    dist = max(1.0, math.hypot(dx, dy))
                    bend = num(arc.get("bend", -0.22 * dist))
                    cx, cy = round(mx + (-dy / dist) * bend, 1), round(my + (dx / dist) * bend, 1)
                    d_str = f"M {x0} {y0} Q {cx} {cy} {x2} {y2}"
                    approx_len = round(dist * 1.18 + abs(bend) * 0.45, 1)
                    col = html.escape(str(arc.get("color", "#FBBF24")))
                    dashed = bool(arc.get("dashed", False))
                    aid_g = f"{eid}-arcg-{idx}"
                    aid_p = f"{eid}-arc-{idx}"
                    dash_attr = (
                        ' stroke-dasharray="14 12"'
                        if dashed
                        else f' stroke-dasharray="{approx_len}" stroke-dashoffset="{approx_len}"'
                    )
                    glow_w = 12 if not dashed else 6
                    core_w = 6 if not dashed else 4
                    svg_paths.append(
                        f'<g id="{aid_g}" opacity="0">'
                        f'<path d="{d_str}" fill="none" stroke="{col}" stroke-width="{glow_w}" opacity="0.34" stroke-linecap="round"/>'
                        f'<path id="{aid_p}" d="{d_str}" fill="none" stroke="{col}" stroke-width="{core_w}" stroke-linecap="round"{dash_attr}/>'
                        "</g>"
                    )
                    snap_paths.append(
                        f'<path d="{d_str}" fill="none" stroke="{col}" stroke-width="{core_w}" stroke-linecap="round"/>'
                    )
                    arc_start = a + num(arc.get("start", 0.15))
                    arc_dur = num(arc.get("duration", max(0.8, (b - a) * 0.68)))
                    extra_motion.append(
                        f'tl.to("#{aid_g}",{{opacity:1,duration:0.15}},{arc_start});'
                    )
                    if not dashed:
                        extra_motion.append(
                            f'tl.fromTo("#{aid_p}",{{strokeDashoffset:{approx_len}}},{{strokeDashoffset:0,duration:{arc_dur},ease:"power1.inOut"}},{arc_start});'
                        )
                    if "end" in arc:
                        extra_motion.append(
                            f'tl.to("#{aid_g}",{{opacity:0,duration:0.3}},{a + num(arc["end"])});'
                        )
                    if arc.get("tag"):
                        tid = f"{eid}-arctag-{idx}"
                        tx_m = round(0.25 * x0 + 0.5 * cx + 0.25 * x2, 1)
                        ty_m = round(0.25 * y0 + 0.5 * cy + 0.25 * y2, 1)
                        arc_tags.append(
                            f'<div id="{tid}" class="sat-arc-tag" data-layout-ignore style="left:{tx_m}px;top:{ty_m}px">{html.escape(str(arc["tag"]))}</div>'
                        )
                        extra_motion.append(
                            f'tl.fromTo("#{tid}",{{scale:0.7,opacity:0}},{{scale:1,opacity:1,duration:0.28,ease:"back.out(1.5)"}},{arc_start + arc_dur * 0.45});'
                        )
                        if "end" in arc:
                            extra_motion.append(
                                f'tl.to("#{tid}",{{opacity:0,duration:0.25}},{a + num(arc["end"])});'
                            )
                    if arc.get("plane", True):
                        pl_id = f"{eid}-plane-{idx}"
                        plane_nodes.append(
                            f'<g id="{pl_id}" opacity="0" transform="translate({x0},{y0})">'
                            '<path d="M 24 0 L 6 -5 L -5 -22 L -11 -22 L -4 -5 L -16 -4 L -22 -11 L -26 -11 L -21 0 L -26 11 L -22 11 L -16 4 L -4 5 L -11 22 L -5 22 L 6 5 Z" fill="#FFFFFF" stroke="#0F172A" stroke-width="2.4"/>'
                            "</g>"
                        )
                        extra_motion.append(
                            f'(function(){{const el=document.getElementById("{pl_id}");const st={{t:0}};'
                            f"const upd=()=>{{const t=st.t,mt=1-t;"
                            f"const x=mt*mt*{x0}+2*mt*t*{cx}+t*t*{x2};"
                            f"const y=mt*mt*{y0}+2*mt*t*{cy}+t*t*{y2};"
                            f"const vx=2*mt*({cx}-{x0})+2*t*({x2}-{cx});"
                            f"const vy=2*mt*({cy}-{y0})+2*t*({y2}-{cy});"
                            f"const ang=Math.atan2(vy,vx)*180/Math.PI;"
                            f'if(el)el.setAttribute("transform","translate("+x.toFixed(1)+","+y.toFixed(1)+") rotate("+ang.toFixed(1)+")");}};'
                            f"upd();"
                            f'tl.to("#{pl_id}",{{opacity:1,duration:0.15}},{arc_start});'
                            f'tl.to(st,{{t:1,duration:{arc_dur},ease:"power1.inOut",onUpdate:upd}},{arc_start});'
                            f'tl.to("#{pl_id}",{{opacity:0,duration:0.2}},{arc_start + arc_dur});}})();'
                        )
                cam = element.get("camera")
                cam_id = f"{eid}-cam"
                tel_r_id = f"{eid}-telr"
                if (
                    isinstance(cam, dict)
                    and isinstance(cam.get("keyframes"), list)
                    and len(cam["keyframes"]) >= 2
                ):
                    kfs_json = js(cam["keyframes"])
                    ay = num(cam.get("anchor_y", 0.58))
                    pin_ids_json = js([f"{eid}-spin-{i}" for i in range(len(pins))])
                    extra_motion.append(
                        f'(function(){{const camEl=document.getElementById("{cam_id}");const telEl=document.getElementById("{tel_r_id}");'
                        f"const kfs={kfs_json};const pinEls={pin_ids_json}.map(id=>document.getElementById(id));"
                        f"const st={{t:0}};const ax={bw}*0.5,ay={bh}*{ay};"
                        f'if(camEl)camEl.style.transformOrigin=ax+"px "+ay+"px";'
                        f"const upd=()=>{{const t=st.t;let k0=kfs[0],k1=kfs[kfs.length-1];"
                        f"for(let i=0;i<kfs.length-1;i++){{if(t>=kfs[i].t&&t<=kfs[i+1].t){{k0=kfs[i];k1=kfs[i+1];break;}}}}"
                        f"const span=Math.max(1e-4,k1.t-k0.t);let u=Math.max(0,Math.min(1,(t-k0.t)/span));"
                        f"u=u*u*(3-2*u);"
                        f"const fx=k0.x+(k1.x-k0.x)*u,fy=k0.y+(k1.y-k0.y)*u;"
                        f"const z=k0.zoom+(k1.zoom-k0.zoom)*u,pt=k0.pitch+(k1.pitch-k0.pitch)*u;"
                        f"const hdg=(k0.heading||0)+((k1.heading||0)-(k0.heading||0))*u;"
                        f"const tx=ax-fx*{bw},ty=ay-fy*{bh};"
                        f'if(camEl)camEl.style.transform="rotateX("+pt.toFixed(2)+"deg) rotateZ("+hdg.toFixed(2)+"deg) scale("+z.toFixed(4)+") translate("+tx.toFixed(1)+"px,"+ty.toFixed(1)+"px)";'
                        f"const ps=(1/Math.pow(z,0.72)).toFixed(3);"
                        f'pinEls.forEach(pe=>{{if(pe)pe.style.transform="scale("+ps+")";}});'
                        f'if(telEl){{const alt=Math.max(36,Math.round(320/z));telEl.textContent="ALT "+alt+" KM · PITCH "+pt.toFixed(1)+"° · HDG "+hdg.toFixed(1)+"°";}}}};'
                        f'upd();tl.to(st,{{t:{round(b - a, 3)},duration:{round(b - a, 3)},ease:"none",onUpdate:upd}},{a});}})();'
                    )
                elif isinstance(cam, dict):
                    cf = cam.get("from", [0.5, 0.5, 1.0, 0.0])
                    ct = cam.get("to", cf)
                    target_y = num(cam.get("anchor_y", 0.58))
                    extra_motion.append(
                        f'(function(){{const camEl=document.getElementById("{cam_id}");const telEl=document.getElementById("{tel_r_id}");'
                        f"const st={{p:0}};const fx0={num(cf[0])},fy0={num(cf[1])},z0={num(cf[2])},pt0={num(cf[3])};"
                        f"const fx1={num(ct[0])},fy1={num(ct[1])},z1={num(ct[2])},pt1={num(ct[3])};"
                        f'const ax={bw}*0.5,ay={bh}*{target_y};if(camEl)camEl.style.transformOrigin=ax+"px "+ay+"px";'
                        f"const upd=()=>{{const e=st.p;const fx=fx0+(fx1-fx0)*e,fy=fy0+(fy1-fy0)*e,z=z0+(z1-z0)*e,pt=pt0+(pt1-pt0)*e;"
                        f"const tx=ax-fx*{bw},ty=ay-fy*{bh};"
                        f'if(camEl)camEl.style.transform="rotateX("+pt.toFixed(2)+"deg) scale("+z.toFixed(4)+") translate("+tx.toFixed(1)+"px,"+ty.toFixed(1)+"px)";'
                        f'if(telEl){{const alt=Math.max(45,Math.round(420/z));telEl.textContent="ALT "+alt+" KM · PITCH "+pt.toFixed(1)+"°";}}}};'
                        f'upd();tl.to(st,{{p:1,duration:{max(0.3, round(b - a, 3))},ease:"power1.inOut",onUpdate:upd}},{a});}})();'
                    )
                banners_list = element.get("banners", [])
                if banners_list:
                    b_nodes = []
                    for idx, bn in enumerate(banners_list):
                        bid = f"{eid}-bn-{idx}"
                        b_sub = html.escape(str(bn.get("sub", "")))
                        b_tit = html.escape(str(bn.get("title", "")))
                        bs, be = a + num(bn["start"]), a + num(bn["end"])
                        is_f0_banner = start <= 0.05 and bs <= 0.05
                        b_nodes.append(
                            f'<div id="{bid}" class="sat-route-banner" style="opacity:{"1" if is_f0_banner else "0"}"><small>{b_sub}</small>{b_tit}</div>'
                        )
                        if is_f0_banner:
                            extra_motion.append(
                                f'tl.fromTo("#{bid}",{{y:0,scale:0.97,opacity:1}},{{y:0,scale:1,opacity:1,duration:0.22,ease:"power2.out"}},0);'
                            )
                        else:
                            extra_motion.append(
                                f'tl.fromTo("#{bid}",{{y:-14,opacity:0}},{{y:0,opacity:1,duration:0.25,ease:"power2.out"}},{bs});'
                            )
                        if be < b - 0.15:
                            extra_motion.append(
                                f'tl.to("#{bid}",{{opacity:0,y:-10,duration:0.2}},{be});'
                            )
                    banner_html = "".join(b_nodes)
                else:
                    banner_html = (
                        f'<div class="sat-route-banner"><small>{banner_sub}</small>{banner}</div>'
                        if banner
                        else ""
                    )
                svg_m = f'<svg class="sat-svg" viewBox="0 0 {bw} {bh}">{"".join(svg_paths)}{"".join(plane_nodes)}</svg>'
                snap_svg = (
                    f'<svg class="sat-svg" viewBox="0 0 {bw} {bh}">{"".join(snap_paths)}</svg>'
                )
                hud_m = (
                    '<div class="sat-vignette"></div>'
                    '<div class="sat-hud-corners"><i></i><i></i><i></i><i></i></div>'
                    f'<div class="sat-telemetry"><span>{tel_l}</span><span id="{tel_r_id}">{tel_r}</span></div>'
                    f"{banner_html}"
                )
                markup = f'<div class="sat-wrap"><div class="sat-viewport"><div id="{cam_id}" class="sat-cam"><img class="sat-img" src="{src}" alt="">{svg_m}{"".join(arc_tags)}{"".join(pin_nodes)}</div></div>{hud_m}</div>'
                snap_markup = f'<div class="sat-wrap"><img class="sat-img" src="{src}" alt="">{hud_m}{snap_svg}{"".join(snap_pins)}</div>'
            elif kind == "ticket-card":
                tone = element.get("tone", "cheap")
                cls = "tkt-card tkt-expensive" if tone == "expensive" else "tkt-card tkt-cheap"
                dt = html.escape(str(element.get("depart_time", "08:00")))
                at = html.escape(str(element.get("arrive_time", "10:00")))
                orig = html.escape(str(element.get("origin", "")))
                dst = html.escape(str(element.get("dest", "")))
                dur = html.escape(str(element.get("duration", "")))
                price = html.escape(str(element.get("price", "")))
                tag = (
                    f'<span class="tkt-tag">{html.escape(str(element["tag"]))}</span>'
                    if element.get("tag")
                    else ""
                )
                carrier = html.escape(str(element.get("carrier", "")))
                badge = (
                    f'<span class="tkt-badge">{html.escape(str(element["badge"]))}</span>'
                    if element.get("badge")
                    else ""
                )
                markup = (
                    f'<div class="{cls}">'
                    '<div class="tkt-main">'
                    f'<div class="tkt-col"><span class="tkt-time">{dt}</span><span class="tkt-place">{orig}</span></div>'
                    f'<div class="tkt-mid"><span class="tkt-dur">{dur}</span><div class="tkt-arrow"></div></div>'
                    f'<div class="tkt-col right"><span class="tkt-time">{at}</span><span class="tkt-place">{dst}</span></div>'
                    f'<div class="tkt-price-box"><div class="tkt-price">{price}</div>{tag}</div>'
                    "</div>"
                    f'<div class="tkt-foot"><span>{carrier}</span>{badge}</div>'
                    "</div>"
                )
                snap_markup = markup
                record["type"] = "text"
                record["text"] = f"{orig}→{dst} {price}"
            elif kind == "pip-card":
                src = media(element["asset"])
                if not thumb_src:
                    thumb_src = asset_map[element["asset"]]["path"]
                record["asset_id"] = element["asset"]
                cap = (
                    f'<div class="pip-cap">{html.escape(str(element["caption"]))}</div>'
                    if element.get("caption")
                    else ""
                )
                markup = (
                    f'<div class="pip-card"><img class="pip-img" src="{src}" alt="">{cap}</div>'
                )
                snap_markup = markup
            elif kind == "price-summary":
                lbl = html.escape(str(element.get("label", "全程大交通仅需")))
                val = html.escape(str(element.get("total", "¥350")))
                save = (
                    f'<div class="psummary-save">{html.escape(str(element["save"]))}</div>'
                    if element.get("save")
                    else ""
                )
                markup = f'<div class="psummary-card"><div class="psummary-k">{lbl}</div><div class="psummary-v">{val}</div>{save}</div>'
                snap_markup = markup
                record["type"] = "text"
                record["text"] = f"{lbl} {val}"
            elif kind == "city-rings":
                rings = element.get("rings", [])
                if len(rings) < 2:
                    raise ValueError(f"{eid}: city-rings needs at least 2 rings")
                n_r = len(rings)
                default_cols = ("#DC2626", "#EA580C", "#D97706", "#059669", "#2563EB", "#7C3AED")
                cx, cy = 360, 360
                svg_els = []
                # Draw outermost ring first so inner rings sit cleanly on top
                for idx in range(n_r - 1, -1, -1):
                    r_item = rings[idx]
                    col = html.escape(
                        str(r_item.get("color", default_cols[idx % len(default_cols)]))
                    )
                    rad = round(84 + idx * ((330 - 84) / max(1, n_r - 1)), 1)
                    rid = f"{eid}-ring-{idx}"
                    lbl_y = round(cy - rad + (30 if idx > 0 else 8), 1)
                    svg_els.append(
                        f'<g id="{rid}" data-layout-ignore style="transform-origin:{cx}px {cy}px;opacity:0">'
                        f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="{col}" fill-opacity="0.22" stroke="{col}" stroke-width="5"/>'
                        f'<rect x="{cx - 66}" y="{lbl_y - 20}" width="132" height="36" rx="18" fill="{col}"/>'
                        f'<text data-layout-ignore x="{cx}" y="{lbl_y + 5}" text-anchor="middle" fill="#FFFFFF" font-size="22" font-weight="800" font-family="-apple-system,PingFang SC,sans-serif">{html.escape(str(r_item["name"]))}</text>'
                        "</g>"
                    )
                cfg_r = js({"eid": eid, "rings": rings, "cols": list(default_cols)})
                first_r = rings[0]
                first_col = html.escape(str(first_r.get("color", default_cols[0])))
                first_spots = "".join(
                    f'<span class="rings-spot-pill">{html.escape(str(sp["name"]))}<small>{html.escape(str(sp.get("price", "")))}</small></span>'
                    for sp in first_r.get("spots", [])
                )
                detail_id = f"{eid}-detail"
                markup = (
                    f'<div class="rings-wrap">'
                    f'<div class="rings-svg-box"><svg class="rings-svg" viewBox="0 0 720 720">{"".join(svg_els)}</svg></div>'
                    f'<div id="{detail_id}" class="rings-detail">'
                    f'<div class="rings-d-head"><span id="{eid}-dbadge" class="rings-d-badge" style="background:{first_col}">{html.escape(str(first_r["name"]))}</span>'
                    f'<span id="{eid}-dtitle" class="rings-d-title">{html.escape(str(first_r.get("title", "")))}</span>'
                    f'<span id="{eid}-dstay" class="rings-d-stay">{html.escape(str(first_r.get("stay", "")))}</span></div>'
                    f'<div id="{eid}-dspots" class="rings-d-spots">{first_spots}</div>'
                    f'<div id="{eid}-dtip" class="rings-d-tip">{html.escape(str(first_r.get("tip", "")))}</div>'
                    "</div></div>"
                )
                snap_markup = markup
                rings_js = f"""
(function(){{
  const cfg = {cfg_r};
  const rings = cfg.rings;
  const cols = cfg.cols;
  const badgeEl = document.getElementById(cfg.eid + "-dbadge");
  const titleEl = document.getElementById(cfg.eid + "-dtitle");
  const stayEl = document.getElementById(cfg.eid + "-dstay");
  const spotsEl = document.getElementById(cfg.eid + "-dspots");
  const tipEl = document.getElementById(cfg.eid + "-dtip");
  const detailEl = document.getElementById(cfg.eid + "-detail");
  const rEls = rings.map((_, i) => document.getElementById(cfg.eid + "-ring-" + i));
  const esc = s => String(s || "").replace(/[&<>]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;"}}[c]));
  const st = {{ t: 0 }};
  const dur = {round(b - a, 3)};
  const stepDur = dur / rings.length;
  function upd() {{
    const t = st.t;
    let active = 0;
    for (let i = 0; i < rings.length; i++) {{
      const sT = rings[i].start !== undefined ? rings[i].start : i * stepDur;
      if (t >= sT) active = i;
    }}
    for (let i = 0; i < rings.length; i++) {{
      const el = rEls[i];
      if (!el) continue;
      const sT = rings[i].start !== undefined ? rings[i].start : i * stepDur;
      if (t < sT) {{
        el.style.opacity = "0";
        el.style.transform = "scale(0.65)";
      }} else {{
        const p = Math.min(1, (t - sT) / 0.35);
        const ease = 1 - Math.pow(1 - p, 3);
        const sc = 0.72 + 0.28 * ease + (i === active ? 0.03 : 0);
        el.style.opacity = i === active ? "1" : "0.52";
        el.style.transform = "scale(" + sc.toFixed(3) + ")";
      }}
    }}
    const r = rings[active];
    const col = r.color || cols[active % cols.length];
    if (badgeEl) {{ badgeEl.textContent = r.name || ""; badgeEl.style.background = col; }}
    if (titleEl) titleEl.textContent = r.title || "";
    if (stayEl) stayEl.textContent = r.stay || "";
    if (detailEl) detailEl.style.borderColor = col;
    if (spotsEl) {{
      spotsEl.innerHTML = (r.spots || []).map(sp =>
        '<span class="rings-spot-pill">' + esc(sp.name) + '<small>' + esc(sp.price || "") + '</small></span>'
      ).join("");
    }}
    if (tipEl) tipEl.textContent = r.tip || "";
  }}
  upd();
  tl.to(st, {{ t: dur, duration: dur, ease: "none", onUpdate: upd }}, {a});
}})();
"""
                extra_motion.append(rings_js)
                record["type"] = "text"
                record["text"] = " · ".join(str(r.get("name", "")) for r in rings)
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
            # Frame-0 rule: opening visual anchors & titles (including 3D globe-route containing #gintro!) must be opacity:1 at t=0.00s
            is_frame0_anchor = (
                start <= 0.05
                and a <= 0.05
                and kind
                in ("text", "globe-route", "sat-flight-map", "city-rings", "photo", "route-map")
            )
            if move in ("none", "typewriter", "ken-burns") or is_frame0_anchor:
                motion.append(
                    f"tl.fromTo({target},{{scale:1,rotation:{rotation},opacity:1}},{{scale:1,rotation:{rotation},opacity:1,duration:0.20,ease:'power2.out'}},{a});"
                )
            elif move == "snap":
                motion.append(
                    f"tl.fromTo({target},{{scale:0.9,y:16,rotation:{rotation - 3},opacity:0}},{{scale:1,y:0,rotation:{rotation},opacity:1,duration:0.14,ease:'back.out(1.6)'}},{a});"
                )
            elif move == "drop":
                motion.append(
                    f"tl.fromTo({target},{{scale:1.18,y:-40,rotation:{rotation + 4},opacity:0}},{{scale:1,y:0,rotation:{rotation},opacity:1,duration:0.18,ease:'power3.out'}},{a});"
                )
            elif move == "fade":
                motion.append(
                    f"tl.fromTo({target},{{opacity:0,rotation:{rotation}}},{{opacity:1,rotation:{rotation},duration:0.22,ease:'power2.out'}},{a});"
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
                    f"tl.fromTo({target},{{x:{dx},y:{dy},scale:{scale},rotation:{rotation - 2},opacity:0}},{{x:0,y:0,scale:1,rotation:{rotation},opacity:1,duration:0.20,ease:'power3.out'}},{a});"
                )
            motion.extend(extra_motion)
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

    caption_style = recipe.get("caption_style", "caption")
    if caption_style not in ("caption", "caption-cinema", "caption-clean", "caption-douyin"):
        raise ValueError(f"unsupported caption_style: {caption_style}")
    caption_cls = "caption" if caption_style == "caption" else f"caption {caption_style}"
    caption_nodes = []
    for i, c in enumerate(recipe.get("captions", [])):
        eid = "caption-" + ident(c.get("id", "line" + str(i)))
        a, b = num(c["start"]), num(c["end"])
        box = c.get("box", [w * 0.08, h * 0.76, w * 0.84, 110])
        size = num(c.get("font_size", 40))
        placement = box_style(box).replace(";height:", ";min-height:")
        caption_nodes.append(
            f'<div id="{eid}" class="clip" data-start="{a}" data-duration="{b - a}" style="{placement}" data-layout-allow-overlap><div class="caption-wrap"><div class="{caption_cls}" style="font-size:{size}px">{text(c["text"])}</div></div></div>'
        )
        manifest["events"].append(
            {"id": eid, "type": "text", "start": a, "end": b, "text": c["text"]}
        )
    if caption_nodes:
        write_scene("captions", caption_nodes, [])
        hosts.append(
            f'<div id="captions" class="clip" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{total}" data-width="{w}" data-height="{h}" data-track-index="8" data-track-kind="captions" style="z-index:8"></div>'
        )

    # Reusable short-video Like / Save / Follow CTA outro dock in the final ~2.5s (sits cleanly below y=0.76h captions)
    cta_html = render_cta_bar_html(
        recipe, default_prompt="点赞收藏，攻略随时翻看", floating=True, compact=True, bottom_px=34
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
    root_bg = (
        "#0B0D10"
        if recipe.get("mechanism")
        in (
            "budget-transit",
            "globe-budget",
            "city-guide",
            "city-rings",
            "cinema-vlog",
            "magazine-cover",
            "retro-rec",
        )
        else colors["paper"]
    )
    page = template(
        "root.html",
        {
            "__WIDTH__": w,
            "__HEIGHT__": h,
            "__TITLE__": html.escape(str(manifest["title"])),
            "__BACKGROUND__": root_bg,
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
        + "\n\n模板：旅行手账（travel-journal）、电影感旅拍（cinema-vlog）与九宫格碎片卡点（fragment-grid）HTML/GSAP/HyperFrames 工程。字体：按本次环境配置复制，来源与许可见 font-resolution.json 及 assets 目录。音效来源与 CC0 说明见 SFX-CREDITS.md。\n",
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
    with tempfile.TemporaryDirectory(prefix=".travel-html-build-", dir=project.parent) as temp:
        result = compile_to(recipe, config.parent, Path(temp))
        shutil.move(str(Path(temp)), str(project))
    result["project"] = str(project)
    return result
