#!/usr/bin/env python3
"""General-purpose Article / Skill / Product Story-Demo Video Compiler (`product-story-demo`).

Inspired by modern bright studio keynote & product walkthrough commercials:
- Bright airy studio gradient canvas (`sky` default, plus `warm-ivory`, `mint`, `indigo` presets)
  with crisp pure-white floating macOS windows, smooth 3D perspective motion, animated SVG pointer
  cursor clicks, and hard-cut pure-white brand outro.
- Audio-first timeline driven by unified `studio_voice.py` narration (strict single-source-of-truth
  punctuation-paced subtitles + ducked CC BY 4.0 studio BGM + tactile click/whoosh/chime SFX).
- Unified `studio_fonts.py` typography (SHA-256 locked Feishu CDN `Noto Sans SC` / `Noto Serif SC`
  / `Barlow Condensed` + bundled local WOFF2s).
- Native real `logoImage` support — displays the authentic official product/skill icon when
  provided and cleanly omits icon slots when absent (zero fabricated placeholder icons).

Composable universal scene types (`spec["scenes"]`):
  1. `opener-laptop`        — Hero floating workspace greeting + skill/topic pills + cursor click
  2. `kinetic-title`        — Clean editorial rhythm beat / pain point / chapter statement
  3. `prompt-chat`          — Interactive prompt composer + file attachment chip + cursor click send
  4. `perspective-showcase` — 3D tilted macOS window showcasing real charts/UI/screenshots or sequences
  5. `scene-gallery`        — Multi-scenario / light-vs-dark framed gallery + bold lower caption
  6. `outro-brand`          — Hard cut to pure crisp white canvas with real logo + slogan + CTA pill
"""
from __future__ import annotations

import html as html_lib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

from studio_fonts import build_studio_font_assets  # noqa: E402

STORY_DEMO_MECHANISMS = ("product-story-demo",)

PALETTES: dict[str, dict[str, str]] = {
    "sky": {
        "bg": "linear-gradient(180deg, #e7f2ff 0%, #c8e1ff 50%, #a5cbff 100%)",
        "orb1": "rgba(255, 255, 255, 0.72)",
        "orb2": "rgba(147, 197, 253, 0.45)",
        "accent": "#2563eb",
        "accent2": "#1d4ed8",
        "accentSoft": "#eff6ff",
        "accentBorder": "rgba(37, 99, 235, 0.24)",
        "ink": "#0f172a",
        "muted": "#475569",
        "pillBg": "rgba(255, 255, 255, 0.86)",
        "pillInk": "#1d4ed8",
        "subBg": "rgba(22, 30, 46, 0.88)",
    },
    "warm-ivory": {
        "bg": "linear-gradient(180deg, #fcf8f2 0%, #f5ebd9 52%, #ead8bc 100%)",
        "orb1": "rgba(255, 255, 255, 0.78)",
        "orb2": "rgba(251, 191, 36, 0.22)",
        "accent": "#c2410c",
        "accent2": "#9a3412",
        "accentSoft": "#fff7ed",
        "accentBorder": "rgba(194, 65, 12, 0.24)",
        "ink": "#1c1917",
        "muted": "#57534e",
        "pillBg": "rgba(255, 255, 255, 0.88)",
        "pillInk": "#c2410c",
        "subBg": "rgba(28, 25, 23, 0.88)",
    },
    "mint": {
        "bg": "linear-gradient(180deg, #e8fbf4 0%, #c5f2e1 52%, #9ee6cd 100%)",
        "orb1": "rgba(255, 255, 255, 0.75)",
        "orb2": "rgba(52, 211, 153, 0.28)",
        "accent": "#047857",
        "accent2": "#065f46",
        "accentSoft": "#ecfdf5",
        "accentBorder": "rgba(4, 120, 87, 0.24)",
        "ink": "#06281e",
        "muted": "#376054",
        "pillBg": "rgba(255, 255, 255, 0.88)",
        "pillInk": "#047857",
        "subBg": "rgba(15, 35, 28, 0.88)",
    },
    "indigo": {
        "bg": "linear-gradient(180deg, #eef0ff 0%, #d8dcff 52%, #bcc3ff 100%)",
        "orb1": "rgba(255, 255, 255, 0.74)",
        "orb2": "rgba(129, 140, 248, 0.34)",
        "accent": "#4338ca",
        "accent2": "#3730a3",
        "accentSoft": "#eef2ff",
        "accentBorder": "rgba(67, 56, 202, 0.24)",
        "ink": "#111430",
        "muted": "#4b5178",
        "pillBg": "rgba(255, 255, 255, 0.88)",
        "pillInk": "#4338ca",
        "subBg": "rgba(20, 23, 48, 0.88)",
    },
}


def _bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for cand in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}", f"/usr/bin/{name}"):
        if Path(cand).is_file():
            return cand
    return name


