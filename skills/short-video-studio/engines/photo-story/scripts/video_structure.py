"""Compile the AI-authored four-part outfit plan; never select content or rewrite words."""

import copy
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from music_library import bundled_file, export_credits, require_eligible
from PIL import Image
from video_captions import validate_captions
from video_font_resources import configure_fonts, package_fonts
from video_policy import number, package_policy, validate_policy

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = {"collage": "fashion-collage", "snapshot": "snapshot-paper"}
OPENERS = {"photo-montage", "snapshot-finder"}
EFFECTS = {"cut", "crossfade", "slide-left", "slide-right", "paper-wipe", "shutter"}


def frame(seconds):
    if not number(seconds) or seconds < 0 or abs(seconds * 30 - round(seconds * 30)) > 1e-5:
        raise ValueError("Use finite times on the 30fps frame grid")
    return round(seconds * 30)


def rect(value):
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(number(x) for x in value)
        and min(value[:2]) >= 0
        and min(value[2:]) > 0
        and value[0] + value[2] <= 1.000001
        and value[1] + value[3] <= 1.000001
    )


def read_photos(plan, base):
    assets = copy.deepcopy(plan.get("assets", []))
    keys = set()
    for a in plan.get("actors", []):
        if a["id"] not in {x["id"] for x in assets}:
            assets.append(
                dict(
                    id=a["id"],
                    src=a["photo"],
                    source=a.get("source") or plan.get("credit"),
                    credit=a.get("credit") or plan.get("credit"),
                )
            )
    for a in assets:
        if not isinstance(a.get("id"), str) or not a["id"] or a["id"] in keys:
            raise ValueError("Photo IDs must be nonempty and unique")
        keys.add(a["id"])
        p = base / a["src"]
        if not p.is_file() or not a.get("source") or not a.get("credit"):
            raise ValueError("Photos need an existing src, source and credit")
        with Image.open(p) as im:
            a["width"], a["height"] = im.size
        if "crop" in a and not rect(a["crop"]):
            raise ValueError("Photo crop must stay inside its own source")
    return assets


def validate_presentation(plan, legacy=False):
    """Check the AI's declared viewing purpose, without inferring it from copy."""
    decision = plan.get("presentation")
    if decision is None and legacy:
        return
    if (
        not isinstance(decision, dict)
        or decision.get("purpose") not in {"showcase", "tutorial", "photo-story"}
        or not decision.get("reason")
    ):
        raise ValueError(
            "Author presentation purpose (showcase/tutorial/photo-story), primaryMechanism and reason before choosing scenes"
        )
    primary = decision.get("primaryMechanism")
    if primary not in FAMILIES or not any(
        s.get("design", {}).get("mechanism") == primary for s in plan.get("scenes", [])
    ):
        raise ValueError("The declared primary mechanism must actually appear in the film")


