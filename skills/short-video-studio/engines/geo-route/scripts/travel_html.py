"""Compile the travel four-part plan through its HTML presentation mechanisms."""

import copy
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from analyze_music_beats import analyze as analyze_beats
from build_travel_html import build
from curated_palettes import resolve_palette
from music_library import bundled_file, require_eligible
from prepare_audio import prepare as prepare_audio
from video_font_resources import configure_fonts, package_fonts

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("title", "quote", "note", "bubble", "caption")
MECHANISMS = (
    "budget-transit",
    "globe-budget",
    "city-guide",
    "film-roll",
    "travel-journal",
    "cinema-journal",
    "cinema-vlog",
    "fragment-grid",
    "magazine-cover",
    "retro-rec",
    "polaroid-stack",
    "triptych-cinema",
    "boarding-pass",
    "vintage-gazette",
)
PURPOSES = ("vlog", "route-guide", "photo-montage", "city-walk", "story")
DEFAULT_BG = {
    "budget-transit": "cinema",
    "globe-budget": "cinema",
    "city-guide": "cinema",
    "film-roll": "doodle-paper",
    "travel-journal": "stripes",
    "cinema-journal": "cinema",
    "cinema-vlog": "cinema",
    "fragment-grid": "cinema",
    "magazine-cover": "cinema",
    "retro-rec": "cinema",
    "polaroid-stack": "cinema",
    "triptych-cinema": "cinema",
    "boarding-pass": "cinema",
    "vintage-gazette": "newsprint",
}
DEFAULT_TRANSITION = {
    "budget-transit": "none",
    "globe-budget": "curtain-wipe",
    "city-guide": "curtain-wipe",
    "film-roll": "film-roll-x",
    "travel-journal": "camera-roll",
    "cinema-journal": "curtain-wipe",
    "cinema-vlog": "crossfade",
    "fragment-grid": "zoom-cut",
    "magazine-cover": "curtain-wipe",
    "retro-rec": "shutter-flash",
    "polaroid-stack": "crossfade",
    "triptych-cinema": "blinds-wipe",
    "boarding-pass": "zoom-cut",
    "vintage-gazette": "page-turn",
}
DEFAULT_CAPTION_STYLE = {
    "budget-transit": "caption-douyin",
    "globe-budget": "caption-cinema",
    "city-guide": "caption-cinema",
    "film-roll": "caption-clean",
    "travel-journal": "caption",
    "cinema-journal": "caption-cinema",
    "cinema-vlog": "caption-cinema",
    "fragment-grid": "caption-clean",
    "magazine-cover": "caption-cinema",
    "retro-rec": "caption-cinema",
    "polaroid-stack": "caption-clean",
    "triptych-cinema": "caption-cinema",
    "boarding-pass": "caption-cinema",
    "vintage-gazette": "caption-clean",
}


def canonical(text):
    return "".join(str(text).split())