def _probe_dur(path: Path) -> float:
    out = subprocess.check_output(
        [_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def _split_subtitle_beats(spoken: str, start: float, voice_dur: float, max_chars: int = 20) -> list[dict[str, Any]]:
    """Split one spoken sentence into proportional punctuation-aligned subtitle beats."""
    clean = re.sub(r"\s+", " ", (spoken or "").strip())
    if not clean:
        return []
    raw_parts = [p.strip() for p in re.split(r"(?<=[，。！？；：、,!?;:])", clean) if p.strip()]
    merged: list[str] = []
    for part in raw_parts:
        p = part.rstrip("，。、；：,;:")
        if not p:
            continue
        if merged and len(merged[-1]) + len(p) + 1 <= max_chars:
            sep = " " if merged[-1][-1] in "？！?!" else "，"
            merged[-1] = f"{merged[-1]}{sep}{p}"
        else:
            merged.append(p)
    if not merged:
        merged = [clean.rstrip("。！？")]

    # Further split any still-overlong beat cleanly near midpoint
    final_parts: list[str] = []
    for item in merged:
        if len(item) <= max_chars + 4:
            final_parts.append(item)
        else:
            mid = len(item) // 2
            final_parts.append(item[:mid].strip())
            final_parts.append(item[mid:].strip())

    weights = [max(2, len(p)) for p in final_parts]
    total_w = float(sum(weights))
    beats: list[dict[str, Any]] = []
    cur = start
    for i, (text, w) in enumerate(zip(final_parts, weights)):
        seg = voice_dur * (w / total_w)
        end = start + voice_dur if i == len(final_parts) - 1 else cur + seg
        beats.append({"text": text, "start": round(cur, 3), "end": round(end, 3)})
        cur = end
    return beats


def _mix_story_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path | None,
    bgm_vol: float,
    voice_cues: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> None:
    cmd = [_bin("ffmpeg"), "-y", "-loglevel", "error"]
    parts: list[str] = []
    labels: list[str] = []
    idx = 0

    if bgm_path and bgm_path.is_file():
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path)]
        parts.append(
            f"[{idx}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"afade=t=in:st=0:d=0.45,afade=t=out:st={max(0.0, duration - 1.2):.3f}:d=1.2,"
            f"volume={bgm_vol:.3f}[bgm]"
        )
        labels.append("[bgm]")
        idx += 1
    else:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={duration:.3f}"]
        parts.append(f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[bgm]")
        labels.append("[bgm]")
        idx += 1

    for vc in voice_cues:
        wav = vc.get("wav")
        if wav and Path(wav).is_file():
            cmd += ["-i", str(wav)]
            ms = int(round(vc["voiceStart"] * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume=1.18[v{idx}]"
            )
            labels.append(f"[v{idx}]")
            idx += 1

    for t, p, vol in sfx_cues:
        if p and p.is_file() and 0.0 <= t < duration:
            cmd += ["-i", str(p)]
            ms = int(round(t * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume={vol:.3f}[s{idx}]"
            )
            labels.append(f"[s{idx}]")
            idx += 1

    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        + "alimiter=limit=0.92:attack=5:release=60[out]"
    )
    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[out]",
        "-t", f"{duration:.3f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True)


def compile_product_story_demo(
    spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    """Compile a general-purpose `product-story-demo` spec into self-contained HTML + WAV."""
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = str(spec.get("aspect", "3:4")).strip()
    dw, dh = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    width = int(spec.get("width", dw))
    height = int(spec.get("height", dh))
    fps = int(spec.get("fps", 30))

    raw_scenes = list(spec.get("scenes") or [])
    if not raw_scenes:
        raise ValueError("product-story-demo requires a non-empty `scenes` list.")

    # Step 1: Synthesize all spoken lines via studio_voice (single source of truth)
    spoken_indices: list[int] = []
    spoken_texts: list[str] = []
    for idx, sc in enumerate(raw_scenes):
        txt = str(sc.get("spoken") or "").strip()
        if txt:
            spoken_indices.append(idx)
            spoken_texts.append(txt)

    voice_map: dict[int, tuple[str, float]] = {}
    if spoken_texts:
        if tts_mode == "none":
            for si, txt in zip(spoken_indices, spoken_texts):
                est = max(2.0, round(len(txt) * 0.165, 2))
                voice_map[si] = ("", est)
        else:
            import studio_voice  # noqa: E402

            gender = str(spec.get("voiceGender", "female")).strip().lower()
            if gender not in ("male", "female"):
                gender = "female"
            default_rate = "+12%" if gender == "female" else "+10%"
            rate = str(spec.get("voiceRate", default_rate))
            vdir = out_dir / "assets/voice"
            vdir.mkdir(parents=True, exist_ok=True)
            wav_paths = studio_voice.synthesize_studio_edge(
                spoken_texts,
                vdir,
                voice_gender=gender,
                rate=rate,
            )
            for si, wp in zip(spoken_indices, wav_paths):
                voice_map[si] = (str(wp), round(_probe_dur(Path(wp)), 3))

    # Step 2: Build tight, audio-locked scene timeline + SFX cues + subtitle beats
    narr_sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_pop = narr_sfx_dir / "sfx-pop.wav"
    sfx_click = narr_sfx_dir / "scrapbook-click.wav"
    sfx_whoosh = narr_sfx_dir / "sfx-whoosh.wav"
    sfx_ding = narr_sfx_dir / "sfx-ding.wav"

    scenes_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    sfx_cues: list[tuple[float, Path, float]] = []

    cursor_t = 0.0
    for idx, sc in enumerate(raw_scenes):
        stype = str(sc.get("type") or "kinetic-title").strip()
        pre_pad = float(sc.get("prePad", 0.12 if idx == 0 else 0.18))
        post_pad = float(sc.get("postPad", 0.55 if stype == "outro-brand" else 0.26))
        default_min = {
            "opener-laptop": 3.4,
            "kinetic-title": 2.4,
            "prompt-chat": 3.8,
            "perspective-showcase": 4.2,
            "scene-gallery": 4.6,
            "outro-brand": 3.2,
        }.get(stype, 3.0)
        min_dur = float(sc.get("minDuration", default_min))

        wav_path, vdur = voice_map.get(idx, ("", 0.0))
        dur = max(min_dur, round(pre_pad + vdur + post_pad, 3)) if vdur > 0 else max(min_dur, float(sc.get("duration", default_min)))
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)

        if vdur > 0:
            v_start = round(start_t + pre_pad, 3)
            voice_cues.append({"sceneIdx": idx, "voiceStart": v_start, "voiceDur": vdur, "wav": wav_path})
            sub_beats.extend(_split_subtitle_beats(str(sc.get("spoken", "")), v_start, vdur))

        # Scene-appropriate subtle SFX cues
        if idx > 0 and stype != "outro-brand" and sfx_whoosh.is_file():
            sfx_cues.append((start_t, sfx_whoosh, 0.20))
        if stype == "opener-laptop" and sfx_click.is_file():
            sfx_cues.append((round(start_t + dur * 0.58, 3), sfx_click, 0.45))
        elif stype == "prompt-chat" and sfx_click.is_file():
            sfx_cues.append((round(start_t + dur * 0.72, 3), sfx_click, 0.48))
        elif stype == "perspective-showcase" and sfx_pop.is_file():
            sfx_cues.append((round(start_t + 0.22, 3), sfx_pop, 0.28))
        elif stype == "outro-brand" and sfx_ding.is_file():
            sfx_cues.append((round(start_t + 0.08, 3), sfx_ding, 0.36))

        entry = dict(sc)
        entry["type"] = stype
        entry["start"] = start_t
        entry["end"] = end_t
        entry["duration"] = round(dur, 3)
        scenes_tl.append(entry)
        cursor_t = end_t

    total_duration = round(cursor_t, 3)

    # Step 3: Select studio BGM & mix audio
    tracks_dir = STUDIO_ROOT / "assets/music/tracks"
    bgm_path: Path | None = None
    if bgm_arg == "none":
        bgm_path = None
    elif bgm_arg not in ("auto", "default", "procedural"):
        cand = Path(bgm_arg)
        if not cand.is_absolute():
            cand = (spec_dir / cand).resolve()
        if cand.is_file():
            bgm_path = cand
    else:
        riley = tracks_dir / "life-of-riley.mp3"
        funk = tracks_dir / "cold-funk.mp3"
        bgm_path = riley if riley.is_file() else (funk if funk.is_file() else None)

    bgm_vol = float(spec.get("bgmVolume", 0.14 if voice_cues else 0.36))
    audio_wav = out_dir / "assets/audio.wav"
    _mix_story_audio(audio_wav, total_duration, bgm_path, bgm_vol, voice_cues, sfx_cues)

    # Step 4: Prepare studio fonts & palette
    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="doubao-clean")
    theme_cfg = spec.get("theme") or {}
    palette_id = str(theme_cfg.get("palette") or spec.get("palette") or "sky").strip().lower()
    pal = dict(PALETTES.get(palette_id, PALETTES["sky"]))
    if theme_cfg.get("accent"):
        pal["accent"] = str(theme_cfg["accent"])

    brand = spec.get("brand") or {}
    logo_image = str(brand.get("logoImage") or spec.get("logoImage") or "").strip()
    brand_name = str(brand.get("name") or spec.get("title") or "Product Demo")

    payload = {
        "duration": total_duration,
        "width": width,
        "height": height,
        "fps": fps,
        "brand": {
            "name": brand_name,
            "appName": str(brand.get("appName") or "AI Workspace"),
            "logoImage": logo_image,
            "tagline": str(brand.get("tagline") or ""),
            "cta": str(brand.get("cta") or ""),
        },
        "palette": pal,
        "scenes": scenes_tl,
        "subs": sub_beats,
    }

    html_str = _build_story_demo_html(spec, payload, font_css, font_loader_html)
    (out_dir / "index.html").write_text(html_str, encoding="utf-8")

    tl = {
        "mechanism": "product-story-demo",
        "width": width,
        "height": height,
        "fps": fps,
        "duration": total_duration,
        "bgmSource": bgm_path.name if bgm_path else "none",
        "voiceCount": len(voice_cues),
        "sceneCount": len(scenes_tl),
        "scenes": [{"idx": i, "type": s["type"], "start": s["start"], "end": s["end"]} for i, s in enumerate(scenes_tl)],
    }
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    return tl


def _build_story_demo_html(
    spec: dict[str, Any],
    payload: dict[str, Any],
    font_css: str,
    font_loader_html: str,
) -> str:
    width = payload["width"]
    height = payload["height"]
    fps = payload["fps"]
    duration = payload["duration"]
    pal = payload["palette"]
    title_esc = html_lib.escape(str(spec.get("title") or payload["brand"]["name"]))
    payload_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")

    scale = min(width / 1080.0, height / 1440.0)
    ox = (width - 1080.0 * scale) / 2.0
    oy = (height - 1440.0 * scale) / 2.0

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={width},height={height},initial-scale=1" />
<title>{title_esc}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  :root {{
    --accent: {pal["accent"]};
    --accent-2: {pal["accent2"]};
    --accent-soft: {pal["accentSoft"]};
    --accent-border: {pal["accentBorder"]};
    --ink: {pal["ink"]};
    --muted: {pal["muted"]};
    --pill-bg: {pal["pillBg"]};
    --pill-ink: {pal["pillInk"]};
    --sub-bg: {pal["subBg"]};
  }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: #dcebff;
    font-family: var(--font-sans, "Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif);
    color: var(--ink);
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}
  #stage-root {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background: {pal["bg"]};
  }}
  #canvas-1080 {{
    position: absolute; left: {ox:.2f}px; top: {oy:.2f}px; width: 1080px; height: 1440px;
    transform: scale({scale:.6f}); transform-origin: top left; overflow: hidden;
    background: {pal["bg"]};
  }}
  .studio-orb {{
    position: absolute; border-radius: 50%; pointer-events: none; filter: blur(60px);
  }}
  .display {{
    font-family: var(--font-display, "Noto Sans SC", "Space Grotesk", sans-serif);
    text-wrap: balance;
  }}
  .serif {{
    font-family: var(--font-serif, "Noto Serif SC", "Songti SC", Georgia, serif);
  }}
  .num {{
    font-family: var(--font-num, "Space Grotesk", "Barlow Condensed", sans-serif);
  }}
  .mono {{
    font-family: var(--font-mono, "Space Grotesk", "SF Mono", Menlo, monospace);
  }}

  /* Scene container */
  #scene-host {{
    position: absolute; inset: 0; z-index: 10;
    perspective: 1600px; transform-style: preserve-3d;
  }}

  /* Floating macOS window */
  .mac-window {{
    background: #ffffff;
    border-radius: 30px;
    border: 1.5px solid rgba(255, 255, 255, 0.92);
    box-shadow:
      0 34px 92px rgba(20, 52, 118, 0.17),
      0 8px 24px rgba(15, 23, 42, 0.08);
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}
  .mac-window.dark {{
    background: #101626;
    border: 1.5px solid rgba(148, 163, 184, 0.22);
    box-shadow:
      0 38px 100px rgba(8, 18, 48, 0.34),
      0 10px 28px rgba(15, 23, 42, 0.20);
  }}
  .mac-bar {{
    height: 54px; padding: 0 24px;
    display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1px solid rgba(15, 23, 42, 0.06);
    background: rgba(248, 250, 252, 0.92);
    flex-shrink: 0;
  }}
  .mac-window.dark .mac-bar {{
    background: rgba(18, 25, 42, 0.95);
    border-bottom-color: rgba(255, 255, 255, 0.08);
  }}
  .mac-dots {{ display: flex; gap: 9px; align-items: center; }}
  .mac-dots span {{ width: 13px; height: 13px; border-radius: 50%; display: block; }}
  .mac-title {{
    display: inline-flex; align-items: center; gap: 10px;
    font-size: 18px; font-weight: 700; color: #334155;
  }}
  .mac-window.dark .mac-title {{ color: #e2e8f0; }}
  .mac-badge {{
    font-size: 15px; font-weight: 700; color: var(--accent);
    background: var(--accent-soft); border: 1px solid var(--accent-border);
    padding: 5px 14px; border-radius: 999px;
  }}
  .mac-window.dark .mac-badge {{
    background: rgba(59, 130, 246, 0.18); color: #93c5fd; border-color: rgba(147, 197, 253, 0.28);
  }}

  /* Crisp top section kicker pill */
  .kicker-pill {{
    display: inline-flex; align-items: center; gap: 10px;
    padding: 10px 24px; border-radius: 999px;
    background: var(--pill-bg);
    border: 1.5px solid rgba(255, 255, 255, 0.95);
    box-shadow: 0 8px 26px rgba(30, 64, 175, 0.10);
    font-size: 22px; font-weight: 700; color: var(--pill-ink);
    letter-spacing: 0.03em;
  }}

  /* Animated Pointer Cursor */
  #studio-cursor {{
    position: absolute; left: 0; top: 0; z-index: 65; pointer-events: none;
    width: 56px; height: 56px; opacity: 0;
    filter: drop-shadow(0 8px 16px rgba(15, 23, 42, 0.28));
    transform-origin: 8px 6px;
  }}
  #click-ripple {{
    position: absolute; left: 0; top: 0; z-index: 60; pointer-events: none;
    width: 84px; height: 84px; margin-left: -42px; margin-top: -42px;
    border-radius: 50%; border: 4px solid var(--accent);
    opacity: 0;
  }}

  /* Clean Bottom Subtitle Pill (legible on BOTH sky-blue and pure white outro!) */
  #sub-wrap {{
    position: absolute; left: 52px; right: 52px; bottom: 54px; z-index: 90;
    display: flex; justify-content: center; pointer-events: none;
  }}
  #sub-pill {{
    display: none;
    max-width: 960px;
    padding: 15px 32px;
    border-radius: 20px;
    background: var(--sub-bg);
    color: #ffffff;
    font-size: 33px; font-weight: 700; line-height: 1.38;
    letter-spacing: 0.02em; text-align: center;
    box-shadow: 0 14px 36px rgba(15, 23, 42, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.14);
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <!-- Ambient Soft Studio Orbs -->
  <div id="orb-1" class="studio-orb" style="width:760px;height:760px;left:-140px;top:-220px;background:{pal['orb1']};"></div>
  <div id="orb-2" class="studio-orb" style="width:680px;height:680px;right:-160px;bottom:140px;background:{pal['orb2']};"></div>

  <!-- Active Scene Layer -->
  <div id="scene-host"></div>

  <!-- Crisp Vector Pointer Cursor + Click Ripple -->
  <div id="click-ripple"></div>
  <svg id="studio-cursor" viewBox="0 0 48 48" fill="none">
    <path d="M9 5L37 22.5L23.5 26.2L17.8 39.5L9 5Z" fill="#FFFFFF" stroke="#0F172A" stroke-width="3.4" stroke-linejoin="round"/>
  </svg>

  <!-- Subtitle Pill -->
  <div id="sub-wrap"><div id="sub-pill"></div></div>