def validate_structure(plan, base, legacy=False):
    if plan.get("version") != 2 or not plan.get("title") or not isinstance(plan.get("copy"), dict):
        raise ValueError("Four-part plan needs version:2, title and complete copy")
    validate_presentation(plan, legacy)
    opening = plan.get("opening", {})
    scenes = plan.get("scenes", [])
    g = plan.get("global", {})
    music = g.get("music", {})
    visual = g.get("visual", {})
    if opening.get("kind") not in OPENERS or not scenes:
        raise ValueError("Choose an implemented opening and at least one scene")
    if (
        not isinstance(opening.get("titleLines"), list)
        or not 1 <= len(opening["titleLines"]) <= 2
        or any(not isinstance(x, str) or not x for x in opening["titleLines"])
    ):
        raise ValueError("Opening needs one or two authored title lines")
    sizes = opening.get("titleSizes", [])
    if len(sizes) != len(opening["titleLines"]) or any(
        not number(x) or not 80 <= x <= 220 for x in sizes
    ):
        raise ValueError("Author opening titleSizes at readable scale")
    assets = read_photos(plan, base)
    photos = {a["id"] for a in assets}
    ids = opening.get("photoIds", [])
    if not 1 <= len(ids) <= 4 or len(set(ids)) != len(ids) or not set(ids) <= photos:
        raise ValueError("Opening needs one to four bound photographs")
    op = {**copy.deepcopy(opening), "id": "__opening__", "function": "opening"}
    stages = [op] + copy.deepcopy(scenes)
    seen = set()
    starts = []
    elapsed = 0
    from prepare_video import validate as validate_legacy

    actors = {a["id"]: a for a in plan.get("actors", [])}
    if len(actors) != len(plan.get("actors", [])) or any(
        not isinstance(x, str) or not x for x in actors
    ):
        raise ValueError("Actor ids must be nonempty and unique")
    previous = set(ids)
    for i, s in enumerate(stages):
        if not isinstance(s.get("id"), str) or not s["id"] or s["id"] in seen:
            raise ValueError("Scene IDs must be unique")
        seen.add(s["id"])
        length = frame(s.get("duration"))
        if length < 1:
            raise ValueError("Each stage needs a positive duration")
        s["startFrame"] = elapsed
        elapsed += length
        if i:
            starts.append(s["startFrame"])
        if not i:
            continue
        mechanism = s.get("design", {}).get("mechanism")
        if mechanism not in FAMILIES:
            raise ValueError("Unknown scene mechanism")
        bound = s.get("actorIds", [])
        if not set(bound) <= set(actors):
            raise ValueError("Unknown actor in scene")
        if mechanism == "snapshot" and s.get("function") != "look":
            raise ValueError(
                "Snapshot stages are whole-look scenes; use collage for detail and comparison"
            )
        temporary = {
            **plan,
            "actors": [actors[k] for k in bound],
            "shots": [{**s, "carry": []}],
            "scenes": plan.get("locations", []),
            "camera": plan.get("camera", {}),
            "visual": visual,
            "videoText": g.get("visual", {}).get("captions", {}),
        }
        validate_legacy(temporary, base, FAMILIES[mechanism])
        if not set(s.get("carry", [])) <= previous:
            raise ValueError("Carry must reference the previous stage")
        if i == 1 and not set(bound) & previous:
            raise ValueError("Opening and first scene must share an actual photograph or actor")
        previous = set(bound)
    movie = {
        **copy.deepcopy(plan),
        "style": "composition",
        "shots": stages,
        "assets": assets,
        "visual": visual,
        "videoText": visual.get("captions", {}),
        "audio": music.get("tracks", []),
        "soundtrack": music.get("soundtrack", {}),
        "duration": elapsed / 30,
        "fps": 30,
        "width": 1080,
        "height": 1920,
    }
    validate_policy(movie, base, "composition", {"composition"}, "outfit")
    validate_captions(movie)
    if not isinstance(visual.get("captions"), dict) or visual["captions"].get("mode") not in {
        "eli5",
        "visual-only",
    }:
        raise ValueError("Author the global caption design")
    captions = [cap for s in stages for cap in s.get("captions", [])]
    if (
        not legacy
        and visual["captions"].get("treatment") == "camera-editorial"
        and captions
        and not any(cap.get("emphasis") for cap in captions)
    ):
        raise ValueError(
            "camera-editorial needs authored emphasis targets to render its heading labels; use plain for intentionally plain subtitles"
        )
    # Every boundary has one globally authored transition. Scenes never secretly choose one.
    cues = music.get("transitions", [])
    if sorted(c.get("frame", -1) for c in cues) != starts:
        raise ValueError("Global transitions must cover every scene boundary exactly once")
    if [c["frame"] for c in cues] != starts:
        raise ValueError("Global transitions must follow timeline order")
    from outfit_voice_contract import validate_voice_intent

    validate_voice_intent(plan, stages, movie["audio"])
    tracks = {t.get("id"): t for t in movie["audio"]}
    if len(tracks) != len(movie["audio"]) or None in tracks:
        raise ValueError("Each audio track needs a unique stable id")
    maps = {}
    for bm in music.get("beatMaps", []):
        t = tracks.get(bm.get("trackId"))
        key = bm.get("id")
        times = bm.get("times", [])
        if not key or key in maps or not t or t.get("role") != "bgm":
            raise ValueError("Beat map must bind a unique id and a BGM track")
        digest = hashlib.sha256((base / t["src"]).read_bytes()).hexdigest()
        if (
            bm.get("audioSha256") != digest
            or bm.get("offset") != t.get("offset", 0)
            or bm.get("start") != t.get("start", 0)
        ):
            raise ValueError("Music or selected interval changed; rebuild the beat map")
        end = t.get("start", 0) + t.get("duration", movie["duration"] - t.get("start", 0))
        if (
            not times
            or any(not number(x) or not t.get("start", 0) <= x < end for x in times)
            or times != sorted(set(times))
            or not bm.get("method")
        ):
            raise ValueError(
                "Beat times must be ordered inside their track interval with an actual method"
            )
        maps[key] = bm
    rhythm = []
    for i, c in enumerate(cues):
        n = c.get("frames")
        at = c["frame"]
        s = next(s for s in stages if s["startFrame"] == at)
        if (
            c.get("effect") not in EFFECTS
            or not isinstance(n, int)
            or isinstance(n, bool)
            or not 0 <= n <= 18
            or n > frame(s["duration"])
        ):
            raise ValueError("Invalid whole-stage transition")
        if c["effect"] == "cut" and n != 0 or c["effect"] != "cut" and n == 0:
            raise ValueError("Cut is zero frames; animated transitions need visible frames")
        if i + 1 < len(cues) and at + n > cues[i + 1]["frame"]:
            raise ValueError("Global transitions overlap")
        delta = None
        if c.get("sync") == "beat":
            bm = maps.get(c.get("beatMap"))
            ix = c.get("beatIndex")
            if not bm or not isinstance(ix, int) or not 0 <= ix < len(bm["times"]):
                raise ValueError("Select a real beat map entry")
            delta = abs(at / 30 - bm["times"][ix])
            if delta > 1.5 / 30:
                raise ValueError("Transition misses its selected music beat")
        elif c.get("sync") != "free" or not c.get("reason"):
            raise ValueError("Free transitions need an authored reading/action reason")
        if n / 30 + max(s["readingSeconds"], s["actionSeconds"]) > s["duration"] + 1e-6:
            raise ValueError("Transition steals reading/action time")
        rhythm.append(dict(frame=at, effect=c["effect"], sync=c["sync"], errorSeconds=delta))
    for t in movie["audio"]:
        if t.get("role") == "sfx" and (
            "cueFrame" not in t
            or abs(t.get("start", 0) * 30 - t["cueFrame"]) > 1.5
            or t["cueFrame"] not in starts
        ):
            raise ValueError("SFX must align to an actual global transition cue")
    for x in visual.get("panels", []):
        if (
            x.get("scene") not in seen
            or x.get("kind") not in {"panel", "bubble"}
            or not x.get("text")
            or not x.get("sourceRefs")
        ):
            raise ValueError("Packaging panels bind authored text, source and a real scene")
        if (
            any(not number(x.get(k)) for k in ["x", "y", "w", "h", "start", "end"])
            or min(x["x"], x["y"]) < 0
            or min(x["w"], x["h"]) <= 0
            or x["x"] + x["w"] > 1080
            or x["y"] + x["h"] > 1760
        ):
            raise ValueError("Packaging panel outside safe canvas")
        target = next(s for s in stages if s["id"] == x["scene"])
        if not 0 <= x["start"] < x["end"] <= target["duration"]:
            raise ValueError("Panel timing outside its own scene")
        if not number(x.get("size", 44)) or not 32 <= x.get("size", 44) <= 80:
            raise ValueError("Panel font size must be readable")
        refs = {v["id"] for v in plan["copy"].get("sections", [])} | (
            {"body"} if plan["copy"].get("body") else set()
        )
        if not set(x["sourceRefs"]) <= refs:
            raise ValueError("Panel sourceRefs must point to the draft")
    return movie, rhythm