def recipe_from_plan(plan, base, font_config, workspace):
    mechanism = plan.get("presentation", {}).get("primaryMechanism")
    if plan.get("version") != 2 or mechanism not in MECHANISMS:
        raise ValueError(
            f"HTML travel video needs version:2 and presentation.primaryMechanism in {', '.join(MECHANISMS)}"
        )
    if plan["presentation"].get("purpose") not in PURPOSES or not plan["presentation"].get(
        "reason"
    ):
        raise ValueError(
            f"author presentation.purpose ({', '.join(PURPOSES)}) and presentation.reason"
        )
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
    mode = voice.get("mode", "music_only")
    if mode not in ("narrated", "music_only", "silent"):
        raise ValueError("invalid explicit voice mode")
    if mode == "narrated":
        preset = voice.get("preset", "low-chat")
        spd = voice.get("speed", 1.0)
        if preset not in ("low-chat", "edge", "host-tts"):
            raise ValueError("supported travel narration presets are low-chat, edge, or host-tts")
        if preset == "low-chat" and spd != 1.0:
            raise ValueError("low-chat preset currently requires speed 1.0")
        if not isinstance(spd, (int, float)) or isinstance(spd, bool) or not 0.5 <= spd <= 2.0:
            raise ValueError("voice speed must be between 0.5 and 2.0")
    if mode == "silent" and not voice.get("reason"):
        raise ValueError("silent mode needs the actual user choice reason")

    default_sfx_enabled = mechanism not in ("cinema-vlog", "magazine-cover")
    if (
        mechanism == "travel-journal"
        or visual.get("palette") in (None, "", "random", "auto")
        or isinstance(visual.get("palette"), str)
        or visual.get("palettePreset")
    ):
        if (
            mechanism
            in (
                "cinema-journal",
                "cinema-vlog",
                "magazine-cover",
                "retro-rec",
                "polaroid-stack",
                "triptych-cinema",
                "boarding-pass",
            )
            and not visual.get("palette")
            and not visual.get("palettePreset")
        ):
            theme_colors = {
                "paper": "#101418",
                "pink": "#2A323B",
                "green": "#6E8B74",
                "highlight": "#E6D3A3",
                "ink": "#F5F5F0",
                "caption-bg": "#0B0D10",
            }
            palette_meta = {"id": "cinema-default", "name": "电影深炭", "mode": "default"}
        elif (
            mechanism in ("fragment-grid", "film-roll", "vintage-gazette")
            and not visual.get("palette")
            and not visual.get("palettePreset")
        ):
            theme_colors = {
                "paper": "#F2ECE1" if mechanism == "vintage-gazette" else "#FFFFFF",
                "pink": "#E2E6E1",
                "green": "#5B8A72",
                "highlight": "#EFF39B",
                "ink": "#1D1D1B",
                "caption-bg": "#FFFFFF",
            }
            palette_meta = {"id": "paper-clean", "name": "复古报纸/纯净白纸", "mode": "default"}
        else:
            theme_colors, palette_meta = resolve_palette(visual)
    else:
        theme_colors, palette_meta = resolve_palette(visual)
    aspect_map = {
        "3:4": {"width": 1080, "height": 1440, "fps": 30},
        "9:16": {"width": 1080, "height": 1920, "fps": 30},
        "16:9": {"width": 1280, "height": 720, "fps": 30},
        "1:1": {"width": 1080, "height": 1080, "fps": 30},
    }
    default_canvas = aspect_map.get(str(plan.get("aspect", "3:4")).strip(), aspect_map["3:4"])
    recipe = {
        "version": 1,
        "title": plan["title"],
        "mechanism": mechanism,
        "caption_style": visual.get("captionStyle", DEFAULT_CAPTION_STYLE[mechanism]),
        "canvas": plan.get("canvas", default_canvas),
        "sound_mode": mode,
        "audio_required": mode != "silent",
        "assets": {},
        "scenes": [],
        "captions": [],
        "audio": [],
        "theme": theme_colors,
        "palette_meta": palette_meta,
        "sfx": music.get("sfx", {"enabled": default_sfx_enabled}),
        "transitions": music.get("transitions", {"style": DEFAULT_TRANSITION[mechanism]}),
        "cta": plan.get("cta") if "cta" in plan else plan.get("global", {}).get("cta"),
    }
    if mode == "silent":
        recipe["silent_reason"] = voice["reason"]

    globe_detail_map = {}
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
        # Auto-stage sibling regional HD globe patch (<stem>-detail.jpg + .json) produced by fetch_route_basemap.py
        cand_detail = path.with_name(f"{path.stem}-detail.jpg")
        cand_meta = cand_detail.with_suffix(".json")
        if cand_detail.is_file() and cand_meta.is_file():
            try:
                bbox = json.loads(cand_meta.read_text(encoding="utf-8")).get("bbox")
                if isinstance(bbox, list) and len(bbox) == 4:
                    did = f"{asset['id']}__detail"
                    recipe["assets"][did] = {
                        "kind": "image",
                        "path": str(cand_detail),
                        "source": asset["source"] + " (regional HD patch) ; " + asset["credit"],
                    }
                    globe_detail_map[asset["id"]] = (did, bbox)
            except Exception:
                pass

    fonts = configure_fonts(plan, font_config, extra_roles=ROLES)
    if fonts["mode"] != "files":
        raise ValueError(
            "portable HTML travel video needs actual environment font files and license statements"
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
    fps = recipe["canvas"].get("fps", 30)
    bgm_path = None
    bgm_credit = None
    if mode != "silent":
        custom_bgm = music.get("customAudio")
        if custom_bgm:
            bgm_path = (base / custom_bgm).resolve()
            if not bgm_path.is_file():
                raise ValueError("missing customAudio: " + custom_bgm)
            bgm_credit = music.get("credit", "User-provided audio")
        else:
            catalog = json.loads((ROOT / "assets/music/catalog.json").read_text())
            track = next((t for t in catalog["tracks"] if t["id"] == music.get("trackId")), None)
            if track is None:
                raise ValueError(
                    "select an actual trackId from the travel music catalog (or provide customAudio)"
                )
            require_eligible(track)
            bgm_path = bundled_file(ROOT, track)
            bgm_credit = track["credit"]

    # Validate raw stage durations first
    raw_durations = []
    for stage in stages:
        d = stage["duration"]
        if not isinstance(d, (int, float)) or isinstance(d, bool) or not math.isfinite(d) or d <= 0:
            raise ValueError("stage duration must be finite and positive")
        stage_mech = stage.get("design", {}).get("mechanism", mechanism)
        if stage_mech not in MECHANISMS:
            raise ValueError(f"stage mechanism must be one of {', '.join(MECHANISMS)}")
        if max(stage.get("readingSeconds", 0), stage.get("actionSeconds", 0)) > d:
            raise ValueError("stage duration must contain reading and action holds")
        raw_durations.append(float(d))

    # Auto beat-sync for music_only (or when global.music.beatSync is explicitly True)
    beat_sync = music.get("beatSync", mode == "music_only")
    beat_report = None
    final_durations = list(raw_durations)
    if beat_sync and bgm_path is not None and len(stages) > 1:
        raw_total = sum(raw_durations)
        analysis = analyze_beats(
            bgm_path, offset=music.get("offset", 0), duration=raw_total + 3.0, start=0
        )
        candidates = analysis.get("candidates", [])
        grid_beats = analysis.get("gridBeats", [])
        snap_window = float(music.get("beatSnapWindow", 0.35))
        min_dur = 0.55
        cuts = []
        acc = 0.0
        for d in raw_durations[:-1]:
            acc += d
            cuts.append(acc)
        snapped_cuts = []
        prev_cut = 0.0
        for idx, target in enumerate(cuts):
            lo = max(prev_cut + min_dur, target - snap_window)
            hi = target + snap_window
            in_win = [c for c in candidates if lo <= c["timelineSeconds"] <= hi]
            grid_in_win = [g for g in grid_beats if lo <= g["timelineSeconds"] <= hi]
            if in_win:
                best = max(in_win, key=lambda c: c["strength"])
                chosen = round(best["timelineSeconds"] * fps) / fps
                err_ms = round((chosen - best["timelineSeconds"]) * 1000, 1)
                snapped_cuts.append(
                    {
                        "cutIndex": idx + 1,
                        "authored": round(target, 3),
                        "snapped": round(chosen, 4),
                        "source": "onset",
                        "beatStrength": best["strength"],
                        "frameErrorMs": err_ms,
                    }
                )
                prev_cut = chosen
            elif grid_in_win:
                best = min(grid_in_win, key=lambda g: abs(g["timelineSeconds"] - target))
                chosen = round(best["timelineSeconds"] * fps) / fps
                err_ms = round((chosen - best["timelineSeconds"]) * 1000, 1)
                snapped_cuts.append(
                    {
                        "cutIndex": idx + 1,
                        "authored": round(target, 3),
                        "snapped": round(chosen, 4),
                        "source": "bpm-grid",
                        "beatStrength": best["strength"],
                        "frameErrorMs": err_ms,
                    }
                )
                prev_cut = chosen
            else:
                chosen = round(target * fps) / fps
                snapped_cuts.append(
                    {
                        "cutIndex": idx + 1,
                        "authored": round(target, 3),
                        "snapped": round(chosen, 4),
                        "source": "authored",
                        "beatStrength": None,
                        "frameErrorMs": None,
                    }
                )
                prev_cut = chosen
        boundaries = (
            [0.0]
            + [c["snapped"] for c in snapped_cuts]
            + [max(prev_cut + min_dur, round(raw_total * fps) / fps)]
        )
        final_durations = [round(b - a, 4) for a, b in zip(boundaries, boundaries[1:])]
        beat_report = {
            "enabled": True,
            "audioSha256": analysis["audioSha256"],
            "estimatedBpm": analysis.get("estimatedBpm"),
            "beatPeriodSeconds": analysis.get("beatPeriodSeconds"),
            "candidateCount": len(candidates),
            "gridBeatCount": len(grid_beats),
            "cuts": snapped_cuts,
        }
        recipe["markers"] = [
            {"time": c["snapped"], "label": f"beat-cut-{c['cutIndex']}"} for c in snapped_cuts
        ]

    elapsed = 0.0
    spoken = []
    for stage, orig_d, d in zip(stages, raw_durations, final_durations):
        sid = stage["id"]
        stage_mech = stage.get("design", {}).get("mechanism", mechanism)
        elems = copy.deepcopy(stage.get("design", {}).get("elements", []))
        for el in elems:
            if (
                el.get("type") == "globe-route"
                and not el.get("detail_asset")
                and el.get("asset") in globe_detail_map
            ):
                el["detail_asset"], el["detail_bbox"] = globe_detail_map[el["asset"]]
        if d != orig_d:
            scale = d / orig_d
            for el in elems:
                if "start" in el:
                    el["start"] = round(max(0.0, min(d - 0.15, el["start"] * scale)), 4)
                if "end" in el:
                    el["end"] = round(
                        min(d, max(el.get("start", 0.0) + 0.12, el["end"] * scale)), 4
                    )
        scene = {
            "id": sid,
            "start": round(elapsed, 4),
            "end": round(elapsed + d, 4),
            "role": stage["function"],
            "purpose": stage.get("purpose", ""),
            "background": stage.get("background", DEFAULT_BG[stage_mech]),
            "elements": elems,
        }
        for extra_k in (
            "cover_asset",
            "backdrop_asset",
            "boarding_from",
            "boarding_to",
            "boarding_from_city",
            "boarding_to_city",
            "boarding_flight",
        ):
            if stage.get(extra_k):
                scene[extra_k] = stage[extra_k]
        # Travel cover rule: opening/cover scenes MUST include a visual image background (never bare solid bg + plain text).
        if (
            scene["role"] == "opening"
            and not scene.get("cover_asset")
            and not scene.get("backdrop_asset")
        ):
            has_visual = any(
                el.get("type")
                in ("photo", "grid", "globe-route", "sat-flight-map", "route-map", "scenic-tour")
                for el in elems
            )
            if not has_visual:
                img_ids = [
                    aid
                    for aid, info in recipe["assets"].items()
                    if info.get("kind") == "image" and not aid.endswith("__detail")
                ]
                non_map = [
                    aid
                    for aid in img_ids
                    if not any(
                        tok in aid.lower() for tok in ("map", "globe", "basemap", "tile", "world")
                    )
                ]
                chosen_cover = (non_map or img_ids)[0] if (non_map or img_ids) else None
                if chosen_cover:
                    scene["cover_asset"] = chosen_cover
        if stage.get("overlay") or stage_mech in ("retro-rec", "film-roll"):
            scene["overlay"] = stage.get(
                "overlay", "film-sprockets-x" if stage_mech == "film-roll" else "rec-hud"
            )
            if stage.get("overlay_date") or visual.get("overlayDate"):
                scene["overlay_date"] = stage.get("overlay_date", visual.get("overlayDate"))
            if stage.get("overlay_code"):
                scene["overlay_code"] = stage["overlay_code"]
        if stage.get("transition"):
            scene["transition"] = stage["transition"]
        recipe["scenes"].append(scene)
        for c in stage.get("captions", []):
            refs = c.get("sourceRefs", [])
            if refs:
                if any(ref not in sections for ref in refs):
                    raise ValueError("caption must bind to finalized copy.sections")
                if canonical(c["text"]) not in canonical("".join(sections[ref] for ref in refs)):
                    raise ValueError("caption text differs from its finalized source")
            c_start = c["start"] * (d / orig_d) if d != orig_d else c["start"]
            c_end = c["end"] * (d / orig_d) if d != orig_d else c["end"]
            if not 0 <= c_start < c_end <= d + 1e-4:
                raise ValueError("caption interval must fit its authored stage")
            recipe["captions"].append(
                {
                    **{k: v for k, v in c.items() if k in ("id", "text", "box", "font_size")},
                    "id": c["id"],
                    "start": round(elapsed + c_start, 4),
                    "end": round(elapsed + min(d, c_end), 4),
                }
            )
            spoken.append(c["text"])
        elapsed = round(elapsed + d, 4)
    if mode == "narrated" and canonical("".join(spoken)) != canonical(body):
        raise ValueError(
            "narrated mode captions must preserve the complete finalized copy in order"
        )

    if mode != "silent":
        bgm_gain = music.get("gain", 0.55 if mode == "music_only" else 0.18)
        recipe["assets"]["selected-bgm"] = {
            "kind": "audio",
            "role": "music",
            "path": str(bgm_path),
            "source": bgm_credit,
        }
        recipe["audio"] = [
            {
                "id": "selected-bgm",
                "asset": "selected-bgm",
                "role": "music",
                "start": 0,
                "end": elapsed,
                "source_start": music.get("offset", 0),
                "gain": bgm_gain,
                "fade_in": 0.25,
                "fade_out": 0.7,
            }
        ]
    if beat_report:
        recipe["beat_sync"] = beat_report
    return recipe, resolved


def prepare_travel_html(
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
    with tempfile.TemporaryDirectory(prefix=".travel-html-", dir=output.parent) as t:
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
            sfx_cues = plan.get("global", {}).get("music", {}).get("sfx", {}).get("cues", [])
            if sfx_cues:
                ready_data = json.loads(ready.read_text(encoding="utf-8"))
                sfx_map = {
                    "whoosh": (ROOT / "assets/audio/sfx-whoosh.wav", 0.55),
                    "pop": (ROOT / "assets/audio/sfx-pop.wav", 0.16),
                    "ding": (ROOT / "assets/audio/sfx-ding.wav", 0.48),
                    "click": (ROOT / "assets/audio/scrapbook-click.wav", 0.18),
                }
                total_dur = max(
                    (
                        float(sc.get("end", sc.get("duration", 0)))
                        for sc in ready_data.get("scenes", [])
                    ),
                    default=float(ready_data.get("duration", 0)),
                )
                for idx, cue in enumerate(sfx_cues):
                    snd = str(cue.get("sound", "whoosh"))
                    if snd not in sfx_map or not sfx_map[snd][0].exists():
                        continue
                    spath, sdur = sfx_map[snd]
                    aid = f"sfx-{snd}"
                    if aid not in ready_data["assets"]:
                        ready_data["assets"][aid] = {
                            "kind": "audio",
                            "role": "sfx",
                            "path": str(spath),
                            "source": "CC0 procedural travel SFX",
                        }
                    st = float(cue.get("at", 0))
                    en = min(total_dur, st + sdur)
                    if en > st + 0.04:
                        ready_data.setdefault("audio", []).append(
                            {
                                "id": f"sfx-cue-{idx}",
                                "asset": aid,
                                "role": "sfx",
                                "start": round(st, 3),
                                "end": round(en, 3),
                                "source_start": 0,
                                "gain": float(cue.get("gain", 0.45)),
                                "fade_in": 0.0,
                                "fade_out": 0.03,
                                "cue": snd,
                            }
                        )
                ready.write_text(
                    json.dumps(ready_data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
        dest = temp / "project"
        result = build(ready, dest)
        (dest / "copy.txt").write_text(plan["copy"]["body"] + "\n")
        final_recipe = json.loads((dest / "recipe.json").read_text())
        portable = copy.deepcopy(plan)
        portable["assets"] = [
            {**a, "src": final_recipe["assets"][a["id"]]["path"]} for a in plan["assets"]
        ]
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
            "renderer": "travel-html",
            "mechanism": recipe["mechanism"],
            "palette": recipe.get("palette_meta"),
            "beat_sync": recipe.get("beat_sync"),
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
            {
                **result,
                "project": str(output),
                "renderer": "travel-html",
                "mechanism": recipe["mechanism"],
            },
            ensure_ascii=False,
        )
    )