</div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="auto"></audio>

<script>
const D = {payload_json};
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const easeOut = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const easeInOut = (x) => {{ const t = clamp(x, 0, 1); return t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2; }};
const easeOutBack = (x) => {{
  const t = clamp(x, 0, 1), c1 = 1.45, c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}};
const esc = (s) => String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function highlightHtml(line, hl, accentColor) {{
  const raw = String(line || "");
  if (!hl || !raw.includes(hl)) return esc(raw);
  const parts = raw.split(hl);
  return parts.map((p) => esc(p)).join(`<span style="color:${{accentColor}};">${{esc(hl)}}</span>`);
}}

function logoImgTag(size, radius, pad = 6) {{
  const src = D.brand.logoImage;
  if (!src) return "";
  return `<div style="width:${{size}}px;height:${{size}}px;border-radius:${{radius}}px;background:#ffffff;padding:${{pad}}px;box-shadow:0 8px 24px rgba(30,64,175,0.14);border:1px solid rgba(15,23,42,0.06);display:flex;align-items:center;justify-content:center;flex-shrink:0;"><img src="${{esc(src)}}" style="width:100%;height:100%;object-fit:contain;display:block;"/></div>`;
}}

function smallLogoTag(size = 26) {{
  const src = D.brand.logoImage;
  if (!src) return "";
  return `<img src="${{esc(src)}}" style="width:${{size}}px;height:${{size}}px;border-radius:7px;object-fit:contain;display:block;flex-shrink:0;"/>`;
}}

