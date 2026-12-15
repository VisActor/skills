"""Editable travel HTML typography, transitions and action-bound bundled sound."""

from __future__ import annotations

import copy
import html
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS = {"display": "Display", "reading": "Reading", "playful": "Playful", "serif": "Serif"}
ROLES = {
    "title": "playful",
    "quote": "reading",
    "note": "reading",
    "bubble": "display",
    "caption": "serif",
}

VALID_TRANSITIONS = (
    "paper",
    "page-turn",
    "torn-paper",
    "camera-roll",
    "crossfade",
    "film-wipe",
    "zoom-cut",
    "shutter-flash",
    "curtain-wipe",
    "film-slide",
    "film-roll-x",
    "blinds-wipe",
    "none",
)
TEXT_STYLES = (
    "heading",
    "big",
    "title",
    "title-cinema",
    "backdrop-word",
    "mag-subtitle",
    "doodle-note",
    "dv-stamp",
    "triptych-quote",
    "gazette-headline",
    "gazette-kicker",
    "quote",
    "note",
    "bubble",
    "stamp",
    "ticket",
    "cinema-meta",
    "small",
)


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("packaging values must be finite numbers")
    return value


def transition_plan(recipe):
    scenes = recipe["scenes"]
    total = scenes[-1]["end"]
    plan = []
    default = recipe.get("transitions", {}).get("style", "crossfade")
    if default not in VALID_TRANSITIONS:
        raise ValueError(f"transition style must be one of {', '.join(VALID_TRANSITIONS)}")
    for i, scene in enumerate(scenes[1:]):
        opts = scene.get("transition", {})
        style = opts.get("style", default)
        if style not in VALID_TRANSITIONS:
            raise ValueError(f"transition style must be one of {', '.join(VALID_TRANSITIONS)}")
        if style == "none":
            continue
        default_dur = {
            "camera-roll": 0.52,
            "zoom-cut": 0.26,
            "crossfade": 0.42,
            "film-wipe": 0.48,
            "shutter-flash": 0.24,
            "curtain-wipe": 0.50,
            "film-slide": 0.40,
            "film-roll-x": 0.42,
            "blinds-wipe": 0.46,
        }.get(style, 0.72)
        requested = number(opts.get("duration", default_dur))
        if requested <= 0:
            raise ValueError("transition duration must be positive")
        previous = scenes[i]
        d = min(
            requested,
            (previous["end"] - previous["start"]) * 0.48,
            (scene["end"] - scene["start"]) * 0.48,
        )
        cut = scene["start"]
        a = cut - d / 2
        plan.append(
            dict(
                id=f"wipe-{i}",
                style=style,
                start=a,
                end=min(total, a + d),
                cut=cut,
                prev_id=previous["id"],
                next_id=scene["id"],
            )
        )
    return plan