def factory(source, key):
    """Expose the existing reviewed native renderer on an offscreen canvas, no iframe/eval."""
    s = source.read_text()
    s = s.replace(
        "window.OutfitVideo=(()=>{", f"window.OutfitStageFactories[{json.dumps(key)}]=(P,C)=>{{", 1
    )
    s, n = re.subn(
        r"const P=window.OUTFIT_MOVIE,C=document.querySelector\(\x27canvas\x27\),c=",
        "const c=",
        s,
        count=1,
    )
    if n != 1:
        raise ValueError("Renderer canvas contract changed: " + key)
    s = re.sub(r"\s*OutfitCaptions\.paint\([^;]+;", "", s)
    s = s.replace(
        "window.renderFrame=renderFrame;window.fontReport=window.videoFontReport;window.ready=true;renderFrame(0);",
        "renderFrame(0);",
    )
    s = s.replace(
        "window.renderFrame=renderFrame;window.ready=true;renderFrame(0);", "renderFrame(0);"
    )
    start = s.index("  let playing=false")
    stop = s.index("\n }\n return", start)
    s = s[:start] + s[stop:]
    s = s.replace("return{P,boot};", "return{P,boot,renderFrame,canvas:C};").replace(
        "return{boot};", "return{P,boot,renderFrame,canvas:C};"
    )
    s = s.replace("})();", "};")
    # Stage-local paper lift is kept. Cross-stage flashes/exits belong to global cues.
    s = s.replace("if(state!==looks[0]&&local<.13)", "if(false)")
    s = s.replace("exit=index===P.shots.length-1?0:smooth((local-1.72)/.28)", "exit=0")
    s = s.replace("if(index>0&&local<.075)", "if(false)")
    return s