// Preload all images up front so Playwright captures zero blank frames
const allUrls = [];
if (D.brand.logoImage) allUrls.push(D.brand.logoImage);
for (const sc of D.scenes) {{
  if (sc.image) allUrls.push(sc.image);
  if (sc._frames) allUrls.push(...sc._frames);
  if (sc.items) for (const it of sc.items) {{ if (it.image) allUrls.push(it.image); if (it._frames) allUrls.push(...it._frames); }}
  if (sc.cards) for (const cd of sc.cards) {{ if (cd.image) allUrls.push(cd.image); if (cd._frames) allUrls.push(...cd._frames); }}
}}
const uniqueUrls = Array.from(new Set(allUrls.filter(Boolean)));
window.__mediaReady = Promise.all(uniqueUrls.map((u) => new Promise((resolve) => {{
  const im = new Image();
  im.onload = () => (im.decode ? im.decode().catch(() => {{}}).finally(resolve) : resolve());
  im.onerror = () => resolve();
  im.src = u;
}})));

let mountedSceneIdx = -1;
const host = $("scene-host");
const curEl = $("studio-cursor");
const ripEl = $("click-ripple");
const subEl = $("sub-pill");
const orb1 = $("orb-1");
const orb2 = $("orb-2");
const canvasEl = $("canvas-1080");

function setCursor(visible, x, y, scale = 1, rippleP = -1) {{
  if (!visible) {{
    curEl.style.opacity = "0";
    ripEl.style.opacity = "0";
    return;
  }}
  curEl.style.opacity = "1";
  curEl.style.transform = `translate(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px) scale(${{scale.toFixed(3)}})`;
  if (rippleP >= 0 && rippleP <= 1) {{
    ripEl.style.opacity = String(((1 - rippleP) * 0.72).toFixed(3));
    ripEl.style.transform = `translate(${{(x + 6).toFixed(1)}}px, ${{(y + 6).toFixed(1)}}px) scale(${{(0.35 + rippleP * 1.15).toFixed(3)}})`;
  }} else {{
    ripEl.style.opacity = "0";
  }}
}}

