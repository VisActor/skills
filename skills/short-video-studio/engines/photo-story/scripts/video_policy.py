"""Portable video contract. The AI authors design, reading time and music intent."""

import json
import math
import re
import shutil
import subprocess

ROLES = {
    "bg",
    "ink",
    "muted",
    "paper",
    "paperInk",
    "accent",
    "accentInk",
    "secondary",
    "secondaryInk",
    "line",
    "shadow",
}


def contrast(a, b):
    def lum(h):
        v = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return sum(x * w for x, w in zip(v, [0.2126, 0.7152, 0.0722]))

    x, y = sorted([lum(a), lum(b)])
    return (y + 0.05) / (x + 0.05)


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate_policy(plan, base, style, styles, scene):
    v = plan.get("visual", {})
    p = v.get("palette", {})
    if not isinstance(p, dict) or any(
        not re.fullmatch(r"#[a-fA-F0-9]{6}", str(p.get(k, ""))) for k in ROLES
    ):
        raise ValueError("New video needs a complete authored visual.palette; no default theme")
    if not v.get("paletteReason") or not v.get("artReason"):
        raise ValueError("Explain this topic based palette and art direction")
    if v.get("surface") not in {"flat", "grain", "paper"} or v.get("edge") not in {"clean", "torn"}:
        raise ValueError("Author surface and edge treatment for this topic")
    for k, lo, hi in [
        ("grainOpacity", 0, 0.4),
        ("radius", 0, 48),
        ("shadowOpacity", 0, 0.6),
        ("strokeWidth", 0, 6),
    ]:
        if not number(v.get(k)) or not lo <= v[k] <= hi:
            raise ValueError("Invalid authored visual." + k)
    if not isinstance(v.get("typography"), str) or not v["typography"].strip():
        raise ValueError(
            "Describe typography intent; actual font resources come from the work environment"
        )
    for o in v.get("ornaments", []):
        if o.get("type") not in {
            "hanger",
            "fabric",
            "swatch-fan",
            "ruler",
            "stitch",
            "safety-pin",
            "button",
            "grid",
        }:
            raise ValueError("Unknown native outfit ornament")
        if (
            any(not number(o.get(k)) for k in ("x", "y", "w", "h"))
            or o["w"] <= 0
            or o["h"] <= 0
            or o["x"] < 0
            or o["y"] < 0
            or o["x"] + o["w"] > 1080
            or o["y"] + o["h"] > 1920
        ):
            raise ValueError("Ornament must fit inside the video canvas")
        if (
            not number(o.get("opacity", 0.45))
            or not 0 <= o.get("opacity", 0.45) <= 1
            or not number(o.get("angle", 0))
        ):
            raise ValueError("Invalid ornament opacity or angle")
        if o.get("motion", "static") not in {"static", "float"} or any(
            fn not in {"overview", "detail", "compare", "advice", "confirm"}
            for fn in o.get("functions", [])
        ):
            raise ValueError("Invalid ornament motion or visible functions")
    pairs = [
        ("ink", "bg"),
        ("muted", "bg"),
        ("paperInk", "paper"),
        ("accentInk", "accent"),
        ("secondaryInk", "secondary"),
    ]
    if scene != "food":
        # These renderers share captions between the background and photo cards.
        pairs += [("ink", "paper"), ("muted", "paper"), ("ink", "secondary")]
    for fg, bg in pairs:
        if contrast(p[fg], p[bg]) < 4.5:
            raise ValueError("Unreadable authored palette: " + fg + "/" + bg)
    for d in v.get("decorations", []):
        if not d.get("src") or not (base / d["src"]).is_file():
            raise ValueError("Topic decoration needs its own existing source asset")
        if not d.get("credit") or not d.get("source"):
            raise ValueError("Topic decoration needs source and credit")
        if any(not number(d.get(k)) for k in ("x", "y", "w", "h")) or min(d["w"], d["h"]) <= 0:
            raise ValueError("Invalid topic decoration geometry")
    if scene == "travel":
        for route in plan.get("routes", []):
            if (
                not re.fullmatch(r"#[a-fA-F0-9]{6}", str(route.get("color", "")))
                or contrast(p["accentInk"], route["color"]) < 4.5
            ):
                raise ValueError("Route badge color must be readable with accentInk")
    # v2 already validates explicit opener/scene choices, without inventing a selection record.
    if style != "composition":
        choice = plan.get("selection", {})
        eligible = choice.get("eligible", [])
        if (
            not isinstance(eligible, list)
            or not eligible
            or len(eligible) != len(set(eligible))
            or not set(eligible) <= styles
            or style not in eligible
        ):
            raise ValueError("Record AI assessed feasible templates")
        if choice.get("mode") not in {"random", "user", "continue", "comparison"} or not choice.get(
            "reason"
        ):
            raise ValueError("Save the selection mode and feasibility reason")
        if choice["mode"] != "comparison" and choice.get("style") != style:
            raise ValueError("Requested style differs from the saved selection")
    pace = plan.get("pace", {})
    if pace.get("mode") not in {"brisk", "readable"} or not pace.get("reason"):
        raise ValueError("Author pace and reading/action rationale")
    if pace.get("version") != 2:
        raise ValueError("New movies use pace.version:2 with short functional shots")
    if not number(pace.get("transitionSeconds")) or not 0.15 <= pace["transitionSeconds"] <= 0.4:
        raise ValueError("Transition should be .15–.4 seconds")
    for s in plan["shots"]:
        read, action = s.get("readingSeconds"), s.get("actionSeconds")
        if any(not number(x) or x < 0 for x in (read, action)):
            raise ValueError("Each shot needs AI assessed readingSeconds and actionSeconds")
        tr = s.get("transition", pace["transitionSeconds"])
        if not number(tr) or not 0 <= tr <= 0.4 or s["duration"] + 1e-6 < tr + max(read, action):
            raise ValueError("Shot duration must preserve reading and action time after transition")
        if s["duration"] > 6:
            raise ValueError(
                "Split long scenes into short connected shots; total video duration is unrestricted"
            )
        if s["duration"] > 4 and not s.get("holdReason"):
            raise ValueError(
                "Shots longer than four seconds need a reading/continuous-action holdReason, or split them"
            )
    validate_soundtrack(plan, base)