def _probe_audio_duration(path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return float(json.loads(res.stdout)["format"]["duration"])


def _prepare_canvas_narration(
    plan, base, stage_dir, voice_model=None, voice_lines=None, tts="auto"
):
    voice_cfg = plan.get("global", {}).get("voice")
    if not isinstance(voice_cfg, dict) or voice_cfg.get("mode", "narrated") != "narrated":
        return
    music = plan.setdefault("global", {}).setdefault("music", {})
    tracks = music.setdefault("tracks", [])
    if any(t.get("role") in ("voice", "narration") for t in tracks):
        return
    stages = [plan["opening"]] + plan.get("scenes", [])
    ordered = [
        (si, ci, cap)
        for si, st in enumerate(stages)
        for ci, cap in enumerate(st.get("captions", []))
    ]
    if not ordered:
        return
    from synthesize_voice import (
        DEFAULT_PROFILE,
        generate_edge_lines,
        generate_lines,
        generate_remote_lines,
        resolve_tts_backend,
    )

    if voice_lines:
        manifest = Path(voice_lines).resolve()
        data = json.loads(manifest.read_text(encoding="utf-8"))
        rows = data.get("lines", [])
        if len(rows) != len(ordered):
            raise ValueError("voice-lines count must match all finalized captions in order")
        by_id = {r.get("id"): r for r in rows if r.get("id")}
        paths = []
        for idx, (si, ci, cap) in enumerate(ordered):
            row = by_id.get(cap.get("id")) if cap.get("id") in by_id else rows[idx]
            if "".join(str(row.get("text", "")).split()) != "".join(
                str(cap.get("text", "")).split()
            ):
                raise ValueError(f"voice-lines text differs from caption {idx}")
            src = (manifest.parent / row["path"]).resolve()
            if not src.is_file():
                raise ValueError(f"missing voice-lines file: {src}")
            dst = stage_dir / f"speech-{idx:03d}{src.suffix.lower()}"
            shutil.copyfile(src, dst)
            paths.append(dst)
        provider = "imported voice-lines recording"
    else:
        api_url = voice_cfg.get("apiUrl")
        chosen = (
            tts
            if tts != "auto"
            else resolve_tts_backend(
                "auto", api_url=api_url, voice_gender=voice_cfg.get("gender", "female")
            )
        )
        texts = [cap["text"] for _, _, cap in ordered]
        if chosen == "qwen-mlx":
            paths = generate_lines(
                texts, stage_dir, DEFAULT_PROFILE, voice_model, voice_cfg.get("speed", 1.0)
            )
            provider = "Qwen3-TTS Base low-chat preset"
        elif chosen == "remote":
            paths = generate_remote_lines(
                texts,
                stage_dir,
                api_url=api_url,
                speed=voice_cfg.get("speed", 1.0),
                allow_edge_fallback=(tts == "auto"),
            )
            provider = "Remote Qwen3-TTS Base low-chat server"
        else:
            vg = voice_cfg.get("gender", "female")
            er = voice_cfg.get("rate")
            paths = generate_edge_lines(
                texts, stage_dir, voice=None, rate=er, pitch="+0Hz", timeout=45, voice_gender=vg
            )
            provider = f"Official Edge TTS ({vg})"
    durations = [_probe_audio_duration(p) for p in paths]
    by_stage = {}
    for idx, (si, ci, cap) in enumerate(ordered):
        by_stage.setdefault(si, []).append((idx, cap, paths[idx], durations[idx]))
    cues = music.get("transitions", [])
    elapsed_frames = 0
    voice_tracks = []
    for si, st in enumerate(stages):
        items = by_stage.get(si, [])
        tr_frames = cues[si - 1]["frames"] if si and si - 1 < len(cues) else 0
        if si and si - 1 < len(cues):
            cues[si - 1]["frame"] = elapsed_frames
        st_dur = float(st.get("duration", 0))
        if items:
            cursor = max(0.06, tr_frames / 30.0)
            for idx, cap, wav_path, dur in items:
                cap_st = round(cursor, 4)
                cap_en = round(cursor + dur + 0.30, 4)
                cap["start"] = cap_st
                cap["end"] = cap_en
                if "readingSeconds" in cap:
                    cap["readingSeconds"] = round(
                        min(cap["readingSeconds"], max(0.4, cap_en - cap_st - 0.06)), 4
                    )
                voice_tracks.append(
                    {
                        "id": f"voice-{idx:02d}",
                        "src": str(wav_path),
                        "role": "voice",
                        "start": round(elapsed_frames / 30.0 + cap_st, 4),
                        "offset": 0,
                        "duration": round(dur, 4),
                        "volume": 0.95,
                        "text": cap["text"],
                        "source": provider,
                        "credit": provider,
                        "license": "Project-generated narration",
                    }
                )
                cursor = cap_en + 0.10
            needed = math.ceil((cursor + 0.12) * 30) / 30.0
            if needed > st_dur:
                st_dur = needed
                st["duration"] = st_dur
                if st_dur > 4.0 and not st.get("holdReason"):
                    st["holdReason"] = "按实际旁白时长自动延长画面以保证听完并可读"
            if (
                tr_frames / 30.0 + max(st.get("readingSeconds", 0), st.get("actionSeconds", 0))
                > st_dur + 1e-6
            ):
                st["readingSeconds"] = round(max(0.5, st_dur - tr_frames / 30.0 - 0.1), 4)
        elapsed_frames += frame(st_dur)
    total_dur = elapsed_frames / 30.0
    bgm = next((t for t in tracks if t.get("role") == "bgm"), None)
    if bgm is None and music.get("trackId"):
        cat = json.loads((ROOT / "assets/music/catalog.json").read_text(encoding="utf-8"))
        tr_meta = next((t for t in cat["tracks"] if t["id"] == music["trackId"]), None)
        if tr_meta is not None:
            require_eligible(tr_meta)
            bf = bundled_file(ROOT, tr_meta)
            bgm = {
                "id": "bgm",
                "src": str(bf),
                "role": "bgm",
                "start": 0,
                "offset": music.get("offset", 0),
                "duration": total_dur,
                "volume": 0.85,
                "title": tr_meta.get("title", tr_meta["id"]),
                "source": tr_meta.get("source", "bundled catalog"),
                "credit": tr_meta["credit"],
                "license": tr_meta.get("license", "CC-BY-4.0"),
            }
            tracks.insert(0, bgm)
    if bgm is not None:
        bgm_src = (base / bgm["src"]).resolve()
        bgm_off = float(bgm.get("offset", 0))
        key_wav = stage_dir / "voice-key.wav"
        ducked_wav = stage_dir / "ducked-bgm.wav"
        cmd = ["ffmpeg", "-y", "-v", "error"]
        parts = []
        for i, vt in enumerate(voice_tracks):
            cmd += ["-i", vt["src"]]
            parts.append(f"[{i}:a]adelay={round(vt['start'] * 1000)}:all=1[v{i}]")
        mix_in = "".join(f"[v{i}]" for i in range(len(voice_tracks)))
        subprocess.run(
            cmd
            + [
                "-filter_complex",
                ";".join(parts)
                + f";{mix_in}amix=inputs={len(voice_tracks)}:normalize=0,apad,atrim=0:{total_dur + 1.5}[out]",
                "-map",
                "[out]",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(key_wav),
            ],
            check=True,
            timeout=120,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-stream_loop",
                "-1",
                "-ss",
                str(bgm_off),
                "-i",
                str(bgm_src),
                "-i",
                str(key_wav),
                "-filter_complex",
                f"[0:a]atrim=0:{total_dur + 1.5},asetpts=PTS-STARTPTS,volume=0.30,aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[m];[1:a]aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[k];[m][k]sidechaincompress=threshold=0.02:ratio=5:attack=15:release=280[out]",
                "-map",
                "[out]",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(ducked_wav),
            ],
            check=True,
            timeout=120,
        )
        bgm["src"] = str(ducked_wav)
        bgm["offset"] = 0
        bgm["start"] = 0
        bgm["duration"] = total_dur
    tracks.extend(voice_tracks)