function mountScene(sc, idx) {{
  mountedSceneIdx = idx;
  if (sc.type === "outro-brand") {{
    canvasEl.style.background = "#ffffff";
    orb1.style.opacity = "0.28";
    orb2.style.opacity = "0.14";
  }} else {{
    canvasEl.style.background = D.palette.bg;
    orb1.style.opacity = "1";
    orb2.style.opacity = "1";
  }}

  if (sc.type === "opener-laptop") {{
    const pills = sc.pills || [D.brand.name, "智能分析", "一键生成"];
    const activeIdx = Math.min(pills.length - 1, Math.max(0, Number(sc.activePill ?? 0)));
    const pillsHtml = pills.map((p, pi) => {{
      const isAct = pi === activeIdx;
      return `<div id="op-pill-${{pi}}" data-active="${{isAct ? '1' : '0'}}" style="display:inline-flex;align-items:center;gap:10px;padding:15px 26px;border-radius:18px;font-size:24px;font-weight:700;background:#f8fafc;color:#334155;border:1.5px solid #e2e8f0;box-shadow:0 4px 12px rgba(15,23,42,0.04);">${{isAct ? smallLogoTag(26) : ""}}<span>${{esc(p)}}</span></div>`;
    }}).join("");

    host.innerHTML = `
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:56px 56px 140px;">
        ${{sc.kicker ? `<div id="op-kicker" class="kicker-pill" style="margin-bottom:36px;">${{smallLogoTag(24)}}<span>${{esc(sc.kicker)}}</span></div>` : ""}}
        <div id="op-win" class="mac-window" style="width:940px;min-height:670px;">
          <div class="mac-bar">
            <div class="mac-dots"><span style="background:#ff5f57;"></span><span style="background:#febc2e;"></span><span style="background:#28c840;"></span></div>
            <div class="mac-title">${{smallLogoTag(24)}}<span>${{esc(sc.appTitle || D.brand.appName)}}</span></div>
            <div class="mac-badge">${{esc(sc.statusBadge || "SKILL READY")}}</div>
          </div>
          <div style="flex:1;padding:64px 54px 58px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
            ${{logoImgTag(104, 28, 12)}}
            <div id="op-greet" class="display" style="margin-top:${{D.brand.logoImage ? '30px' : '8px'}};font-size:52px;font-weight:900;line-height:1.25;letter-spacing:-0.02em;color:#0f172a;">${{esc(sc.greeting || "今天有什么工作要处理？")}}</div>
            ${{sc.subGreeting ? `<div style="margin-top:14px;font-size:24px;font-weight:500;color:#64748b;">${{esc(sc.subGreeting)}}</div>` : ""}}
            <div style="width:100%;margin-top:40px;padding:24px 28px;border-radius:24px;background:#f8fafc;border:1.5px solid #e2e8f0;display:flex;align-items:center;justify-content:space-between;">
              <span style="font-size:24px;color:#94a3b8;font-weight:500;">${{esc(sc.placeholder || "输入你的需求或拖入原始数据…")}}</span>
              <span style="width:46px;height:46px;border-radius:50%;background:var(--accent);color:#fff;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:900;">↑</span>
            </div>
            <div style="margin-top:30px;display:flex;flex-wrap:wrap;gap:14px;justify-content:center;">${{pillsHtml}}</div>
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "kinetic-title") {{
    const lines = sc.lines || [sc.title || ""];
    const hl = sc.highlight || "";
    const linesHtml = lines.map((ln, li) => {{
      const isSecond = li > 0;
      const sz = Number(sc.fontSize || (lines.length >= 3 ? 66 : 76));
      return `<div id="kt-l-${{li}}" class="display" style="font-size:${{sz}}px;font-weight:900;line-height:1.28;letter-spacing:-0.02em;color:#0f172a;margin-top:${{isSecond ? '12px' : '0'}};">${{highlightHtml(ln, hl, D.palette.accent)}}</div>`;
    }}).join("");

    host.innerHTML = `
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:80px 72px 160px;text-align:center;">
        ${{sc.kicker ? `<div id="kt-kicker" class="kicker-pill" style="margin-bottom:44px;">${{smallLogoTag(24)}}<span>${{esc(sc.kicker)}}</span></div>` : ""}}
        <div id="kt-stack" style="display:flex;flex-direction:column;align-items:center;">${{linesHtml}}</div>
        ${{sc.caption ? `<div id="kt-cap" style="margin-top:46px;padding:16px 32px;border-radius:18px;background:rgba(255,255,255,0.72);border:1.5px solid rgba(255,255,255,0.92);font-size:26px;font-weight:600;color:var(--muted);box-shadow:0 10px 28px rgba(30,64,175,0.08);">${{esc(sc.caption)}}</div>` : ""}}
      </div>`;
  }} else if (sc.type === "prompt-chat") {{
    const att = sc.attachment || null;
    const attHtml = att ? `
      <div id="pc-att" style="display:inline-flex;align-items:center;gap:14px;padding:14px 20px;border-radius:18px;background:#f1f5f9;border:1.5px solid #e2e8f0;margin-bottom:22px;">
        <div style="width:44px;height:44px;border-radius:12px;background:var(--accent-soft);color:var(--accent);display:flex;align-items:center;justify-content:center;font-weight:900;font-size:18px;" class="mono">${{esc(att.badge || "CSV")}}</div>
        <div style="text-align:left;">
          <div style="font-size:21px;font-weight:700;color:#0f172a;">${{esc(att.name || "data.csv")}}</div>
          <div style="font-size:16px;font-weight:500;color:#64748b;">${{esc(att.meta || "原始数据附件")}}</div>
        </div>
      </div>` : "";

    host.innerHTML = `
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:56px 56px 140px;">
        ${{sc.kicker ? `<div id="pc-kicker" class="kicker-pill" style="margin-bottom:32px;">${{smallLogoTag(24)}}<span>${{esc(sc.kicker)}}</span></div>` : ""}}
        <div id="pc-win" class="mac-window" style="width:940px;min-height:660px;">
          <div class="mac-bar">
            <div class="mac-dots"><span style="background:#ff5f57;"></span><span style="background:#febc2e;"></span><span style="background:#28c840;"></span></div>
            <div class="mac-title">${{smallLogoTag(24)}}<span>${{esc(sc.windowTitle || D.brand.appName)}}</span></div>
            <div class="mac-badge">${{esc(sc.skillTag || D.brand.name)}}</div>
          </div>
          <div style="flex:1;padding:44px 46px;display:flex;flex-direction:column;justify-content:space-between;">
            <div>
              <div style="display:flex;align-items:center;gap:14px;margin-bottom:28px;">
                ${{logoImgTag(56, 16, 6)}}
                <div>
                  <div style="font-size:26px;font-weight:800;color:#0f172a;">${{esc(sc.skillTag || D.brand.name)}}</div>
                  <div style="font-size:18px;font-weight:500;color:#64748b;">${{esc(sc.skillDesc || "已就绪 · 直接输入数据与表达目标")}}</div>
                </div>
              </div>
              ${{attHtml}}
              <div style="padding:28px 30px;border-radius:24px;background:#f8fafc;border:2px solid var(--accent-border);min-height:220px;display:flex;flex-direction:column;justify-content:space-between;">
                <div style="font-size:30px;font-weight:700;line-height:1.5;color:#0f172a;">
                  <span id="pc-typed"></span><span id="pc-caret" style="display:inline-block;width:4px;height:32px;background:var(--accent);vertical-align:-5px;margin-left:3px;border-radius:2px;"></span>
                </div>
                <div style="display:flex;align-items:center;justify-content:space-between;margin-top:24px;padding-top:16px;border-top:1px solid #e2e8f0;">
                  <div style="display:inline-flex;align-items:center;gap:8px;padding:8px 16px;border-radius:12px;background:var(--accent-soft);color:var(--accent);font-size:19px;font-weight:700;">
                    ${{smallLogoTag(20)}}<span>/${{esc(sc.skillTag || D.brand.name)}}</span>
                  </div>
                  <div id="pc-send" style="width:54px;height:54px;border-radius:50%;background:var(--accent);color:#fff;display:flex;align-items:center;justify-content:center;font-size:26px;font-weight:900;box-shadow:0 8px 20px rgba(37,99,235,0.34);">↑</div>
                </div>
              </div>
            </div>
            <div id="pc-reply" style="margin-top:22px;padding:18px 24px;border-radius:18px;background:var(--accent-soft);border:1.5px solid var(--accent-border);display:flex;align-items:center;gap:14px;opacity:0;">
              ${{smallLogoTag(28)}}
              <span style="font-size:22px;font-weight:700;color:var(--accent-2);">${{esc(sc.replyStatus || "正在理解数据口径并生成专业成品…")}}</span>
            </div>
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "perspective-showcase") {{
    const isDark = String(sc.cardTheme || "light") === "dark";
    const items = (sc.items && sc.items.length) ? sc.items : [{{
      image: sc.image || "",
      _frames: sc._frames || [],
      badge: sc.badge || "",
      title: sc.itemTitle || "",
      fit: sc.fit || "contain",
      bg: sc.canvasBg || (isDark ? "#0d1220" : "#ffffff"),
    }}];
    host.innerHTML = `
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-start;padding:74px 48px 144px;">
        <div id="ps-head" style="width:980px;display:flex;flex-direction:column;align-items:center;text-align:center;margin-bottom:30px;">
          ${{sc.kicker ? `<div class="kicker-pill" style="margin-bottom:18px;">${{smallLogoTag(22)}}<span>${{esc(sc.kicker)}}</span></div>` : ""}}
          <div class="display" style="font-size:52px;font-weight:900;line-height:1.22;letter-spacing:-0.02em;color:#0f172a;">${{highlightHtml(sc.title || "", sc.highlight || "", D.palette.accent)}}</div>
          ${{sc.subtitle ? `<div style="margin-top:10px;font-size:25px;font-weight:600;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>
        <div id="ps-win" class="mac-window ${{isDark ? 'dark' : ''}}" style="width:984px;height:780px;position:relative;">
          <div class="mac-bar">
            <div class="mac-dots"><span style="background:#ff5f57;"></span><span style="background:#febc2e;"></span><span style="background:#28c840;"></span></div>
            <div class="mac-title">${{smallLogoTag(22)}}<span id="ps-wtitle">${{esc(sc.windowTitle || items[0].title || D.brand.name)}}</span></div>
            <div id="ps-wbadge" class="mac-badge">${{esc(items[0].badge || sc.badge || "LIVE")}}</div>
          </div>
          <div id="ps-canvas" style="flex:1;position:relative;overflow:hidden;background:${{items[0].bg || (isDark ? '#0d1220' : '#ffffff')}};display:flex;align-items:center;justify-content:center;padding:22px;">
            <img id="ps-img" src="${{esc(items[0].image || '')}}" style="width:100%;height:100%;object-fit:${{items[0].fit || 'contain'}};display:block;transform-origin:center center;" />
          </div>
        </div>
        <div style="margin-top:22px;display:flex;align-items:center;justify-content:center;gap:16px;">
          ${{items.length > 1 ? `<div id="ps-dots" style="display:inline-flex;gap:8px;padding:12px 18px;border-radius:999px;background:rgba(15,23,42,0.82);box-shadow:0 8px 22px rgba(15,23,42,0.14);">${{items.map((_, di) => `<span id="ps-dot-${{di}}" style="width:10px;height:10px;border-radius:999px;background:rgba(255,255,255,0.4);"></span>`).join("")}}</div>` : ""}}
          ${{sc.floatingChip ? `<div id="ps-chip" style="display:inline-flex;align-items:center;gap:12px;padding:13px 26px;border-radius:999px;background:#ffffff;border:1.5px solid var(--accent-border);box-shadow:0 12px 30px rgba(30,64,175,0.12);font-size:23px;font-weight:700;color:#0f172a;"><span style="width:10px;height:10px;border-radius:50%;background:var(--accent);"></span><span id="ps-chip-txt">${{esc(sc.floatingChip)}}</span></div>` : ""}}
        </div>
      </div>`;
  }} else if (sc.type === "scene-gallery") {{
    const cards = sc.cards || [];
    const first = cards[0] || {{}};
    const tabsHtml = cards.map((cd, ci) => `<div id="sg-tab-${{ci}}" style="padding:10px 22px;border-radius:999px;font-size:21px;font-weight:700;background:rgba(255,255,255,0.72);color:#475569;border:1.5px solid rgba(255,255,255,0.9);">${{esc(cd.label || `0${{ci+1}}`)}}</div>`).join("");
    host.innerHTML = `
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-start;padding:74px 48px 150px;">
        ${{cards.length > 1 ? `<div style="display:flex;gap:12px;margin-bottom:24px;">${{tabsHtml}}</div>` : ""}}
        <div id="sg-win" class="mac-window ${{first.cardTheme === 'dark' ? 'dark' : ''}}" style="width:984px;height:760px;">
          <div class="mac-bar">
            <div class="mac-dots"><span style="background:#ff5f57;"></span><span style="background:#febc2e;"></span><span style="background:#28c840;"></span></div>
            <div class="mac-title">${{smallLogoTag(22)}}<span id="sg-wtitle">${{esc(first.label || sc.heading || "")}}</span></div>
            <div id="sg-wtag" class="mac-badge">${{esc(first.tag || "SHOWCASE")}}</div>
          </div>
          <div id="sg-canvas" style="flex:1;position:relative;overflow:hidden;background:${{first.cardTheme === 'dark' ? '#0e1424' : '#ffffff'}};padding:18px;display:flex;align-items:center;justify-content:center;">
            <img id="sg-img" src="${{esc(first.image || '')}}" style="width:100%;height:100%;object-fit:${{first.fit || 'contain'}};display:block;transform-origin:center center;" />
          </div>
        </div>
        <div id="sg-cap" style="margin-top:42px;text-align:center;max-width:940px;">
          ${{sc.kicker ? `<div style="font-size:23px;font-weight:800;letter-spacing:0.06em;color:var(--accent);margin-bottom:10px;">${{esc(sc.kicker)}}</div>` : ""}}
          <div class="display" style="font-size:56px;font-weight:900;line-height:1.22;letter-spacing:-0.02em;color:#0f172a;">${{highlightHtml(sc.heading || "", sc.highlight || "", D.palette.accent)}}</div>
          ${{sc.subheading ? `<div style="margin-top:12px;font-size:27px;font-weight:600;color:var(--muted);">${{esc(sc.subheading)}}</div>` : ""}}
        </div>
      </div>`;
  }} else if (sc.type === "outro-brand") {{
    host.innerHTML = `
      <div id="ob-wrap" style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:80px 72px 150px;text-align:center;">
        <div id="ob-logo">${{logoImgTag(164, 42, 18)}}</div>
        <div id="ob-brand" class="display" style="margin-top:${{D.brand.logoImage ? '42px' : '0'}};font-size:74px;font-weight:900;letter-spacing:-0.025em;color:#0f172a;line-height:1.15;">${{esc(sc.brandTitle || D.brand.name)}}</div>
        <div id="ob-slogan" class="serif" style="margin-top:24px;font-size:36px;font-weight:700;color:#334155;line-height:1.4;max-width:860px;">${{esc(sc.slogan || D.brand.tagline)}}</div>
        ${{(sc.cta || D.brand.cta) ? `<div id="ob-cta" style="margin-top:46px;display:inline-flex;align-items:center;gap:12px;padding:18px 38px;border-radius:999px;background:var(--accent);color:#ffffff;font-size:26px;font-weight:800;box-shadow:0 16px 40px rgba(37,99,235,0.28);">${{esc(sc.cta || D.brand.cta)}}</div>` : ""}}
        ${{sc.footnote ? `<div id="ob-foot" class="mono" style="margin-top:24px;font-size:21px;font-weight:600;color:#64748b;">${{esc(sc.footnote)}}</div>` : ""}}
      </div>`;
  }}
}}

let lastRenderedSrc = "";

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);

  // Subtle ambient background float
  orb1.style.transform = `translate(${{(Math.sin(t * 0.45) * 24).toFixed(1)}}px, ${{(Math.cos(t * 0.35) * 18).toFixed(1)}}px)`;
  orb2.style.transform = `translate(${{(Math.cos(t * 0.4) * 28).toFixed(1)}}px, ${{(Math.sin(t * 0.3) * 22).toFixed(1)}}px)`;

  // Subtitle pill update (single source of truth)
  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{
      activeSub = sb.text;
      break;
    }}
  }}
  if (activeSub) {{
    subEl.style.display = "block";
    subEl.textContent = activeSub;
  }} else {{
    subEl.style.display = "none";
  }}

  // Find active scene
  let scIdx = D.scenes.length - 1;
  for (let i = 0; i < D.scenes.length; i++) {{
    if (t >= D.scenes[i].start && t < D.scenes[i].end) {{ scIdx = i; break; }}
  }}
  const sc = D.scenes[scIdx];
  if (mountedSceneIdx !== scIdx) {{
    mountScene(sc, scIdx);
    lastRenderedSrc = "";
  }}

  const lt = Math.max(0, t - sc.start);
  const dur = Math.max(0.1, sc.duration);
  const p = clamp(lt / dur, 0, 1);

  if (sc.type === "opener-laptop") {{
    const win = $("op-win");
    // Readable immediately at t=0.00s! Smoothly glides from slight perspective tilt to crisp hero angle.
    const settle = easeOut(clamp(p / 0.45, 0, 1));
    const rx = 8 - settle * 5.5;
    const ry = -6 + settle * 4.5;
    const scVal = 0.94 + settle * 0.06 + p * 0.025;
    win.style.transform = `perspective(1500px) rotateX(${{rx.toFixed(2)}}deg) rotateY(${{ry.toFixed(2)}}deg) scale(${{scVal.toFixed(4)}})`;

    const activeIdx = Math.min((sc.pills || [1]).length - 1, Math.max(0, Number(sc.activePill ?? 0)));
    const targetPill = $(`op-pill-${{activeIdx}}`);
    const clickP = 0.58;
    const clicked = p >= clickP;

    // Cursor glides from lower-right onto the lower-right corner of the target skill pill so label stays unobstructed
    const moveP = easeInOut(clamp((p - 0.12) / (clickP - 0.12), 0, 1));
    const startX = 860, startY = 1090;
    const endX = 418 + activeIdx * 175, endY = 964;
    const cx = startX + (endX - startX) * moveP;
    const cy = startY + (endY - startY) * moveP;
    const pressDip = (p >= clickP && p < clickP + 0.09) ? (1 - 0.16 * Math.sin(((p - clickP) / 0.09) * Math.PI)) : 1.0;
    const ripP = clicked ? clamp((p - clickP) / 0.22, 0, 1) : -1;
    setCursor(p >= 0.08, cx, cy, pressDip, ripP);

    if (targetPill) {{
      if (clicked) {{
        const popScale = 1 + 0.06 * Math.sin(clamp((p - clickP) / 0.14, 0, 1) * Math.PI);
        targetPill.style.background = D.palette.accent;
        targetPill.style.color = "#ffffff";
        targetPill.style.borderColor = D.palette.accent;
        targetPill.style.boxShadow = "0 12px 28px rgba(37,99,235,0.32)";
        targetPill.style.transform = `scale(${{popScale.toFixed(3)}})`;
      }} else {{
        targetPill.style.background = "#f8fafc";
        targetPill.style.color = "#334155";
        targetPill.style.borderColor = "#e2e8f0";
        targetPill.style.transform = "scale(1)";
      }}
    }}
  }} else if (sc.type === "kinetic-title") {{
    setCursor(false, 0, 0);
    const lines = sc.lines || [sc.title || ""];
    lines.forEach((_, li) => {{
      const el = $(`kt-l-${{li}}`);
      if (!el) return;
      const delay = li * 0.16;
      const prog = easeOutBack(clamp((p - delay) / 0.26, 0, 1));
      const op = clamp((p - delay) / 0.14, 0, 1);
      el.style.opacity = String(op.toFixed(3));
      el.style.transform = `translateY(${{((1 - prog) * 44).toFixed(1)}}px) scale(${{(0.92 + prog * 0.08).toFixed(3)}})`;
    }});
    const cap = $("kt-cap");
    if (cap) {{
      const cp = easeOut(clamp((p - 0.34) / 0.24, 0, 1));
      cap.style.opacity = String(cp.toFixed(3));
      cap.style.transform = `translateY(${{((1 - cp) * 24).toFixed(1)}}px)`;
    }}
  }} else if (sc.type === "prompt-chat") {{
    const win = $("pc-win");
    const enter = easeOut(clamp(p / 0.22, 0, 1));
    win.style.transform = `perspective(1500px) rotateX(${{(4 - enter * 4).toFixed(2)}}deg) translateY(${{((1 - enter) * 32).toFixed(1)}}px) scale(${{(0.96 + enter * 0.04).toFixed(4)}})`;

    const fullPrompt = String(sc.prompt || "");
    const typeP = clamp((p - 0.08) / 0.56, 0, 1);
    const chars = Math.min(fullPrompt.length, Math.max(1, Math.floor(typeP * fullPrompt.length)));
    const typedEl = $("pc-typed");
    if (typedEl) typedEl.textContent = fullPrompt.slice(0, chars);
    const caret = $("pc-caret");
    if (caret) caret.style.opacity = (p < 0.72 && Math.floor(lt * 3.5) % 2 === 0) ? "1" : "0";

    const sendP = 0.72;
    const moveP = easeInOut(clamp((p - 0.42) / (sendP - 0.42), 0, 1));
    const cx = 740 + (888 - 740) * moveP;
    const cy = 990 + (822 - 990) * moveP;
    const clicked = p >= sendP;
    const pressDip = (p >= sendP && p < sendP + 0.08) ? 0.84 : 1.0;
    const ripP = clicked ? clamp((p - sendP) / 0.20, 0, 1) : -1;
    setCursor(p >= 0.40, cx, cy, pressDip, ripP);

    const sendBtn = $("pc-send");
    if (sendBtn) sendBtn.style.transform = (p >= sendP && p < sendP + 0.08) ? "scale(0.86)" : "scale(1)";

    const reply = $("pc-reply");
    if (reply) {{
      const rp = easeOut(clamp((p - sendP - 0.03) / 0.16, 0, 1));
      reply.style.opacity = String(rp.toFixed(3));
      reply.style.transform = `translateY(${{((1 - rp) * 18).toFixed(1)}}px)`;
    }}
  }} else if (sc.type === "perspective-showcase") {{
    const items = (sc.items && sc.items.length) ? sc.items : [{{
      image: sc.image || "", _frames: sc._frames || [], badge: sc.badge || "", title: sc.itemTitle || "", fit: sc.fit || "contain", bg: sc.canvasBg || ""
    }}];
    const ii = Math.min(items.length - 1, Math.floor(p * items.length));
    const itemP = clamp((p * items.length) - ii, 0, 1);
    const item = items[ii];

    const win = $("ps-win");
    const enter = easeOut(clamp(p / 0.18, 0, 1));
    const tiltDir = (scIdx % 2 === 0) ? -1 : 1;
    const ry = tiltDir * (5.5 - p * 8.0);
    const rx = 3.5 - p * 2.5;
    win.style.transform = `perspective(1550px) rotateY(${{ry.toFixed(2)}}deg) rotateX(${{rx.toFixed(2)}}deg) translateY(${{((1 - enter) * 28).toFixed(1)}}px)`;

    const wtitle = $("ps-wtitle");
    if (wtitle) wtitle.textContent = item.title || sc.windowTitle || D.brand.name;
    const wbadge = $("ps-wbadge");
    if (wbadge) wbadge.textContent = item.badge || sc.badge || "LIVE";

    const imgEl = $("ps-img");
    const src = (item._frames && item._frames.length)
      ? item._frames[Math.min(item._frames.length - 1, Math.floor(itemP * (item._frames.length - 1)))]
      : (item.image || "");
    if (imgEl && src) {{
      if (src !== lastRenderedSrc) {{
        lastRenderedSrc = src;
        imgEl.src = src;
        try {{ await imgEl.decode(); }} catch (_) {{}}
      }}
      imgEl.style.objectFit = item.fit || "contain";
      const z = 1.0 + easeInOut(itemP) * 0.065;
      imgEl.style.transform = `scale(${{z.toFixed(4)}})`;
    }}
    const canvasBox = $("ps-canvas");
    if (canvasBox && item.bg) canvasBox.style.background = item.bg;

    for (let di = 0; di < items.length; di++) {{
      const dot = $(`ps-dot-${{di}}`);
      if (!dot) continue;
      dot.style.width = di === ii ? "26px" : "10px";
      dot.style.background = di === ii ? "#ffffff" : "rgba(255,255,255,0.42)";
    }}
    const chipTxt = $("ps-chip-txt");
    if (chipTxt && item.chip) chipTxt.textContent = item.chip;

    // Optional gentle pointer hover across showcase
    if (sc.showCursor) {{
      const mx = 740 - easeInOut(p) * 210;
      const my = 790 - Math.sin(p * Math.PI) * 140;
      setCursor(true, mx, my, 1.0, -1);
    }} else {{
      setCursor(false, 0, 0);
    }}
  }} else if (sc.type === "scene-gallery") {{
    setCursor(false, 0, 0);
    const cards = sc.cards || [];
    if (cards.length) {{
      const ci = Math.min(cards.length - 1, Math.floor(p * cards.length));
      const cp = clamp((p * cards.length) - ci, 0, 1);
      const card = cards[ci];

      const win = $("sg-win");
      const isDark = card.cardTheme === "dark";
      win.className = isDark ? "mac-window dark" : "mac-window";
      const slideIn = easeOut(clamp(cp / 0.16, 0, 1));
      win.style.transform = `translateY(${{((1 - slideIn) * 18).toFixed(1)}}px) scale(${{(0.985 + slideIn * 0.015).toFixed(4)}})`;

      const canvasBox = $("sg-canvas");
      if (canvasBox) canvasBox.style.background = card.bg || (isDark ? "#0e1424" : "#ffffff");
      const wt = $("sg-wtitle"); if (wt) wt.textContent = card.label || sc.heading || "";
      const wg = $("sg-wtag"); if (wg) wg.textContent = card.tag || "SHOWCASE";

      const imgEl = $("sg-img");
      const src = (card._frames && card._frames.length)
        ? card._frames[Math.min(card._frames.length - 1, Math.floor(cp * (card._frames.length - 1)))]
        : (card.image || "");
      if (imgEl && src) {{
        if (src !== lastRenderedSrc) {{
          lastRenderedSrc = src;
          imgEl.src = src;
          try {{ await imgEl.decode(); }} catch (_) {{}}
        }}
        imgEl.style.objectFit = card.fit || "contain";
        imgEl.style.transform = `scale(${{(1.0 + easeInOut(cp) * 0.055).toFixed(4)}})`;
      }}

      cards.forEach((_, ti) => {{
        const tab = $(`sg-tab-${{ti}}`);
        if (!tab) return;
        if (ti === ci) {{
          tab.style.background = D.palette.accent;
          tab.style.color = "#ffffff";
          tab.style.borderColor = D.palette.accent;
          tab.style.boxShadow = "0 10px 24px rgba(37,99,235,0.26)";
        }} else {{
          tab.style.background = "rgba(255,255,255,0.74)";
          tab.style.color = "#475569";
          tab.style.borderColor = "rgba(255,255,255,0.92)";
          tab.style.boxShadow = "none";
        }}
      }});
    }}
  }} else if (sc.type === "outro-brand") {{
    setCursor(false, 0, 0);
    const wrap = $("ob-wrap");
    const pop = easeOutBack(clamp(p / 0.30, 0, 1));
    const op = clamp(p / 0.16, 0, 1);
    if (wrap) {{
      wrap.style.opacity = String(op.toFixed(3));
      wrap.style.transform = `scale(${{(0.90 + pop * 0.10).toFixed(4)}})`;
    }}
  }}
}};

window.__seek = (t) => window.__seekAsync(t);
window.__seekAsync(0);

// Click-to-preview playback in browser
const audioEl = $("master-audio");
let rafId = null;
function tick() {{
  if (!audioEl.paused) {{
    window.__seekAsync(audioEl.currentTime);
    rafId = requestAnimationFrame(tick);
  }}
}}
document.body.addEventListener("click", () => {{
  if (audioEl.paused) {{
    audioEl.play().then(() => {{ rafId = requestAnimationFrame(tick); }}).catch(() => {{}});
  }} else {{
    audioEl.pause();
    if (rafId) cancelAnimationFrame(rafId);
  }}
}});
</script>
</body>
</html>"""