def prepare(recipe):
    """Materialize real sound events; recompute generated cues on a portable rebuild."""
    result = copy.deepcopy(recipe)
    result["audio"] = [a for a in result.get("audio", []) if not a.get("packaging_generated")]
    result["assets"] = {
        k: v for k, v in result.get("assets", {}).items() if not v.get("packaging_generated")
    }
    options = result.get("sfx", {})
    if not isinstance(options, dict):
        raise ValueError("sfx must be an object")
    enabled = options.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("sfx.enabled must be boolean")
    if not enabled or result.get("sound_mode") == "silent":
        return result
    plan = transition_plan(result)
    total = result["scenes"][-1]["end"]
    cues = []
    for item in plan:
        if item["style"] in ("paper", "page-turn", "torn-paper"):
            cues.append((item["start"], "paper-turn", item["id"]))
        elif item["style"] == "camera-roll":
            cues.append((item["start"], "paper-turn", item["id"]))
            cues.append((item["cut"], "click", item["id"]))
        elif item["style"] in (
            "zoom-cut",
            "film-wipe",
            "shutter-flash",
            "curtain-wipe",
            "film-slide",
            "film-roll-x",
            "blinds-wipe",
        ):
            cues.append((item["cut"], "click", item["id"]))
    for scene in result["scenes"]:
        for e in scene.get("elements", []):
            if e.get("sound", "auto") == "none":
                continue
            if e.get("sound", "auto") not in ("auto", "none", "click", "paper-turn"):
                raise ValueError("element.sound must be auto, none, click or paper-turn")
            a = scene["start"] + e.get("start", 0)
            end = scene["start"] + e.get("end", scene["end"] - scene["start"])
            trigger = scene["id"] + "-" + e["id"]
            if e.get("sound") in ("click", "paper-turn"):
                cues.append((a, e["sound"], trigger))
                continue
            if e["type"] in ("photo", "cutout", "detail", "grid"):
                if e.get("motion") == "ken-burns":
                    continue
                covered = any(p["start"] <= a < p["end"] for p in plan)
                if not covered and e.get("motion", "rise") not in ("none", "ken-burns"):
                    cues.append((a, "paper-turn", trigger))
                landing = a + (0.28 if e.get("motion", "rise") not in ("none", "ken-burns") else 0)
                if covered:
                    landing = max(
                        landing, next(p["end"] for p in plan if p["start"] <= a < p["end"])
                    )
                if landing < end:
                    cues.append((landing, "click", trigger))
            elif e["type"] == "text" and e.get("motion") == "typewriter":
                reveal = number(e.get("reveal_duration", 0.8))
                if options.get("typing", True):
                    for j in range(4):
                        t = a + j * reveal / 4
                        if t < end:
                            cues.append((t, "click", trigger))
            elif e["type"] == "text" and e.get("style") in (
                "bubble",
                "note",
                "quote",
                "stamp",
                "ticket",
            ):
                cues.append((a + 0.12, "click", trigger))
    last = {}
    durations = {"paper-turn": 0.34, "click": 0.17}
    for t, kind, trigger in sorted(cues):
        if t >= total or t - last.get(kind, -100) < (0.20 if kind == "paper-turn" else 0.10):
            continue
        gain = number(
            options.get(
                "paper_gain" if kind == "paper-turn" else "click_gain",
                0.28 if kind == "paper-turn" else 0.20,
            )
        )
        if not 0 <= gain <= 1:
            raise ValueError("sfx gains must be between zero and one")
        if gain == 0:
            continue
        aid = "packaging-" + kind
        if aid in result["assets"] and not result["assets"][aid].get("packaging_generated"):
            raise ValueError("reserved asset ID: " + aid)
        result["assets"][aid] = {
            "kind": "audio",
            "role": "sfx",
            "path": str(ROOT / "assets/audio" / ("scrapbook-" + kind + ".wav")),
            "source": "Bundled CC0 sound; see assets/audio/SFX-CREDITS.md",
            "packaging_generated": True,
        }
        result["audio"].append(
            {
                "id": f"packaging-{len(result['audio'])}",
                "asset": aid,
                "role": "sfx",
                "start": round(t, 6),
                "end": round(min(total, t + durations[kind]), 6),
                "gain": gain,
                "trigger_event": trigger,
                "cue": kind,
                "packaging_generated": True,
            }
        )
        last[kind] = t
    return result