def validate_soundtrack(plan, base):
    intent = plan.get("soundtrack", {})
    if intent.get("mode") not in {"music", "silent"} or not intent.get("reason"):
        raise ValueError("Explicit soundtrack intent required; default new work is music")
    mix = intent.get("mix")
    if mix is not None:
        if not isinstance(mix, dict) or mix.get("role") not in {"music-led", "voice-led"}:
            raise ValueError("Soundtrack mix needs a music-led or voice-led role")
        for key, lo, hi in [
            ("targetLUFS", -30, -12),
            ("truePeakDbTP", -6, -1),
            ("loudnessRange", 1, 20),
        ]:
            if not number(mix.get(key)) or not lo <= mix[key] <= hi:
                raise ValueError("Invalid soundtrack mix." + key)
    tracks = plan.get("audio", [])
    duration = sum(s["duration"] for s in plan["shots"])
    if intent["mode"] == "silent":
        if intent.get("requestedBy") != "user" or tracks:
            raise ValueError(
                "Silent delivery requires an explicit user request and no audio tracks"
            )
        return
    bgm = [t for t in tracks if t.get("role") == "bgm"]
    if not bgm:
        raise ValueError(
            "Music requested but no BGM file: acquire licensed music or synthesize an authored score"
        )
    probe = shutil.which("ffprobe")
    if not probe:
        raise ValueError("ffprobe required to validate actual audio before packaging")
    intervals = []
    for t in tracks:
        if not t.get("source") or not t.get("credit") or not t.get("license"):
            raise ValueError("Audio needs source, credit and usage/license statement")
        f = (base / t["src"]).resolve()
        if not f.is_file():
            raise ValueError("Audio file missing: " + str(f))
        data = json.loads(
            subprocess.check_output(
                [probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)]
            )
        )
        if not any(s.get("codec_type") == "audio" for s in data["streams"]):
            raise ValueError("Audio src is not audio")
        length = float(data["format"]["duration"])
        start, offset, volume = t.get("start", 0), t.get("offset", 0), t.get("volume", 0.15)
        remain = t.get("duration", duration - start)
        if (
            any(not number(x) for x in [start, offset, volume, remain])
            or not 0 <= start < duration
            or not 0 <= offset < length
            or not 0 < volume <= 1
            or remain <= 0
        ):
            raise ValueError("Invalid audio duration, offset, start or gain")
        if t.get("role") == "bgm":
            intervals.append(
                (
                    start,
                    min(
                        duration,
                        start + remain,
                        start + (remain if t.get("loop") is True else length - offset),
                    ),
                )
            )
    end = 0
    for start, stop in sorted(intervals):
        if start > end + 0.12:
            raise ValueError("BGM leaves an unintended gap")
        end = max(end, stop)
    if end < duration - 0.12:
        raise ValueError("BGM too short: author loop:true, extend music, or add a following track")


def package_policy(data, base, out, copy):
    for d in data.get("visual", {}).get("decorations", []):
        d["src"] = copy(d["src"])
    for t in data.get("audio", []):
        if t.get("score"):
            t["score"] = copy(t["score"])
    # Frozen timings stay authored. This only supplies the explicitly authored transition.
    for s in data["shots"]:
        s.setdefault("transition", data["pace"]["transitionSeconds"])