def prepare_structure(
    plan_path, out, font_config=None, legacy=False, voice_model=None, voice_lines=None, tts="auto"
):
    raw = plan_path.read_bytes()
    plan = json.loads(raw)
    base = plan_path.parent
    if out.exists() and any(out.iterdir()):
        raise ValueError("Output must be empty")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".canvas-voice-", dir=out.parent) as td:
        _prepare_canvas_narration(
            plan, base, Path(td), voice_model=voice_model, voice_lines=voice_lines, tts=tts
        )
        return _compile_structure(plan, raw, base, out, font_config, legacy)


def _compile_structure(plan, raw, base, out, font_config=None, legacy=False):
    movie, rhythm = validate_structure(plan, base, legacy)
    fonts = configure_fonts(movie, font_config)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Output must be empty")
    out.mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir()
    files = {}

    def asset(value):
        p = (base / value).resolve()
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        dest = "assets/" + digest[:20] + p.suffix.lower()
        shutil.copy2(p, out / dest)
        files[dest] = digest
        return dest

    movie["fontConfig"] = package_fonts(fonts, movie, out)
    movie["designMode"] = "authored"
    if (
        any(s.get("design", {}).get("mechanism") == "snapshot" for s in movie["shots"])
        or movie["opening"].get("kind") == "snapshot-finder"
    ):
        movie["fontConfig"]["sample"] += "0123456789:.×HDR照片视频人像"
    for a in movie["assets"]:
        a["src"] = asset(a["src"])
    for a in movie.get("actors", []):
        for key in ["photo", "cutout"]:
            if a.get(key):
                a[key] = asset(a[key])
    for location in movie.get("locations", []):
        location["src"] = asset(location["src"])
    if any(s.get("design", {}).get("mechanism") == "snapshot" for s in movie["shots"]):
        from street_camera import package_camera

        temp = {**movie, "scenes": movie.get("locations", [])}
        # package_camera also traces matched alpha. Already copied paths are local to out.
        package_camera(temp, out, out, lambda x: x)
        movie["actors"] = temp["actors"]
        movie["camera"] = temp["camera"]
    for t in movie["audio"]:
        t["src"] = asset(t["src"])
    package_policy(movie, base, out, asset)
    movie["global"]["music"]["tracks"] = movie["audio"]
    movie["global"]["visual"] = movie["visual"]
    components = {}
    offsets = {}
    for s in movie["shots"][1:]:
        mechanism = s["design"]["mechanism"]
        components.setdefault(mechanism, []).append(s)
    movie["componentPlans"] = {}
    for mechanism, shots in components.items():
        group = copy.deepcopy(movie)
        group.pop("componentPlans", None)
        group["style"] = FAMILIES[mechanism]
        group["visual"] = {**group["visual"], "ornaments": [], "decorations": []}
        group["shots"] = copy.deepcopy(shots)
        group["duration"] = sum(s["duration"] for s in shots)
        group["scenes"] = group.get("locations", [])
        bound = {k for s in shots for k in s.get("actorIds", [])}
        group["actors"] = [a for a in group.get("actors", []) if a["id"] in bound]
        cursor = 0
        for s in group["shots"]:
            offsets[s["id"]] = cursor
            cursor += s["duration"]
            s["carry"] = []
        movie["componentPlans"][mechanism] = group
    movie["componentOffsets"] = offsets
    (out / "authored-plan.json").write_bytes(raw)
    (out / "movie.json").write_text(json.dumps(movie, ensure_ascii=False, indent=2))
    (out / "movie.js").write_text(
        "window.OUTFIT_MOVIE=" + json.dumps(movie, ensure_ascii=False).replace("<", "\\u003c") + ";"
    )
    template = ROOT / "assets/video"
    parts = ["window.OutfitStageFactories={};"]
    for key in components:
        src = {"collage": "photo-first.js", "snapshot": "snapshot-paper.js"}[key]
        parts.append(factory(template / src, key))
    (out / "stage-factories.js").write_text("\n".join(parts))
    for n in ["appearance.js", "video-fonts.js", "interface-kit.js", "captions.js"]:
        shutil.copy2(template / n, out / n)
    shutil.copy2(template / "composition.js", out / "runtime.js")
    page = (
        (template / "player.html")
        .read_text()
        .replace(
            '<script src="runtime.js">',
            '<script src="stage-factories.js"></script><script src="runtime.js">',
        )
    )
    (out / "editor.html").write_text(page)
    (out / "index.html").write_text(page)
    for n in [
        "encode_video.py",
        "video_policy.py",
        "export_video_frames.mjs",
        "inspect_video_fonts.mjs",
    ]:
        shutil.copy2(ROOT / "scripts" / n, out / n)
    export_credits(movie, out)
    receipt = {
        "version": 2,
        "style": "composition",
        "seconds": movie["duration"],
        "frames": frame(movie["duration"]),
        "content_sha256": hashlib.sha256(raw).hexdigest(),
        "asset_sha256": files,
        "components": list(components),
        "opening": movie["opening"]["kind"],
        "presentation": movie.get("presentation"),
    }
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    (out / "rhythm-report.json").write_text(json.dumps(rhythm, indent=2))
    return receipt