def typography(recipe, asset_map):
    configured = recipe.get("font_roles")
    if configured is not None:
        if set(configured) != set(ROLES):
            raise ValueError("configure all five semantic font roles from the environment")
        rules = []
        variables = []
        for role, faces in configured.items():
            family = "Travel-" + role
            variables.append("--font-" + role + ":" + family)
            if not faces:
                raise ValueError("font role needs actual font files: " + role)
            for face in faces:
                aid = face["asset"]
                if aid not in asset_map or asset_map[aid]["kind"] != "font":
                    raise ValueError("missing environment font asset")
                url = asset_map[aid]["path"]
                weight = face.get("weight", "400")
                style = face.get("style", "normal")
                unicode_range = face.get("unicodeRange", "")
                if any(c in str(weight) + style + unicode_range for c in "{};"):
                    raise ValueError("invalid font CSS metadata")
                extra = ";unicode-range:" + unicode_range if unicode_range else ""
                rules.append(
                    f'@font-face{{font-family:{family};src:url("{url}");font-weight:{weight};font-style:{style}{extra}}}'
                )
        return "".join(rules) + "#root{" + ";".join(variables) + "}"
    raise ValueError(
        "HTML travel renderer requires environment font_roles; use prepare_video.py with --font-config"
    )


def markup(element, eid, a, b):
    """Text stays authored in HTML; every reveal state is a paused timeline set."""
    style = element.get("style", "heading")
    if style not in TEXT_STYLES:
        raise ValueError("unsupported text role: " + style)
    default_role = {
        "heading": "title",
        "big": "title",
        "title": "title",
        "title-cinema": "title",
        "backdrop-word": "bubble",
        "mag-subtitle": "caption",
        "doodle-note": "note",
        "dv-stamp": "bubble",
        "triptych-quote": "caption",
        "gazette-headline": "title",
        "gazette-kicker": "caption",
        "quote": "quote",
        "note": "note",
        "bubble": "bubble",
        "stamp": "bubble",
        "ticket": "note",
        "cinema-meta": "caption",
        "small": "note",
    }[style]
    role = element.get("font_role", default_role)
    if role not in ROLES:
        raise ValueError("unknown font_role")
    content = element["text"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("text must be nonempty")
    size = ""
    if "font_size" in element:
        n = number(element["font_size"])
        if n <= 0:
            raise ValueError("font_size must be positive")
        size = f"font-size:{n}px;"
    classes = [style]
    tweens = []
    if style == "bubble":
        variant = element.get("bubble_variant", "rounded")
        tail = element.get("tail", "none" if variant == "glass" else "left")
        if variant not in ("rounded", "pixel", "label", "ribbon", "glass") or tail not in (
            "left",
            "right",
            "none",
        ):
            raise ValueError("invalid bubble variant or tail")
        classes += ["bubble-" + variant, "tail-" + tail]
    if style == "note":
        variant = element.get("note_variant", "torn")
        if variant not in ("torn", "tape"):
            raise ValueError("note_variant must be torn or tape")
        classes.append("note-" + variant)
    align = element.get("align", "center")
    valign = element.get("valign", "center")
    if align not in ("left", "center", "right") or valign not in ("top", "center", "bottom"):
        raise ValueError("invalid text align or valign")
    slot_classes = f"text-slot align-{align} valign-{valign}"
    if element.get("motion") == "typewriter":
        reveal = number(element.get("reveal_duration", 0.8))
        if reveal <= 0 or reveal > b - a - 0.20:
            raise ValueError(
                "typewriter needs positive reveal_duration and at least .20s of final hold"
            )
        chars = [c for c in content if c != "\n"]
        step = reveal / max(1, len(chars))
        parts = []
        i = 0
        for c in content:
            if c == "\n":
                parts.append("<br>")
                continue
            cid = eid + "-char-" + str(i)
            cursor = cid + "-cursor"
            t = a + i * step
            parts.append(
                f'<span id="{cid}" class="type-char">{html.escape(c)}<i id="{cursor}" class="type-cursor"></i></span>'
            )
            tweens.append(
                f'tl.set("#{cid}",{{opacity:1}},{t});tl.set("#{cursor}",{{opacity:1}},{t});tl.set("#{cursor}",{{opacity:0}},{t + step});'
            )
            i += 1
        if i:
            for j in range(4):
                t = a + reveal + j * 0.20
                if t < b - 0.1:
                    tweens.append(f'tl.set("#{cursor}",{{opacity:{1 if j % 2 == 0 else 0}}},{t});')
            tweens.append(f'tl.set("#{cursor}",{{opacity:0}},{min(b - 0.01, a + reveal + 0.8)});')
        body = "".join(parts)
    else:
        body = html.escape(content).replace("\n", "<br>")
    return (
        f'<div class="{slot_classes}"><div class="{" ".join(classes)}" style="{size}font-family:var(--font-{role})">{body}</div></div>',
        "".join(tweens),
    )


def _ios_switcher_markup(eid, w, h, prev_html, next_html, thumb_src):
    top_h, bot_h = 340, 340
    card_h = h + top_h + bot_h
    ox, oy = w / 2, top_h + h / 2
    thumb = (
        f'<img class="ios-cam-thumb" src="{html.escape(thumb_src, quote=True)}" alt="">'
        if thumb_src
        else '<div class="ios-cam-thumb"></div>'
    )
    app_colors = (
        "#5AC8FA",
        "#34C759",
        "#FF9500",
        "#AF52DE",
        "#FF2D55",
        "#5856D6",
        "#FFCC00",
        "#30B0C7",
        "#64D2FF",
        "#32ADE6",
        "#FF6482",
        "#BF5AF2",
        "#FFD60A",
        "#30D158",
        "#0A84FF",
        "#FF9F0A",
    )
    tiles = "".join(f'<i style="background:{c}"></i>' for c in app_colors)
    flash_svg = (
        '<svg width="52" height="52" viewBox="0 0 52 52" fill="none">'
        '<circle cx="26" cy="26" r="23" stroke="#FFFFFFCC" stroke-width="2.5"/>'
        '<path d="M28 13L18 28H26L24 39L34 24H26L28 13Z" stroke="#FFFFFF" stroke-width="2.4" stroke-linejoin="round"/>'
        '<line x1="13" y1="13" x2="39" y2="39" stroke="#FFFFFF" stroke-width="2.5"/></svg>'
    )
    flip_svg = (
        '<svg width="52" height="52" viewBox="0 0 52 52" fill="none">'
        '<path d="M15 23C16.5 17.2 21.8 13 28 13C33.2 13 37.7 16 39.8 20.5" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>'
        '<polyline points="40,14 40.5,21 33.5,20.5" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M37 29C35.5 34.8 30.2 39 24 39C18.8 39 14.3 36 12.2 31.5" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>'
        '<polyline points="12,38 11.5,31 18.5,31.5" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    back_svg = (
        '<svg width="36" height="48" viewBox="0 0 36 48" fill="none">'
        '<polyline points="26,8 10,24 26,40" stroke="#007AFF" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    share_svg = (
        '<svg width="46" height="46" viewBox="0 0 46 46" fill="none">'
        '<path d="M23 29V9M23 9L16 16M23 9L30 16" stroke="#007AFF" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M13 21H10C8.3 21 7 22.3 7 24V36C7 37.7 8.3 39 10 39H36C37.7 39 39 37.7 39 36V24C39 22.3 37.7 21 36 21H33" stroke="#007AFF" stroke-width="3.2" stroke-linecap="round"/></svg>'
    )
    heart_svg = (
        '<svg width="46" height="46" viewBox="0 0 46 46" fill="none">'
        '<path d="M23 38C23 38 8 28.2 8 17.5C8 12.8 11.7 9 16.3 9C19.2 9 21.7 10.5 23 12.8C24.3 10.5 26.8 9 29.7 9C34.3 9 38 12.8 38 17.5C38 28.2 23 38 23 38Z" stroke="#007AFF" stroke-width="3.2" stroke-linejoin="round"/></svg>'
    )
    info_svg = (
        '<svg width="46" height="46" viewBox="0 0 46 46" fill="none">'
        '<circle cx="23" cy="23" r="16" stroke="#007AFF" stroke-width="3.2"/>'
        '<line x1="23" y1="21" x2="23" y2="31" stroke="#007AFF" stroke-width="3.4" stroke-linecap="round"/>'
        '<circle cx="23" cy="15" r="2.2" fill="#007AFF"/></svg>'
    )
    trash_svg = (
        '<svg width="46" height="46" viewBox="0 0 46 46" fill="none">'
        '<path d="M11 14H35M18 14V10H28V14M14 14L16 38H30L32 14" stroke="#007AFF" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    return (
        f'<div class="ios-switcher-bg" data-layout-ignore><div class="ios-springboard">{tiles}</div></div>'
        f'<div id="{eid}-photos" class="ios-card ios-photos" data-layout-ignore style="width:{w}px;height:{card_h}px;top:{-top_h}px;transform-origin:{ox}px {oy}px">'
        f'<div class="ios-photos-top"><div class="ios-photos-nav">{back_svg}</div><div class="ios-photos-pad"></div></div>'
        f'<div class="ios-scene-stage" style="width:{w}px;height:{h}px">{next_html}</div>'
        f'<div class="ios-photos-bot"><div class="ios-photos-pad"></div>'
        f'<div class="ios-photos-bar">{share_svg}{heart_svg}{info_svg}{trash_svg}</div></div></div>'
        f'<div id="{eid}-camera" class="ios-card ios-camera" data-layout-ignore style="width:{w}px;height:{card_h}px;top:{-top_h}px;transform-origin:{ox}px {oy}px">'
        f'<div class="ios-cam-top">{flash_svg}<span class="ios-cam-time">00:00:00</span><span class="ios-cam-fps">4K · 30</span></div>'
        f'<div class="ios-scene-stage" style="width:{w}px;height:{h}px">{prev_html}'
        f'<div id="{eid}-hud" class="ios-vf-hud">'
        f'<div class="ios-zoom-row"><span>.5</span><span class="ios-zoom-on">1×</span><span>2</span></div>'
        f'<div class="ios-mode-row"><span>SLO-MO</span><span>CINEMATIC</span><span class="ios-mode-on">VIDEO</span><span>PHOTO</span><span>PORTRAIT</span></div>'
        f"</div></div>"
        f'<div class="ios-cam-bot"><div class="ios-cam-controls">{thumb}'
        f'<div class="ios-shutter"><div class="ios-shutter-red"></div></div>'
        f'<div class="ios-flip-btn">{flip_svg}</div></div>'
        f'<div class="ios-home-bar"></div></div></div>'
    )


def transition_nodes(plan, w, h, colors, snapshots=None):
    snapshots = snapshots or {}
    nodes = []
    motion = []
    events = []
    for i, p in enumerate(plan):
        a, cut, b = p["start"], p["cut"], p["end"]
        d = b - a
        eid = p["id"]
        kind = p["style"]
        prev_snap = snapshots.get(p.get("prev_id"), {})
        next_snap = snapshots.get(p.get("next_id"), {})
        prev_html = prev_snap.get("end_html", '<div class="bg"></div>')
        next_html = next_snap.get("start_html", '<div class="bg"></div>')
        if kind == "paper":
            parts = []
            for j in range(6):
                cid = f"{eid}-strip-{j}"
                color = [colors["pink"], "#FFF6DE", colors["green"]][j % 3]
                parts.append(
                    f'<div id="{cid}" class="sheet" style="left:{j * w / 6 - 8}px;width:{w / 6 + 16}px;background:{color}"></div>'
                )
                delay = j * d * 0.018
                motion.append(
                    f'tl.fromTo("#{cid}",{{y:{h + 40}}},{{y:0,duration:{d * 0.32},ease:"power2.out"}},{a + delay});tl.to("#{cid}",{{y:{-h - 40},duration:{d * 0.40},ease:"power2.in"}},{cut + delay});'
                )
            content = "".join(parts)
        elif kind == "page-turn":
            cid = eid + "-sheet"
            content = f'<div id="{cid}" class="sheet page-sheet" style="width:{w + 8}px"><div class="page-fold"></div></div>'
            motion.append(
                f'tl.fromTo("#{cid}",{{x:{w + 20},rotationY:0}},{{x:0,duration:{cut - a},ease:"power2.out"}},{a});tl.to("#{cid}",{{rotationY:108,x:{-w * 0.12},duration:{b - cut},ease:"power2.inOut"}},{cut});'
            )
        elif kind == "camera-roll":
            thumb_src = prev_snap.get("thumb_src", "")
            content = _ios_switcher_markup(eid, w, h, prev_html, next_html, thumb_src)
            t1 = a + d * 0.34
            t2 = a + d * 0.68
            motion.append(
                f'tl.fromTo("#{eid}-hud",{{opacity:0}},{{opacity:1,duration:{d * 0.14},ease:"power1.out"}},{a});'
                f'tl.fromTo("#{eid}-camera",{{x:0,y:0,scale:1,borderRadius:"0px"}},{{x:{w * 0.23},y:0,scale:0.56,borderRadius:"76px",duration:{t1 - a},ease:"power2.out"}},{a});'
                f'tl.to("#{eid}-camera",{{x:{w * 0.92},y:0,scale:0.56,duration:{t2 - t1},ease:"power2.inOut"}},{t1});'
                f'tl.to("#{eid}-camera",{{x:{w * 1.22},y:0,scale:0.64,duration:{b - t2},ease:"power2.in"}},{t2});'
                f'tl.fromTo("#{eid}-photos",{{x:{-w * 0.52},y:0,scale:0.54,borderRadius:"76px"}},{{x:{-w * 0.23},y:0,scale:0.55,borderRadius:"76px",duration:{t1 - a},ease:"power2.out"}},{a});'
                f'tl.to("#{eid}-photos",{{x:0,y:0,scale:0.60,duration:{t2 - t1},ease:"power2.inOut"}},{t1});'
                f'tl.to("#{eid}-photos",{{x:0,y:0,scale:1,borderRadius:"0px",duration:{b - t2},ease:"power3.inOut"}},{t2});'
            )
        elif kind == "crossfade":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore>{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-prev",{{opacity:1}},{{opacity:0,duration:{d},ease:"power1.inOut"}},{a});'
                f'tl.fromTo("#{eid}-next",{{opacity:0}},{{opacity:1,duration:{d},ease:"power1.inOut"}},{a});'
            )
        elif kind == "film-wipe":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore>{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-prev",{{x:0,opacity:1}},{{x:{-w * 0.22},opacity:0.45,duration:{d},ease:"power2.inOut"}},{a});'
                f'tl.fromTo("#{eid}-next",{{x:{w}}},{{x:0,duration:{d},ease:"power3.out"}},{a});'
            )
        elif kind == "zoom-cut":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore>{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-prev",{{scale:1,opacity:1}},{{scale:1.18,opacity:0,duration:{cut - a},ease:"power2.in"}},{a});'
                f'tl.fromTo("#{eid}-next",{{scale:0.88,opacity:0}},{{scale:1,opacity:1,duration:{b - cut},ease:"power2.out"}},{cut});'
            )
        elif kind == "shutter-flash":
            content = f'<div id="{eid}-blink" class="xfade-layer" data-layout-ignore style="background:#050608;opacity:0"></div>'
            motion.append(
                f'tl.fromTo("#{eid}-blink",{{opacity:0}},{{opacity:1,duration:{cut - a},ease:"power2.in"}},{a});'
                f'tl.to("#{eid}-blink",{{opacity:0,duration:{b - cut},ease:"power2.out"}},{cut});'
            )
        elif kind == "curtain-wipe":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore style="clip-path:inset(0 100% 0 0)">{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-next",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:{d},ease:"power3.inOut"}},{a});'
            )
        elif kind == "film-slide":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore style="border-top:16px solid #111316">{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-prev",{{y:0}},{{y:{-h},duration:{d},ease:"power3.inOut"}},{a});'
                f'tl.fromTo("#{eid}-next",{{y:{h}}},{{y:0,duration:{d},ease:"power3.inOut"}},{a});'
            )
        elif kind == "film-roll-x":
            content = (
                f'<div id="{eid}-prev" class="xfade-layer" data-layout-ignore>{prev_html}</div>'
                f'<div id="{eid}-next" class="xfade-layer" data-layout-ignore>{next_html}</div>'
            )
            motion.append(
                f'tl.fromTo("#{eid}-prev",{{x:0}},{{x:{-w},duration:{d},ease:"power3.inOut"}},{a});'
                f'tl.fromTo("#{eid}-next",{{x:{w}}},{{x:0,duration:{d},ease:"power3.inOut"}},{a});'
            )
        elif kind == "blinds-wipe":
            slats = []
            for j in range(6):
                cid = f"{eid}-slat-{j}"
                y0 = int(j * h / 6)
                sh = int(h / 6) + 2
                slats.append(
                    f'<div id="{cid}" class="xfade-layer" data-layout-ignore style="clip-path:inset({y0}px 0 {max(0, h - y0 - sh)}px 0)">{next_html}</div>'
                )
                delay = j * d * 0.06
                motion.append(
                    f'tl.fromTo("#{cid}",{{x:{w if j % 2 == 0 else -w}}},{{x:0,duration:{d * 0.64},ease:"power3.out"}},{a + delay});'
                )
            content = f'<div class="xfade-layer" data-layout-ignore>{prev_html}</div>' + "".join(
                slats
            )
        else:
            parts = []
            for j in range(2):
                cid = f"{eid}-half-{j}"
                parts.append(
                    f'<div id="{cid}" class="sheet tear-half tear-{j}" style="left:{0 if j == 0 else w * 0.48}px;width:{w * 0.53}px"></div>'
                )
                motion.append(
                    f'tl.fromTo("#{cid}",{{y:{h + 40 if j == 0 else -h - 40}}},{{y:0,duration:{cut - a},ease:"power2.out"}},{a});tl.to("#{cid}",{{x:{-w if j == 0 else w},rotation:{-9 if j == 0 else 9},duration:{b - cut},ease:"power2.in"}},{cut});'
                )
            content = "".join(parts)
        nodes.append(
            f'<div id="{eid}" class="clip sheet-stage" data-layout-allow-occlusion data-start="{a}" data-duration="{d}" data-layout-allow-overlap data-layout-allow-overflow>{content}</div>'
        )
        events.append(
            {"id": eid, "type": "transition", "start": a, "end": b, "design": kind, "cut": cut}
        )
    css = (
        f"#root{{position:absolute;inset:0;overflow:hidden}}"
        f".sheet-stage{{position:absolute;inset:0;perspective:1400px}}"
        f".xfade-layer{{position:absolute;inset:0;width:{w}px;height:{h}px;overflow:hidden;will-change:transform,opacity}}"
        f".sheet{{position:absolute;top:-12px;height:calc(100% + 30px);background:#FFF6DE;box-shadow:10px 0 22px #25291E44}}"
        f".page-sheet{{left:-4px;transform-origin:left center;backface-visibility:hidden;background:linear-gradient(90deg,#F5E8CA,#FFF9EC 65%,#E4D7B9)}}"
        f".page-fold{{position:absolute;right:0;top:0;height:100%;width:8%;background:linear-gradient(90deg,transparent,#C7B78D55,#FFFDF2)}}"
        f".tear-half{{clip-path:polygon(0 0,97% 0,100% 9%,96% 18%,100% 28%,97% 43%,100% 58%,96% 74%,100% 89%,98% 100%,0 100%)}}"
        f".tear-1{{background:#F4EEDB}}"
        f".ios-switcher-bg{{position:absolute;inset:0;background:#0B0C10;overflow:hidden}}"
        f".ios-springboard{{position:absolute;inset:80px 70px;display:grid;grid-template-columns:repeat(4,1fr);gap:68px;filter:blur(36px);opacity:.38}}"
        f".ios-springboard i{{display:block;aspect-ratio:1;border-radius:36px}}"
        f".ios-card{{position:absolute;left:0;overflow:hidden;will-change:transform}}"
        f".ios-photos{{z-index:1;background:#FFFFFF;box-shadow:0 24px 64px #00000088}}"
        f".ios-camera{{z-index:2;background:#000000;box-shadow:-22px 28px 72px #000000BB}}"
        f".ios-scene-stage{{position:relative;overflow:hidden}}"
        f".ios-photos-top{{height:340px;display:flex;flex-direction:column;background:#FFFFFF}}"
        f".ios-photos-nav{{height:158px;background:#F6F6F8;border-bottom:2px solid #E5E5EA;display:flex;align-items:flex-end;padding:0 36px 26px}}"
        f".ios-photos-pad{{flex:1;background:#FFFFFF}}"
        f".ios-photos-bot{{height:340px;display:flex;flex-direction:column;background:#FFFFFF}}"
        f".ios-photos-bar{{height:190px;background:#F6F6F8;border-top:2px solid #E5E5EA;display:flex;align-items:center;justify-content:space-around;padding:0 36px 34px}}"
        f".ios-cam-top{{height:340px;background:#000000;display:flex;align-items:center;justify-content:space-between;padding:54px 48px 0;font-family:-apple-system,BlinkMacSystemFont,sans-serif;color:#FFFFFF}}"
        f".ios-cam-time{{font-size:40px;font-weight:500;letter-spacing:1.5px;font-variant-numeric:tabular-nums}}"
        f".ios-cam-fps{{font-size:32px;font-weight:500;letter-spacing:1px;color:#FFFFFFD8}}"
        f".ios-vf-hud{{position:absolute;left:0;right:0;bottom:0;height:210px;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;padding-bottom:20px;gap:26px;background:linear-gradient(180deg,transparent,#00000055);font-family:-apple-system,BlinkMacSystemFont,sans-serif;pointer-events:none;z-index:20}}"
        f".ios-zoom-row{{display:flex;gap:22px;align-items:center}}"
        f".ios-zoom-row span{{width:62px;height:62px;border-radius:999px;background:#0000007A;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:26px;font-weight:600}}"
        f".ios-zoom-row .ios-zoom-on{{width:74px;height:74px;color:#FFD60A;font-size:29px}}"
        f".ios-mode-row{{display:flex;gap:42px;font-size:28px;font-weight:600;letter-spacing:2px;color:#FFFFFFCC;text-shadow:0 2px 6px #00000088}}"
        f".ios-mode-row .ios-mode-on{{color:#FFD60A}}"
        f".ios-cam-bot{{height:340px;background:#000000;display:flex;flex-direction:column;align-items:center;justify-content:space-between;padding:42px 68px 26px}}"
        f".ios-cam-controls{{width:100%;display:flex;align-items:center;justify-content:space-between}}"
        f".ios-cam-thumb{{width:98px;height:98px;border-radius:16px;background:#222;object-fit:cover;border:2px solid #FFFFFF33}}"
        f".ios-shutter{{width:144px;height:144px;border-radius:999px;border:7px solid #FFFFFF;display:flex;align-items:center;justify-content:center}}"
        f".ios-shutter-red{{width:112px;height:112px;border-radius:999px;background:#FF3B30}}"
        f".ios-flip-btn{{width:94px;height:94px;border-radius:999px;background:#1C1C1E;display:flex;align-items:center;justify-content:center}}"
        f".ios-home-bar{{width:360px;height:10px;border-radius:99px;background:#FFFFFF}}"
    )
    return nodes, motion, events, css
