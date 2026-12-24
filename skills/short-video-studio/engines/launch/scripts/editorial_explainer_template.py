#!/usr/bin/env python3
"""General-purpose Narrated Editorial Data & Skill Explainer Compiler (`editorial-explainer`).

Modeled on high-retention pure-code knowledge explainer films (warm drafting grid paper +
crisp Noto Serif SC editorial headlines + brick-red hand-drawn underlines & callout spotlights +
2.2x interactive magnifier loupe + live embedded document preview + full synced voiceover):

- 100% deterministic HTML + CSS + SVG + locked multi-weight typography (`studio_fonts.py`,
  default preset `editorial-serif`: Noto Serif SC 600/700/900 + Noto Sans SC + Barlow Condensed).
- Audio-first timeline driven by unified `studio_voice.py` narration (single-source-of-truth
  punctuation-paced subtitles + soft ducked BGM + subtle tactile paper/click/chime SFX).
- Authentic official icon support via `brand.logoImage` (hidden cleanly when omitted; zero
  fabricated placeholder icons).

Composable universal scene types (`spec["scenes"]`):
  1. `agenda-cards`      — Warm grid paper opener ("我们要讲三件事。" style): bold serif headline
                           with animated brick-red underline + 3 sequential numbered cards (`01/02/03`)
  2. `thesis-compare`    — Problem vs Solution / Old vs New two-card editorial breakdown
  3. `chart-spotlight`   — Full real chart + animated 2.2x MAGNIFIER LOUPE zooming onto exact
                           annotations (`callouts[{ label, sublabel, x, y, zoom? }]`) via curved SVG arrow
  4. `doc-embed-demo`    — Interactive document/weekly-report embed mockup (e.g. Feishu Doc) showing
                           real embedded editable cards + live cursor hover & edit-toolbar trigger
  5. `catalog-gallery`   — Multi-category reference/gallery showcase with animated category pills
                           and crisp chart transitions (e.g. 6 OWID themes / 161 charts)
  6. `outro-card`        — Warm editorial takeaway card with real official logo + summary + CTA pill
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

EDITORIAL_EXPLAINER_MECHANISMS = ("editorial-explainer",)

PALETTES: dict[str, dict[str, str]] = {
    "warm-paper": {
        "bg": "#f6f2e8",
        "grid": "rgba(155, 142, 118, 0.16)",
        "cardBg": "#fffdf9",
        "cardBorder": "rgba(130, 116, 94, 0.22)",
        "ink": "#1a1815",
        "muted": "#5d564c",
        "accent": "#c84b31",
        "accentSoft": "rgba(200, 75, 49, 0.10)",
        "accent2": "#2563eb",
        "accent2Soft": "rgba(37, 99, 235, 0.10)",
        "numColor": "#b8a992",
        "subBg": "rgba(26, 24, 21, 0.90)",
    },
    "swiss-cream": {
        "bg": "#eeede7",
        "grid": "rgba(110, 110, 102, 0.14)",
        "cardBg": "#ffffff",
        "cardBorder": "rgba(30, 30, 28, 0.14)",
        "ink": "#121210",
        "muted": "#555550",
        "accent": "#e0531f",
        "accentSoft": "rgba(224, 83, 31, 0.11)",
        "accent2": "#0f766e",
        "accent2Soft": "rgba(15, 118, 110, 0.10)",
        "numColor": "#a8a69e",
        "subBg": "rgba(18, 18, 16, 0.90)",
    },
    "slate-lab": {
        "bg": "#f2f5f9",
        "grid": "rgba(100, 116, 139, 0.14)",
        "cardBg": "#ffffff",
        "cardBorder": "rgba(100, 116, 139, 0.22)",
        "ink": "#0f172a",
        "muted": "#475569",
        "accent": "#2563eb",
        "accentSoft": "rgba(37, 99, 235, 0.10)",
        "accent2": "#d97706",
        "accent2Soft": "rgba(217, 119, 6, 0.12)",
        "numColor": "#94a3b8",
        "subBg": "rgba(15, 23, 42, 0.90)",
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


def _split_subtitle_beats(spoken: str, start: float, voice_dur: float, max_chars: int = 21) -> list[dict[str, Any]]:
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


def _mix_explainer_audio(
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
                f"adelay={ms}|{ms},volume=1.20[v{idx}]"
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


def compile_editorial_explainer(
    spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = str(spec.get("aspect", "3:4")).strip()
    dw, dh = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    width = int(spec.get("width", dw))
    height = int(spec.get("height", dh))
    fps = int(spec.get("fps", 30))

    raw_scenes = list(spec.get("scenes") or [])
    if not raw_scenes:
        raise ValueError("editorial-explainer requires a non-empty `scenes` list.")

    # Step 1: Synthesize all narration lines via unified studio_voice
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
                voice_map[si] = ("", max(2.2, round(len(txt) * 0.165, 2)))
        else:
            import studio_voice  # noqa: E402

            gender = str(spec.get("voiceGender", "male")).strip().lower()
            if gender not in ("male", "female"):
                gender = "male"
            default_rate = "+10%" if gender == "male" else "+12%"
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

    # Step 2: Audio-locked scene timeline + subtle paper/click/chime SFX
    narr_sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_paper = narr_sfx_dir / "scrapbook-paper-turn.wav"
    sfx_click = narr_sfx_dir / "scrapbook-click.wav"
    sfx_pop = narr_sfx_dir / "sfx-pop.wav"
    sfx_ding = narr_sfx_dir / "sfx-ding.wav"

    scenes_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    sfx_cues: list[tuple[float, Path, float]] = []

    cursor_t = 0.0
    for idx, sc in enumerate(raw_scenes):
        stype = str(sc.get("type") or "agenda-cards").strip()
        pre_pad = float(sc.get("prePad", 0.12 if idx == 0 else 0.22))
        post_pad = float(sc.get("postPad", 0.55 if stype == "outro-card" else 0.30))
        default_min = {
            "agenda-cards": 3.8,
            "thesis-compare": 4.2,
            "interactive-workflow": 6.0,
            "chart-spotlight": 5.2,
            "doc-embed-demo": 6.5,
            "catalog-gallery": 5.4,
            "outro-card": 3.4,
        }.get(stype, 3.6)
        min_dur = float(sc.get("minDuration", default_min))

        wav_path, vdur = voice_map.get(idx, ("", 0.0))
        dur = max(min_dur, round(pre_pad + vdur + post_pad, 3)) if vdur > 0 else max(min_dur, float(sc.get("duration", default_min)))
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)

        if vdur > 0:
            v_start = round(start_t + pre_pad, 3)
            voice_cues.append({"sceneIdx": idx, "voiceStart": v_start, "voiceDur": vdur, "wav": wav_path})
            sub_beats.extend(_split_subtitle_beats(str(sc.get("spoken", "")), v_start, vdur))

        if idx > 0 and sfx_paper.is_file():
            sfx_cues.append((start_t, sfx_paper, 0.24))
        if stype == "interactive-workflow":
            if sfx_click.is_file():
                sfx_cues.append((round(start_t + dur * 0.34, 3), sfx_click, 0.42))
                sfx_cues.append((round(start_t + dur * 0.90, 3), sfx_click, 0.38))
            if sfx_pop.is_file():
                sfx_cues.append((round(start_t + dur * 0.62, 3), sfx_pop, 0.30))
        elif stype == "chart-spotlight" and sfx_pop.is_file():
            sfx_cues.append((round(start_t + dur * 0.24, 3), sfx_pop, 0.24))
        elif stype == "doc-embed-demo":
            if sfx_click.is_file():
                sfx_cues.append((round(start_t + dur * 0.38, 3), sfx_click, 0.40))
                sfx_cues.append((round(start_t + dur * 0.62, 3), sfx_click, 0.40))
            if sfx_pop.is_file():
                sfx_cues.append((round(start_t + dur * 0.78, 3), sfx_pop, 0.28))
        elif stype == "outro-card" and sfx_ding.is_file():
            sfx_cues.append((round(start_t + 0.10, 3), sfx_ding, 0.32))

        entry = dict(sc)
        entry["type"] = stype
        entry["start"] = start_t
        entry["end"] = end_t
        entry["duration"] = round(dur, 3)
        scenes_tl.append(entry)
        cursor_t = end_t

    total_duration = round(cursor_t, 3)

    # Step 3: Mix audio (clean gentle background music ducked well below narration)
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
        bgm_path = riley if riley.is_file() else None

    bgm_vol = float(spec.get("bgmVolume", 0.10 if voice_cues else 0.30))
    audio_wav = out_dir / "assets/audio.wav"
    _mix_explainer_audio(audio_wav, total_duration, bgm_path, bgm_vol, voice_cues, sfx_cues)

    # Step 4: Locked editorial fonts + palette
    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="editorial-serif")
    theme_cfg = spec.get("theme") or {}
    pal_id = str(theme_cfg.get("palette") or spec.get("palette") or "warm-paper").strip().lower()
    pal = dict(PALETTES.get(pal_id, PALETTES["warm-paper"]))
    if theme_cfg.get("accent"):
        pal["accent"] = str(theme_cfg["accent"])

    brand = spec.get("brand") or {}
    payload = {
        "duration": total_duration,
        "width": width,
        "height": height,
        "fps": fps,
        "brand": {
            "name": str(brand.get("name") or spec.get("title") or "Explainer"),
            "series": str(brand.get("series") or ""),
            "logoImage": str(brand.get("logoImage") or spec.get("logoImage") or "").strip(),
            "tagline": str(brand.get("tagline") or ""),
            "cta": str(brand.get("cta") or ""),
        },
        "palette": pal,
        "scenes": scenes_tl,
        "subs": sub_beats,
    }

    html_str = _build_editorial_html(spec, payload, font_css, font_loader_html)
    (out_dir / "index.html").write_text(html_str, encoding="utf-8")

    tl = {
        "mechanism": "editorial-explainer",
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


def _build_editorial_html(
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
    --paper: {pal["bg"]};
    --grid: {pal["grid"]};
    --card-bg: {pal["cardBg"]};
    --card-border: {pal["cardBorder"]};
    --ink: {pal["ink"]};
    --muted: {pal["muted"]};
    --accent: {pal["accent"]};
    --accent-soft: {pal["accentSoft"]};
    --accent2: {pal["accent2"]};
    --accent2-soft: {pal["accent2Soft"]};
    --num-color: {pal["numColor"]};
    --sub-bg: {pal["subBg"]};
  }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: var(--paper);
    font-family: var(--font-sans, "Noto Sans SC", "PingFang SC", sans-serif);
    color: var(--ink);
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}
  #stage-root {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background: var(--paper);
  }}
  #canvas-1080 {{
    position: absolute; left: {ox:.2f}px; top: {oy:.2f}px; width: 1080px; height: 1440px;
    transform: scale({scale:.6f}); transform-origin: top left; overflow: hidden;
    background-color: var(--paper);
    background-image:
      linear-gradient(to right, var(--grid) 1px, transparent 1px),
      linear-gradient(to bottom, var(--grid) 1px, transparent 1px);
    background-size: 36px 36px;
  }}
  .serif {{
    font-family: var(--font-serif, "Noto Serif SC", "Songti SC", Georgia, serif);
    text-wrap: balance;
  }}
  .num {{
    font-family: var(--font-num, "Barlow Condensed", "Space Grotesk", sans-serif);
  }}
  .mono {{
    font-family: var(--font-mono, "Space Grotesk", "SF Mono", Menlo, monospace);
  }}

  /* Editorial registration crosshairs & header bar */
  .crop-mark {{
    position: absolute; font-family: monospace; font-size: 18px;
    color: rgba(120, 108, 88, 0.45); pointer-events: none; z-index: 25;
  }}
  #top-bar {{
    position: absolute; left: 56px; right: 56px; top: 44px; height: 48px; z-index: 30;
    display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1.5px solid rgba(120, 108, 88, 0.24);
    padding-bottom: 10px;
  }}
  #top-brand {{
    display: inline-flex; align-items: center; gap: 11px;
    font-size: 21px; font-weight: 700; color: var(--ink);
  }}
  #top-step {{
    font-size: 20px; font-weight: 700; color: var(--accent); letter-spacing: 0.04em;
  }}

  /* Warm editorial card */
  .paper-card {{
    background: var(--card-bg);
    border: 1.5px solid var(--card-border);
    border-radius: 22px;
    box-shadow: 0 18px 44px rgba(82, 68, 46, 0.09), 0 3px 10px rgba(82, 68, 46, 0.05);
  }}

  /* Scene layer */
  #scene-host {{
    position: absolute; inset: 0; z-index: 15;
  }}

  /* Feishu-like editable doc frame */
  .doc-frame {{
    background: #ffffff;
    border: 1.5px solid rgba(15, 23, 42, 0.12);
    border-radius: 24px;
    box-shadow: 0 26px 64px rgba(45, 38, 28, 0.14);
    overflow: hidden;
    display: flex; flex-direction: column;
  }}
  .doc-chrome {{
    height: 54px; padding: 0 22px;
    background: #fafbfc; border-bottom: 1px solid #e5e7eb;
    display: flex; align-items: center; justify-content: space-between;
  }}

  /* Cursor */
  #ed-cursor {{
    position: absolute; left: 0; top: 0; z-index: 70; pointer-events: none;
    width: 48px; height: 48px; opacity: 0;
    filter: drop-shadow(0 6px 12px rgba(15,23,42,0.28));
  }}

  /* Clean Bottom Editorial Subtitle Pill */
  #sub-wrap {{
    position: absolute; left: 48px; right: 48px; bottom: 48px; z-index: 90;
    display: flex; justify-content: center; pointer-events: none;
  }}
  #sub-pill {{
    display: none;
    max-width: 970px;
    padding: 15px 32px;
    border-radius: 18px;
    background: var(--sub-bg);
    color: #faf7f0;
    font-size: 32px; font-weight: 700; line-height: 1.38;
    letter-spacing: 0.02em; text-align: center;
    box-shadow: 0 14px 34px rgba(26, 24, 21, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.12);
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <span class="crop-mark" style="left:22px;top:16px;">+</span>
  <span class="crop-mark" style="right:22px;top:16px;">+</span>
  <span class="crop-mark" style="left:22px;bottom:16px;">+</span>
  <span class="crop-mark" style="right:22px;bottom:16px;">+</span>

  <div id="top-bar">
    <div id="top-brand"></div>
    <div id="top-step" class="mono"></div>
  </div>

  <div id="scene-host"></div>

  <svg id="ed-cursor" viewBox="0 0 48 48" fill="none">
    <path d="M9 5L37 22.5L23.5 26.2L17.8 39.5L9 5Z" fill="#FFFFFF" stroke="#1a1815" stroke-width="3.4" stroke-linejoin="round"/>
  </svg>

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
const easeOutBack = (x) => {{ const t = clamp(x, 0, 1), c1 = 1.35, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); }};
const esc = (s) => String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function smallLogo(size = 28) {{
  if (!D.brand.logoImage) return "";
  return `<img src="${{esc(D.brand.logoImage)}}" style="width:${{size}}px;height:${{size}}px;border-radius:7px;object-fit:contain;display:block;flex-shrink:0;"/>`;
}}

function bigLogo(size = 128, pad = 14) {{
  if (!D.brand.logoImage) return "";
  return `<div style="width:${{size}}px;height:${{size}}px;border-radius:30px;background:#ffffff;padding:${{pad}}px;border:1.5px solid var(--card-border);box-shadow:0 14px 36px rgba(82,68,46,0.12);display:flex;align-items:center;justify-content:center;flex-shrink:0;"><img src="${{esc(D.brand.logoImage)}}" style="width:100%;height:100%;object-fit:contain;display:block;"/></div>`;
}}

function highlightWithUnderline(text, hl) {{
  const raw = String(text || "");
  if (!hl || !raw.includes(hl)) return esc(raw);
  const parts = raw.split(hl);
  return parts.map((p) => esc(p)).join(
    `<span style="position:relative;display:inline-block;color:var(--accent);">${{esc(hl)}}<svg class="hl-u" viewBox="0 0 200 14" preserveAspectRatio="none" style="position:absolute;left:-2%;right:-2%;bottom:-8px;width:104%;height:13px;overflow:visible;"><path class="hl-path" d="M2 9 Q 60 3, 120 8 T 198 6" fill="none" stroke="var(--accent)" stroke-width="4.5" stroke-linecap="round" stroke-dasharray="240" stroke-dashoffset="0"/></svg></span>`
  );
}}

// Populate persistent top bar
$("top-brand").innerHTML = `${{smallLogo(28)}}<span>${{esc(D.brand.name)}}</span>${{D.brand.series ? `<span style="color:var(--muted);font-weight:500;font-size:18px;">· ${{esc(D.brand.series)}}</span>` : ""}}`;

// Preload every image before frame 0
const allImgs = [];
if (D.brand.logoImage) allImgs.push(D.brand.logoImage);
for (const sc of D.scenes) {{
  if (sc.image) allImgs.push(sc.image);
  if (sc.resultImage) allImgs.push(sc.resultImage);
  if (sc._frames) allImgs.push(...sc._frames);
  if (sc.cards) for (const c of sc.cards) {{ if (c.image) allImgs.push(c.image); if (c._frames) allImgs.push(...c._frames); }}
  if (sc.items) for (const it of sc.items) {{ if (it.image) allImgs.push(it.image); if (it._frames) allImgs.push(...it._frames); }}
}}
window.__mediaReady = Promise.all(Array.from(new Set(allImgs.filter(Boolean))).map((u) => new Promise((resolve) => {{
  const im = new Image();
  im.onload = () => (im.decode ? im.decode().catch(() => {{}}).finally(resolve) : resolve());
  im.onerror = () => resolve();
  im.src = u;
}})));

const host = $("scene-host");
const curEl = $("ed-cursor");
const subEl = $("sub-pill");
const stepEl = $("top-step");
let mountedIdx = -1;
let lastImgSrc = "";

function canvasRect(el) {{
  const c = $("canvas-1080").getBoundingClientRect();
  const r = el.getBoundingClientRect();
  const sx = c.width / 1080, sy = c.height / 1440;
  return {{
    left: (r.left - c.left) / sx,
    top: (r.top - c.top) / sy,
    width: r.width / sx,
    height: r.height / sy,
    cx: (r.left + r.width * 0.5 - c.left) / sx,
    cy: (r.top + r.height * 0.5 - c.top) / sy,
  }};
}}

function setCursor(show, x, y, sc = 1) {{
  if (!show) {{ curEl.style.opacity = "0"; return; }}
  curEl.style.opacity = "1";
  curEl.style.transform = `translate(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px) scale(${{sc.toFixed(3)}})`;
}}

function mountScene(sc, idx) {{
  mountedIdx = idx;
  stepEl.textContent = sc.stepLabel || `0${{idx + 1}} / 0${{D.scenes.length}}`;

  if (sc.type === "agenda-cards") {{
    const cards = sc.cards || [];
    const cardsHtml = cards.map((c, ci) => `
      <div id="ag-c-${{ci}}" class="paper-card" style="padding:30px 34px;display:flex;align-items:flex-start;gap:26px;">
        <div class="serif" style="font-size:56px;font-weight:700;font-style:italic;color:var(--num-color);line-height:1;min-width:74px;">0${{ci + 1}}</div>
        <div style="flex:1;">
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="serif" style="font-size:34px;font-weight:900;color:var(--ink);line-height:1.25;">${{esc(c.title)}}</div>
            ${{c.tag ? `<span style="padding:4px 12px;border-radius:999px;background:var(--accent-soft);color:var(--accent);font-size:17px;font-weight:700;">${{esc(c.tag)}}</span>` : ""}}
          </div>
          <div style="margin-top:10px;font-size:23px;font-weight:500;color:var(--muted);line-height:1.48;">${{esc(c.desc)}}</div>
          <div id="ag-line-${{ci}}" style="margin-top:16px;height:3px;width:44px;border-radius:3px;background:var(--accent);"></div>
        </div>
      </div>`).join("");

    host.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:128px;bottom:146px;display:flex;flex-direction:column;justify-content:center;">
        ${{sc.kicker ? `<div style="font-size:22px;font-weight:700;color:var(--accent);letter-spacing:0.06em;margin-bottom:16px;">${{esc(sc.kicker)}}</div>` : ""}}
        <div class="serif" style="font-size:70px;font-weight:900;line-height:1.22;letter-spacing:-0.01em;color:var(--ink);margin-bottom:18px;">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
        ${{sc.subtitle ? `<div style="font-size:27px;font-weight:500;color:var(--muted);line-height:1.45;margin-bottom:44px;">${{esc(sc.subtitle)}}</div>` : `<div style="height:34px;"></div>`}}
        <div style="display:flex;flex-direction:column;gap:22px;">${{cardsHtml}}</div>
      </div>`;
  }} else if (sc.type === "thesis-compare") {{
    const left = sc.before || {{ title: "传统方式", points: [] }};
    const right = sc.after || {{ title: "新方案", points: [] }};
    host.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:128px;bottom:146px;display:flex;flex-direction:column;justify-content:center;">
        <div class="serif" style="font-size:56px;font-weight:900;line-height:1.24;margin-bottom:14px;">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
        ${{sc.subtitle ? `<div style="font-size:25px;color:var(--muted);margin-bottom:36px;">${{esc(sc.subtitle)}}</div>` : `<div style="height:26px;"></div>`}}
        <div id="tc-before" class="paper-card" style="padding:32px 36px;background:rgba(240,235,224,0.78);margin-bottom:26px;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;">
            <span class="serif" style="font-size:32px;font-weight:900;color:#6b6358;">${{esc(left.title)}}</span>
            <span style="padding:5px 14px;border-radius:999px;background:rgba(120,113,108,0.14);color:#57534e;font-size:18px;font-weight:700;">${{esc(left.badge || "常见痛点")}}</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:14px;">
            ${{(left.points || []).map((pt) => `<div style="display:flex;gap:14px;align-items:flex-start;font-size:24px;color:#57534e;line-height:1.45;"><span style="color:#b91c1c;font-weight:900;">✕</span><span>${{esc(pt)}}</span></div>`).join("")}}
          </div>
        </div>
        <div id="tc-after" class="paper-card" style="padding:34px 36px;border:2px solid var(--accent);box-shadow:0 22px 54px rgba(200,75,49,0.12);">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;">
            <div style="display:flex;align-items:center;gap:12px;">${{smallLogo(32)}}<span class="serif" style="font-size:34px;font-weight:900;color:var(--ink);">${{esc(right.title)}}</span></div>
            <span style="padding:6px 16px;border-radius:999px;background:var(--accent);color:#fff;font-size:18px;font-weight:700;">${{esc(right.badge || "一步到位")}}</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:16px;">
            ${{(right.points || []).map((pt, pi) => `<div id="tc-pt-${{pi}}" style="display:flex;gap:14px;align-items:flex-start;font-size:25px;font-weight:700;color:var(--ink);line-height:1.45;"><span style="color:var(--accent);font-weight:900;">✓</span><span>${{esc(pt)}}</span></div>`).join("")}}
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "interactive-workflow") {{
    const att = sc.attachment || {{ badge: "DATA", name: "sample-data.csv", meta: "原始数据文件" }};
    const steps = sc.steps || ["解析输入口径", "自动生成结构化结果", "产出可交互交付物"];
    const actions = sc.actions || ["插入协作文档", "导出高清图片", "继续对话微调"];
    const appName = sc.appName || "豆包工作";
    const modelName = sc.modelName || "豆包 2.2 Turbo";
    const skillTag = sc.skillTag || "技能助手";
    const greeting = sc.greeting || "今天有什么工作要处理？";
    const welcomeSub = sc.welcomeSub || `已为当前任务挂载 ${{skillTag}} 技能 · 支持传数出图与文档直写`;
    const sidebarTasks = sc.sidebarTasks || ["当前演示任务", "季度业务复盘", "样式参考复刻"];
    const quickPrompts = sc.quickPrompts || ["上传原始数据自动出图", "复刻参考图重点标注", "导出可编辑文档卡片"];
    const toastText = sc.toastText || "✓ 已生成可编辑卡片并写入目标文档";
    const composerPlaceholder = sc.composerPlaceholder || "继续对话微调，例如「切换配色」或「调整重点标注」...";

    host.innerHTML = `
      <div style="position:absolute;left:48px;right:48px;top:110px;bottom:140px;display:flex;flex-direction:column;">
        <div style="margin-bottom:16px;">
          <div class="serif" style="font-size:46px;font-weight:900;line-height:1.20;color:var(--ink);">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
          ${{sc.subtitle ? `<div style="margin-top:6px;font-size:22px;font-weight:500;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>

        <!-- Authentic Doubao Work Desktop Workspace Frame -->
        <div class="doc-frame" style="width:984px;height:878px;position:relative;border:1.5px solid #dbe2ea;border-radius:20px;display:flex;flex-direction:row;background:#ffffff;">
          <!-- 1. Left Authentic Doubao Work Sidebar -->
          <div style="width:196px;background:#f5f6f8;border-right:1px solid #e6e8ee;padding:16px 12px;display:flex;flex-direction:column;gap:8px;flex-shrink:0;">
            <!-- Doubao Work Brand Header -->
            <div style="display:flex;align-items:center;justify-content:space-between;padding:2px 6px 8px;">
              <div style="display:flex;align-items:center;gap:8px;">
                <svg width="26" height="26" viewBox="0 0 28 28" fill="none" style="flex-shrink:0;">
                  <rect width="28" height="28" rx="8" fill="url(#db-grad)"/>
                  <circle cx="11" cy="13" r="3" fill="#fff"/>
                  <circle cx="18.2" cy="13" r="2.2" fill="#c7ddff"/>
                  <path d="M9.5 18.8C11.5 20.6 16.5 20.6 18.5 18.8" stroke="#fff" stroke-width="2" stroke-linecap="round"/>
                  <defs><linearGradient id="db-grad" x1="0" y1="0" x2="28" y2="28" gradientUnits="userSpaceOnUse"><stop stop-color="#1664ff"/><stop offset="1" stop-color="#5b7cff"/></linearGradient></defs>
                </svg>
                <span style="font-size:16px;font-weight:800;color:#1d2129;letter-spacing:-0.01em;">${{esc(appName)}}</span>
              </div>
              <span style="font-size:13px;color:#86909c;">◧</span>
            </div>

            <!-- + New Task Pill Button -->
            <div style="display:flex;align-items:center;justify-content:space-between;padding:9px 12px;border-radius:10px;background:#ffffff;border:1px solid #e2e6ed;box-shadow:0 2px 6px rgba(15,23,42,0.04);margin-bottom:4px;">
              <span style="font-size:14px;font-weight:700;color:#1d2129;">＋ 新工作任务</span>
              <span class="mono" style="font-size:11px;color:#86909c;background:#f2f3f5;padding:2px 5px;border-radius:4px;">⌘J</span>
            </div>

            <!-- Primary Doubao Work Nav -->
            <div style="display:flex;flex-direction:column;gap:3px;font-size:14px;font-weight:600;color:#4e5969;">
              <div style="padding:7px 10px;border-radius:8px;display:flex;align-items:center;gap:8px;"><span>⌂</span><span>工作台</span></div>
              <div style="padding:7px 10px;border-radius:8px;display:flex;align-items:center;gap:8px;"><span>◎</span><span>AI 同事</span></div>
              <div style="padding:7px 10px;border-radius:8px;display:flex;align-items:center;gap:8px;"><span>⏱</span><span>自动任务</span></div>
              <div style="padding:7px 10px;border-radius:8px;display:flex;align-items:center;gap:8px;background:#e8f1ff;color:#1664ff;font-weight:800;"><span>✦</span><span>插件 · 技能</span></div>
              <div style="padding:7px 10px;border-radius:8px;display:flex;align-items:center;gap:8px;"><span>▤</span><span>资料库</span></div>
            </div>

            <div style="height:1px;background:#e6e8ee;margin:6px 4px;"></div>

            <!-- Recent Tasks -->
            <div style="font-size:12px;font-weight:700;color:#86909c;padding:0 8px;">最近任务</div>
            <div style="display:flex;flex-direction:column;gap:4px;">
              ${{sidebarTasks.map((tk, ti) => `<div style="padding:7px 10px;border-radius:8px;font-size:13px;font-weight:${{ti===0 ? '700' : '500'}};color:${{ti===0 ? '#1d2129' : '#646a73'}};background:${{ti===0 ? '#e9edf4' : 'transparent'}};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${{ti===0 ? '● ' : ''}}${{esc(tk)}}</div>`).join("")}}
            </div>

            <!-- Mounted Skill Status Card at Sidebar Footer -->
            <div style="margin-top:auto;padding:10px 10px;border-radius:10px;background:#ffffff;border:1px solid #e2e6ed;">
              <div style="display:flex;align-items:center;gap:7px;">
                ${{smallLogo(20)}}
                <div style="min-width:0;">
                  <div style="font-size:13px;font-weight:800;color:#1d2129;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${{esc(skillTag)}}</div>
                  <div style="font-size:11px;color:#00b578;font-weight:700;">● 技能已启用</div>
                </div>
              </div>
            </div>
          </div>

          <!-- 2. Right Main Doubao Work Conversation Pane -->
          <div style="flex:1;display:flex;flex-direction:column;background:#ffffff;position:relative;overflow:hidden;">
            <!-- Top Subtle Doubao Header Bar -->
            <div style="height:52px;padding:0 20px;border-bottom:1px solid #f0f2f5;display:flex;align-items:center;justify-content:space-between;flex-shrink:0;">
              <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                <span id="iw-top-title" style="font-size:16px;font-weight:800;color:#1d2129;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${{esc(sidebarTasks[0] || "新建工作任务")}}</span>
                <span style="display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:999px;background:#eef4ff;color:#1664ff;font-size:12px;font-weight:700;">${{smallLogo(15)}}<span>${{esc(skillTag)}}</span></span>
              </div>
              <div style="display:flex;align-items:center;gap:10px;flex-shrink:0;">
                <span style="padding:4px 10px;border-radius:8px;background:#f2f3f5;font-size:12px;font-weight:700;color:#4e5969;">${{esc(modelName)}} ▾</span>
                <span id="iw-phase-badge" class="mono" style="padding:4px 10px;border-radius:999px;background:var(--accent-soft);color:var(--accent);font-size:12px;font-weight:800;">● LIVE</span>
              </div>
            </div>

            <!-- Middle Canvas: Phase A Welcome Screen <-> Phase B/C Live Chat Thread -->
            <div style="flex:1;position:relative;overflow:hidden;padding:16px 22px 10px;display:flex;flex-direction:column;">
              <!-- Phase A: Authentic Doubao Work Welcome Canvas (ZERO blank void!) -->
              <div id="iw-welcome" style="position:absolute;inset:0;padding:28px 34px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:20px;">
                <div style="display:flex;align-items:center;gap:12px;">
                  <div style="width:48px;height:48px;border-radius:14px;background:#eef4ff;border:1.5px solid #cfe0ff;display:flex;align-items:center;justify-content:center;padding:7px;">
                    ${{smallLogo(34)}}
                  </div>
                  <div>
                    <div style="font-size:28px;font-weight:900;color:#1d2129;letter-spacing:-0.01em;">${{esc(greeting)}}</div>
                    <div style="font-size:15px;color:#86909c;margin-top:2px;">${{esc(welcomeSub)}}</div>
                  </div>
                </div>

                <!-- Attached Source File Preview Card in Workspace -->
                <div style="width:100%;max-width:650px;padding:14px 18px;border-radius:16px;background:#f8fafd;border:1.5px solid #e2e8f4;display:flex;align-items:center;justify-content:space-between;">
                  <div style="display:flex;align-items:center;gap:12px;">
                    <span class="mono" style="padding:6px 10px;border-radius:8px;background:#1664ff;color:#fff;font-size:13px;font-weight:800;">${{esc(att.badge)}}</span>
                    <div>
                      <div style="font-size:16px;font-weight:800;color:#1d2129;">${{esc(att.name)}}</div>
                      <div style="font-size:13px;color:#646a73;margin-top:2px;">${{esc(att.meta)}} · 已就绪待分析</div>
                    </div>
                  </div>
                  <span style="padding:5px 12px;border-radius:999px;background:#e8f8f0;color:#009965;font-size:13px;font-weight:800;">✓ 已上传</span>
                </div>

                <!-- Quick Skill Capability Pills -->
                <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:10px;max-width:660px;">
                  ${{quickPrompts.map((qp) => `<span style="padding:8px 14px;border-radius:12px;background:#f5f6f8;border:1px solid #e6e8ee;font-size:14px;font-weight:600;color:#4e5969;">✦ ${{esc(qp)}}</span>`).join("")}}
                </div>
              </div>

              <!-- Phase B & C: Authentic Doubao Work Chat Conversation Thread -->
              <div id="iw-thread" style="flex:1;display:flex;flex-direction:column;gap:10px;opacity:0;min-height:0;">
                <!-- Right-Aligned User Message Bubble -->
                <div style="align-self:flex-end;max-width:88%;padding:10px 14px;border-radius:16px 16px 4px 16px;background:#eef4ff;border:1px solid #d6e4ff;flex-shrink:0;">
                  <div style="display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:7px;background:#ffffff;border:1px solid #dbe7ff;margin-bottom:6px;">
                    <span class="mono" style="font-size:11px;font-weight:800;color:#1664ff;">${{esc(att.badge)}}</span>
                    <span style="font-size:12px;font-weight:700;color:#1d2129;">${{esc(att.name)}}</span>
                    <span style="font-size:11px;color:#86909c;">${{esc(att.meta)}}</span>
                  </div>
                  <div style="font-size:16px;font-weight:600;color:#1d2129;line-height:1.42;">${{esc(sc.prompt || "")}}</div>
                </div>

                <!-- Left-Aligned Doubao Assistant Reply Block -->
                <div style="flex:1;display:flex;flex-direction:column;gap:8px;min-height:0;">
                  <!-- Assistant Identity + Skill Tool Invocation Strip -->
                  <div style="display:flex;align-items:center;justify-content:space-between;flex-shrink:0;">
                    <div style="display:flex;align-items:center;gap:8px;">
                      <span style="width:24px;height:24px;border-radius:7px;background:#1664ff;color:#fff;font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center;">豆</span>
                      <span style="font-size:14px;font-weight:800;color:#1d2129;">${{esc(appName)}}</span>
                      <span style="display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:999px;background:#f4f6fa;border:1px solid #e2e6ed;font-size:12px;font-weight:700;color:#4e5969;">${{smallLogo(14)}}<span>已调用技能 · ${{esc(skillTag)}} ▾</span></span>
                    </div>
                  </div>

                  <!-- Live Check-Off Reasoning Steps -->
                  <div id="iw-steps" style="display:flex;gap:8px;flex-wrap:wrap;flex-shrink:0;">
                    ${{steps.map((st, si) => `<div id="iw-st-${{si}}" style="display:inline-flex;align-items:center;gap:5px;padding:4px 11px;border-radius:999px;background:#f7f8fa;border:1px solid #e5e6eb;font-size:13px;font-weight:700;color:#86909c;opacity:0.35;"><span id="iw-st-ic-${{si}}">○</span><span>${{esc(st)}}</span></div>`).join("")}}
                  </div>

                  <!-- Live Generated Interactive Chart Card Inside Reply -->
                  <div id="iw-result-box" style="flex:1;min-height:0;position:relative;border-radius:14px;background:#ffffff;border:1.5px solid #e2e6ed;padding:10px;overflow:hidden;box-shadow:0 8px 24px rgba(15,23,42,0.06);opacity:0;">
                    <img id="iw-img" src="${{esc(sc.resultImage || sc.image || '')}}" style="width:100%;height:100%;object-fit:contain;display:block;" />
                    <!-- Live Interactive VChart Hover Highlight & Tooltip -->
                    <div id="iw-hl-dot" style="position:absolute;width:20px;height:20px;margin-left:-10px;margin-top:-10px;border-radius:50%;background:rgba(22,100,255,0.22);border:3px solid #1664ff;opacity:0;pointer-events:none;"></div>
                    <div id="iw-tooltip" style="position:absolute;padding:10px 14px;border-radius:11px;background:rgba(255,255,255,0.98);border:1.5px solid #cbd5e1;box-shadow:0 12px 28px rgba(15,23,42,0.18);min-width:200px;opacity:0;pointer-events:none;">
                      <div id="iw-tt-title" style="font-size:15px;font-weight:800;color:#0f172a;margin-bottom:5px;border-bottom:1px solid #f1f5f9;padding-bottom:4px;"></div>
                      <div id="iw-tt-rows" style="display:flex;flex-direction:column;gap:3px;font-size:14px;font-weight:600;color:#334155;"></div>
                    </div>
                    <!-- Instant Inserted Toast -->
                    <div id="iw-toast" style="position:absolute;left:50%;bottom:12px;transform:translateX(-50%);padding:8px 18px;border-radius:999px;background:#047857;color:#ffffff;font-size:15px;font-weight:800;box-shadow:0 10px 24px rgba(4,120,87,0.34);opacity:0;white-space:nowrap;">${{esc(toastText)}}</div>
                  </div>

                  <!-- Action Buttons Row inside Doubao Reply -->
                  <div id="iw-actions" style="display:flex;align-items:center;justify-content:space-between;flex-shrink:0;opacity:0;">
                    <div style="display:flex;gap:8px;">
                      ${{actions.map((ac, ai) => `<span id="iw-act-${{ai}}" style="padding:6px 13px;border-radius:9px;font-size:14px;font-weight:700;background:${{ai===0 ? '#1664ff' : '#f7f8fa'}};color:${{ai===0 ? '#ffffff' : '#334155'}};border:1px solid ${{ai===0 ? '#1664ff' : '#dde1e8'}};">${{esc(ac)}}</span>`).join("")}}
                    </div>
                    <span class="mono" style="font-size:13px;color:#86909c;font-weight:600;">悬停查数 · 一键插入</span>
                  </div>
                </div>
              </div>
            </div>

            <!-- 3. Bottom Pinned Authentic Doubao Work Composer Bar -->
            <div style="padding:0 20px 14px;flex-shrink:0;">
              <div id="iw-composer" style="border-radius:16px;border:1.5px solid #d8dee9;background:#ffffff;box-shadow:0 6px 20px rgba(29,33,41,0.06);padding:10px 14px 9px;">
                <!-- Attached File Pill (shown while composing before send) -->
                <div id="iw-comp-att" style="display:inline-flex;align-items:center;gap:7px;padding:4px 10px;border-radius:8px;background:#eef4ff;border:1px solid #cfe0ff;margin-bottom:8px;">
                  <span class="mono" style="padding:2px 6px;border-radius:5px;background:#1664ff;color:#fff;font-size:11px;font-weight:800;">${{esc(att.badge)}}</span>
                  <span style="font-size:13px;font-weight:700;color:#1d2129;">${{esc(att.name)}}</span>
                  <span style="font-size:12px;color:#646a73;">${{esc(att.meta)}}</span>
                </div>
                <!-- Input Text Line -->
                <div id="iw-input-row" style="font-size:17px;font-weight:600;color:#1d2129;line-height:1.4;min-height:26px;margin-bottom:8px;">
                  <span id="iw-typed"></span><span id="iw-caret" style="display:inline-block;width:2.5px;height:18px;background:#1664ff;vertical-align:-3px;margin-left:2px;"></span>
                </div>
                <!-- Signature Doubao Work Composer Toolbar -->
                <div style="display:flex;align-items:center;justify-content:space-between;">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <span style="padding:4px 9px;border-radius:8px;background:#f5f6f8;font-size:12px;font-weight:600;color:#4e5969;">☁ 云电脑</span>
                    <span style="padding:4px 9px;border-radius:8px;background:#f5f6f8;font-size:12px;font-weight:600;color:#4e5969;">📁 项目</span>
                    <span style="display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:8px;background:#e8f1ff;border:1px solid #bfd7ff;font-size:12px;font-weight:800;color:#1664ff;">${{smallLogo(14)}}<span>技能：${{esc(skillTag)}}</span></span>
                    <span style="padding:4px 9px;border-radius:8px;background:#f5f6f8;font-size:12px;font-weight:600;color:#4e5969;">🔌 插件</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span style="font-size:14px;color:#86909c;">📎</span>
                    <div id="iw-send" style="width:32px;height:32px;border-radius:50%;background:#1664ff;color:#fff;display:flex;align-items:center;justify-content:center;font-size:17px;font-weight:900;flex-shrink:0;box-shadow:0 4px 12px rgba(22,100,255,0.28);">↑</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "chart-spotlight") {{
    const callouts = sc.callouts || [];
    const firstC = callouts[0] || {{ label: sc.caption || "", sublabel: "", x: 0.5, y: 0.5, zoom: 2.0 }};
    host.innerHTML = `
      <div style="position:absolute;left:52px;right:52px;top:114px;bottom:142px;display:flex;flex-direction:column;">
        <div style="margin-bottom:20px;">
          <div class="serif" style="font-size:48px;font-weight:900;line-height:1.22;color:var(--ink);">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
          ${{sc.subtitle ? `<div style="margin-top:8px;font-size:23px;font-weight:500;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>

        <!-- Main Full Chart Paper Mount -->
        <div id="cs-frame" class="paper-card" style="position:relative;width:976px;height:645px;padding:18px;background:#ffffff;overflow:hidden;flex-shrink:0;">
          <img id="cs-img" src="${{esc(sc.image || '')}}" style="width:100%;height:100%;object-fit:contain;display:block;" />
          <!-- Target spotlight ring on main chart -->
          <div id="cs-ring" style="position:absolute;width:62px;height:62px;margin-left:-31px;margin-top:-31px;border-radius:50%;border:4px solid var(--accent);background:rgba(200,75,49,0.14);box-shadow:0 0 0 8px rgba(200,75,49,0.12);opacity:0;pointer-events:none;"></div>
        </div>

        <!-- Lower Editorial Magnifier Loupe + Callout Explanation Card -->
        <div id="cs-loupe-row" class="paper-card" style="margin-top:22px;padding:20px 24px;height:294px;display:flex;align-items:center;gap:26px;background:#fffdf9;border:1.8px solid rgba(200,75,49,0.34);">
          <!-- 2.2x Live Magnifier Crop Viewport -->
          <div style="position:relative;width:430px;height:252px;border-radius:16px;overflow:hidden;border:2px solid var(--accent);background:#ffffff;flex-shrink:0;box-shadow:0 10px 26px rgba(200,75,49,0.14);">
            <div id="cs-mag-bg" style="position:absolute;inset:0;background-image:url('${{esc(sc.image || '')}}');background-repeat:no-repeat;"></div>
            <div id="cs-mag-badge" class="mono" style="position:absolute;left:12px;top:10px;padding:4px 10px;border-radius:999px;background:var(--accent);color:#fff;font-size:14px;font-weight:800;letter-spacing:0.06em;">细节放大</div>
          </div>
          <!-- Callout Note -->
          <div style="flex:1;display:flex;flex-direction:column;justify-content:center;">
            <div id="cs-c-idx" class="mono" style="font-size:17px;font-weight:800;color:var(--accent);letter-spacing:0.08em;margin-bottom:8px;">标注焦点 01 / 0${{Math.max(1, callouts.length)}}</div>
            <div id="cs-c-lbl" class="serif" style="font-size:33px;font-weight:900;color:var(--ink);line-height:1.28;">${{esc(firstC.label)}}</div>
            <div id="cs-c-sub" style="margin-top:10px;font-size:22px;font-weight:500;color:var(--muted);line-height:1.48;">${{esc(firstC.sublabel)}}</div>
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "doc-embed-demo") {{
    const cards = sc.cards || [];
    const first = cards[0] || {{ image: sc.image || "", label: "核心数据总览", docHeading: "1. 核心数据总览" }};
    const outline = sc.outline || cards.map((c, i) => `${{i + 1}}. ${{c.label}}`);
    const breadcrumb = sc.breadcrumb || "团队空间  ›  项目文档  ›";
    const docMeta = sc.docMeta || "协作团队 · 主汇报文档";
    const docTitle = sc.docTitle || "项目复盘文档";
    const docH1 = sc.docH1 || "季度业务复盘与数据分析";
    const pluginName = sc.pluginName || "交互卡片插件";
    const pluginDesc = sc.pluginDesc || "文档原生可编辑块<br/>后续改数不重画";
    const cardBadge = sc.cardBadge || "原生可编辑卡片";
    const commentAuthor = sc.commentAuthor || "协作同事 · 负责人";
    const commentAvatar = sc.commentAvatar || commentAuthor.slice(0, 1);
    const toastText = sc.toastText || "✓ 已同步更新至云文档 · 同事打开即看最新版";
    const editPrompt = sc.editPrompt || "「切换为深色汇报风，突出重点差异与核心指标」";
    const applyBtnText = sc.applyBtnText || "✓ 更新到当前云文档";
    const themeBtns = sc.themeButtons || ["浅色文档", "深色汇报"];
    const editTable = sc.editTable || {{
      headers: ["分组", "目标", "实际"],
      rows: [["A 组", "400", "420"], ["B 组", "350", "300"]],
      editRowIdx: 1,
      editColIdx: 2,
      beforeVal: "300",
      afterVal: "348 ✎"
    }};
    const tableHeaders = editTable.headers || ["分组", "目标", "实际"];
    const tableRows = editTable.rows || [["A 组", "400", "420"], ["B 组", "350", "300"]];
    const editRowIdx = Number(editTable.editRowIdx ?? 1);
    const editColIdx = Number(editTable.editColIdx ?? 2);
    const colTpl = `repeat(${{tableHeaders.length}}, 1fr)`;
    const tableRowsHtml = tableRows.map((row, ri) => {{
      const isEdit = ri === editRowIdx;
      const cells = row.map((cell, ci) => {{
        if (isEdit && ci === editColIdx) return `<span id="de-edit-val">${{esc(editTable.beforeVal ?? cell)}}</span>`;
        return `<span>${{esc(cell)}}</span>`;
      }}).join("");
      return `<div ${{isEdit ? 'id="de-edit-row"' : ''}} style="display:grid;grid-template-columns:${{colTpl}};padding:7px 10px;border-top:1px solid #f1f5f9;${{isEdit ? 'background:#eff6ff;font-weight:800;color:#1d4ed8;' : ''}}">${{cells}}</div>`;
    }}).join("");

    host.innerHTML = `
      <div style="position:absolute;left:48px;right:48px;top:110px;bottom:140px;display:flex;flex-direction:column;">
        <div style="margin-bottom:16px;">
          <div class="serif" style="font-size:46px;font-weight:900;line-height:1.20;color:var(--ink);">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
          ${{sc.subtitle ? `<div style="margin-top:6px;font-size:22px;font-weight:500;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>

        <!-- Authentic Feishu Cloud Doc Frame -->
        <div id="de-doc" class="doc-frame" style="width:984px;height:878px;position:relative;border:1.5px solid #dbe2ea;border-radius:20px;">
          <!-- 1. Authentic Feishu Cloud Doc Top Header Bar -->
          <div style="height:54px;padding:0 16px;background:#ffffff;border-bottom:1px solid #e5e6eb;display:flex;align-items:center;justify-content:space-between;flex-shrink:0;">
            <div style="display:flex;align-items:center;gap:10px;min-width:0;">
              <span style="font-size:15px;color:#646a73;display:inline-flex;gap:8px;align-items:center;"><span>☰</span><span>⌂</span></span>
              <!-- Authentic Feishu Doc Blue Page Glyph -->
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" style="flex-shrink:0;">
                <rect x="2" y="2" width="20" height="20" rx="5" fill="#3370ff"/>
                <path d="M7 8.5H17M7 12H15M7 15.5H12.5" stroke="#fff" stroke-width="1.9" stroke-linecap="round"/>
              </svg>
              <div style="min-width:0;">
                <div style="font-size:14px;font-weight:700;color:#1f2329;display:flex;align-items:center;gap:6px;white-space:nowrap;">
                  <span style="color:#8f959e;font-weight:500;">${{esc(breadcrumb)}}</span>
                  <span>${{esc(docTitle)}}</span>
                  <span style="padding:1px 6px;border-radius:4px;background:#f2f3f5;color:#646a73;font-size:11px;font-weight:600;">L1-公开</span>
                </div>
                <div style="font-size:11px;color:#8f959e;margin-top:1px;">最近修改: 刚刚 · 已自动保存至飞书云文档</div>
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
              <div style="display:flex;margin-right:2px;">
                <span style="width:24px;height:24px;border-radius:50%;background:#3370ff;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff;">陈</span>
                <span style="width:24px;height:24px;border-radius:50%;background:#00b578;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff;margin-left:-7px;">李</span>
                <span style="width:24px;height:24px;border-radius:50%;background:#f59e0b;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff;margin-left:-7px;">王</span>
              </div>
              <span style="padding:5px 13px;border-radius:6px;background:#3370ff;color:#ffffff;font-size:13px;font-weight:700;">🌐 分享</span>
              <span style="font-size:14px;color:#646a73;padding:0 2px;">💬</span>
              <span style="font-size:14px;color:#646a73;padding:0 2px;">🔍</span>
              <span style="padding:4px 9px;border-radius:999px;background:#eef2ff;color:#3370ff;font-size:12px;font-weight:700;">✦ 问问豆包</span>
            </div>
          </div>

          <!-- 2. Authentic Feishu Split Layout: Left Outline + Main Doc Canvas -->
          <div style="flex:1;display:flex;overflow:hidden;background:#ffffff;position:relative;">
            <!-- Left Outline Sidebar -->
            <div style="width:184px;border-right:1px solid #eff0f1;background:#fafbfc;padding:16px 12px;display:flex;flex-direction:column;gap:6px;flex-shrink:0;">
              <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:700;color:#8f959e;padding:0 6px 6px;">
                <span>文档目录</span><span>«</span>
              </div>
              <div style="font-size:13px;font-weight:800;color:#1f2329;padding:4px 6px 6px;line-height:1.35;">${{esc(docTitle)}}</div>
              ${{outline.map((ol, oi) => `<div id="de-ol-${{oi}}" style="padding:7px 9px;border-radius:6px;border-left:3px solid transparent;font-size:14px;font-weight:600;color:#646a73;line-height:1.35;">${{esc(ol)}}</div>`).join("")}}
              <div style="margin-top:auto;padding:10px;border-radius:10px;background:#eff6ff;border:1px solid #dbeafe;">
                <div style="display:flex;align-items:center;gap:6px;font-size:13px;font-weight:800;color:#1d4ed8;">${{smallLogo(18)}}<span>${{esc(pluginName)}}</span></div>
                <div style="margin-top:4px;font-size:12px;color:#475569;line-height:1.4;">${{pluginDesc}}</div>
              </div>
            </div>

            <!-- Main Feishu Doc Body -->
            <div style="flex:1;padding:18px 24px 16px;display:flex;flex-direction:column;position:relative;overflow:hidden;background:#ffffff;">
              <!-- Feishu Doc H1 & Meta -->
              <div style="font-size:26px;font-weight:900;color:#1f2329;line-height:1.25;">${{esc(docH1)}}</div>
              <div style="margin-top:5px;display:flex;align-items:center;gap:10px;font-size:13px;color:#8f959e;">
                <span>${{esc(docMeta)}}</span><span>·</span><span id="de-mode-tag" style="color:#00b578;font-weight:700;">● 卡片可交互</span>
              </div>

              <!-- Feishu Callout Block -->
              <div style="margin-top:10px;padding:10px 14px;border-radius:9px;background:#f0f4ff;border:1px solid #d6e4ff;border-left:4px solid #3370ff;font-size:15px;color:#1f2329;line-height:1.42;display:flex;align-items:center;gap:9px;">
                <span style="font-size:17px;">💡</span>
                <span id="de-callout-txt" style="font-weight:600;">${{esc(first.callout || "关键指标已嵌入文档卡片，支持悬停查数与侧栏实时微调")}}</span>
              </div>

              <!-- Section H2 inside Feishu Doc -->
              <div id="de-sec-title" style="margin-top:12px;margin-bottom:8px;font-size:19px;font-weight:800;color:#1f2329;display:flex;align-items:center;justify-content:space-between;">
                <span>${{esc(first.docHeading || "1. 核心数据总览")}}</span>
                <span id="de-sec-chip" style="font-size:12px;font-weight:700;color:#3370ff;background:#eef4ff;padding:3px 10px;border-radius:6px;">${{esc(cardBadge)}}</span>
              </div>

              <!-- Embedded Feishu Chart Block (authentic Feishu floating bar + top-right controls + tooltip!) -->
              <div id="de-card-box" style="flex:1;min-height:0;position:relative;border-radius:11px;border:1.8px solid #dee0e3;background:#ffffff;padding:10px;overflow:hidden;">
                <img id="de-img" src="${{esc(first.image || '')}}" style="width:100%;height:100%;object-fit:contain;display:block;" />

                <!-- Authentic Feishu Top-Center Block Floating Pill -->
                <div id="de-feishu-bar" style="position:absolute;top:10px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:9px;padding:5px 13px;border-radius:8px;background:#ffffff;border:1px solid #dee0e3;box-shadow:0 8px 22px rgba(31,35,41,0.12);font-size:13px;font-weight:700;color:#1f2329;opacity:0;white-space:nowrap;z-index:20;">
                  <span style="color:#646a73;">🔗</span>
                  <span style="color:#e5e6eb;">|</span>
                  <span style="color:#646a73;">⇄</span>
                  <span style="color:#e5e6eb;">|</span>
                  <span id="de-btn-edit" style="color:#3370ff;display:inline-flex;align-items:center;gap:4px;">${{smallLogo(15)}}<span>编辑数据</span></span>
                  <span style="color:#e5e6eb;">|</span>
                  <span id="de-btn-theme">🎨 切风格</span>
                  <span style="color:#e5e6eb;">|</span>
                  <span style="color:#646a73;">💬</span>
                </div>

                <!-- Authentic Feishu Card Top-Right Mini Controls -->
                <div style="position:absolute;top:10px;right:10px;display:flex;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(255,255,255,0.94);border:1px solid #e5e6eb;font-size:12px;color:#646a73;z-index:15;">
                  <span>▸</span><span>📋</span><span>🔍</span><span>⋯</span>
                </div>

                <!-- Live VChart Hover Highlight Dot & Tooltip inside Feishu Doc -->
                <div id="de-hl-dot" style="position:absolute;width:18px;height:18px;margin-left:-9px;margin-top:-9px;border-radius:50%;background:rgba(51,112,255,0.22);border:3px solid #3370ff;opacity:0;pointer-events:none;z-index:18;"></div>
                <div id="de-vtip" style="position:absolute;padding:10px 14px;border-radius:10px;background:rgba(255,255,255,0.98);border:1.5px solid #cbd5e1;box-shadow:0 12px 28px rgba(15,23,42,0.18);min-width:190px;opacity:0;pointer-events:none;z-index:22;">
                  <div id="de-vtip-t" style="font-size:15px;font-weight:800;color:#0f172a;margin-bottom:4px;"></div>
                  <div id="de-vtip-b" style="font-size:14px;font-weight:600;color:#475569;line-height:1.45;"></div>
                </div>

                <!-- Feishu Sync Toast cleanly positioned at top of card (ZERO overlap with H1 or bottom-right comment!) -->
                <div id="de-toast" style="position:absolute;left:50%;top:12px;transform:translateX(-50%);padding:8px 18px;border-radius:999px;background:#047857;color:#ffffff;font-size:14px;font-weight:700;box-shadow:0 10px 24px rgba(4,120,87,0.30);opacity:0;white-space:nowrap;z-index:25;">${{esc(toastText)}}</div>

                <!-- Feishu Inline Collaborator Comment Popover -->
                <div id="de-comment" style="position:absolute;right:12px;bottom:12px;width:296px;padding:11px 14px;border-radius:12px;background:#ffffff;border:1.5px solid #3370ff;box-shadow:0 14px 32px rgba(51,112,255,0.20);opacity:0;z-index:24;">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:5px;">
                    <span style="width:22px;height:22px;border-radius:50%;background:#00b578;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;">${{esc(commentAvatar)}}</span>
                    <span style="font-size:14px;font-weight:800;color:#1f2329;">${{esc(commentAuthor)}}</span>
                    <span style="font-size:12px;color:#8f959e;margin-left:auto;">刚刚</span>
                  </div>
                  <div style="font-size:14px;color:#334155;line-height:1.45;">${{esc(sc.commentText || "重点和趋势一眼看清，下午复盘会直接投这份云文档 👍")}}</div>
                </div>
              </div>

              <!-- Slide-in Right Feishu Editor Drawer (for Live Re-editing Demo!) -->
              <div id="de-drawer" style="position:absolute;top:0;right:0;bottom:0;width:292px;background:#ffffff;border-left:1.5px solid #dbe2ea;box-shadow:-12px 0 36px rgba(15,23,42,0.12);padding:18px 16px;display:flex;flex-direction:column;gap:14px;transform:translateX(320px);z-index:35;">
                <div style="display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #eff0f1;padding-bottom:10px;">
                  <div style="display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800;color:#1f2329;">${{smallLogo(20)}}<span>编辑文档卡片</span></div>
                  <span style="font-size:12px;color:#00b578;font-weight:700;">● 实时同步</span>
                </div>
                <div style="font-size:13px;font-weight:700;color:#646a73;">1. 直接修改数据</div>
                <div style="border:1px solid #e5e7eb;border-radius:10px;overflow:hidden;font-size:13px;">
                  <div style="display:grid;grid-template-columns:${{colTpl}};background:#f8fafc;padding:6px 10px;font-weight:700;color:#64748b;">${{tableHeaders.map((h) => `<span>${{esc(h)}}</span>`).join("")}}</div>
                  ${{tableRowsHtml}}
                </div>
                <div style="font-size:13px;font-weight:700;color:#646a73;">2. 一键切换汇报风格</div>
                <div style="display:flex;gap:8px;">
                  <span id="de-th-light" style="flex:1;text-align:center;padding:8px;border-radius:8px;border:1.5px solid #cbd5e1;font-size:13px;font-weight:700;background:#ffffff;color:#334155;">${{esc(themeBtns[0] || "浅色文档")}}</span>
                  <span id="de-th-dark" style="flex:1;text-align:center;padding:8px;border-radius:8px;border:1.5px solid #1e293b;font-size:13px;font-weight:700;background:#0e1d18;color:#ffffff;">${{esc(themeBtns[1] || "深色汇报")}}</span>
                </div>
                <div style="font-size:13px;font-weight:700;color:#646a73;">3. 对话式微调指令</div>
                <div style="padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;color:#1e293b;line-height:1.45;">
                  ${{esc(editPrompt)}}
                </div>
                <div id="de-apply-btn" style="margin-top:auto;padding:11px;border-radius:10px;background:#3370ff;color:#ffffff;text-align:center;font-size:14px;font-weight:800;box-shadow:0 8px 18px rgba(51,112,255,0.28);">${{esc(applyBtnText)}}</div>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }} else if (sc.type === "catalog-gallery") {{
    const cats = sc.categories || [];
    const items = sc.items || [];
    const first = items[0] || {{ image: "", title: "", note: "", catIdx: 0 }};
    host.innerHTML = `
      <div style="position:absolute;left:52px;right:52px;top:114px;bottom:142px;display:flex;flex-direction:column;">
        <div style="margin-bottom:18px;">
          <div class="serif" style="font-size:48px;font-weight:900;line-height:1.22;color:var(--ink);">${{highlightWithUnderline(sc.title || "", sc.highlight || "")}}</div>
          ${{sc.subtitle ? `<div style="margin-top:8px;font-size:23px;font-weight:500;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>

        <!-- 6 Category Pills -->
        <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px;">
          ${{cats.map((ct, ci) => `<span id="cg-cat-${{ci}}" style="padding:8px 18px;border-radius:999px;font-size:19px;font-weight:700;background:var(--card-bg);border:1.5px solid var(--card-border);color:var(--muted);">${{esc(ct)}}</span>`).join("")}}
        </div>

        <!-- Real Chart Showcase Stage -->
        <div class="paper-card" style="width:976px;height:690px;padding:18px;background:#ffffff;overflow:hidden;position:relative;flex-shrink:0;">
          <img id="cg-img" src="${{esc(first.image || '')}}" style="width:100%;height:100%;object-fit:contain;display:block;transform-origin:center center;" />
        </div>

        <!-- Caption Strip Below -->
        <div class="paper-card" style="margin-top:18px;padding:18px 26px;display:flex;align-items:center;justify-content:space-between;background:#fffdf9;">
          <div>
            <div id="cg-it-title" class="serif" style="font-size:27px;font-weight:900;color:var(--ink);">${{esc(first.title)}}</div>
            <div id="cg-it-note" style="margin-top:4px;font-size:20px;color:var(--muted);">${{esc(first.note)}}</div>
          </div>
          <div id="cg-it-badge" class="mono" style="padding:8px 18px;border-radius:999px;background:var(--accent-soft);color:var(--accent);font-size:18px;font-weight:800;white-space:nowrap;">${{esc(first.badge || "参考图复刻")}}</div>
        </div>
      </div>`;
  }} else if (sc.type === "outro-card") {{
    const bullets = sc.bullets || [];
    host.innerHTML = `
      <div id="oc-wrap" style="position:absolute;left:64px;right:64px;top:132px;bottom:146px;display:flex;flex-direction:column;align-items:center;justify-content:center;">
        <div class="paper-card" style="width:100%;padding:64px 56px;display:flex;flex-direction:column;align-items:center;text-align:center;border:2px solid var(--card-border);">
          ${{bigLogo(132, 16)}}
          <div class="serif" style="margin-top:${{D.brand.logoImage ? '34px' : '0'}};font-size:64px;font-weight:900;color:var(--ink);line-height:1.18;">${{esc(sc.brandTitle || D.brand.name)}}</div>
          <div style="margin-top:18px;font-size:28px;font-weight:600;color:var(--muted);line-height:1.45;max-width:780px;">${{esc(sc.slogan || D.brand.tagline)}}</div>
          ${{bullets.length ? `<div style="margin-top:36px;width:100%;display:flex;flex-direction:column;gap:14px;text-align:left;padding:24px 28px;border-radius:18px;background:var(--paper);border:1px solid var(--card-border);">${{bullets.map((b, bi) => `<div style="display:flex;align-items:center;gap:14px;font-size:24px;font-weight:700;color:var(--ink);"><span class="serif" style="font-style:italic;color:var(--accent);font-size:26px;">0${{bi+1}}</span><span>${{esc(b)}}</span></div>`).join("")}}</div>` : ""}}
          ${{(sc.cta || D.brand.cta) ? `<div style="margin-top:40px;padding:18px 40px;border-radius:999px;background:var(--accent);color:#ffffff;font-size:26px;font-weight:800;box-shadow:0 14px 34px rgba(200,75,49,0.28);">${{esc(sc.cta || D.brand.cta)}}</div>` : ""}}
          ${{sc.footnote ? `<div class="mono" style="margin-top:20px;font-size:20px;color:var(--muted);">${{esc(sc.footnote)}}</div>` : ""}}
        </div>
      </div>`;
  }}
}}

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);

  // Subtitle pill update (single source of truth)
  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{ activeSub = sb.text; break; }}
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
  if (mountedIdx !== scIdx) {{
    mountScene(sc, scIdx);
    lastImgSrc = "";
  }}

  const lt = Math.max(0, t - sc.start);
  const dur = Math.max(0.1, sc.duration);
  const p = clamp(lt / dur, 0, 1);

  // Animate hand-drawn underline on active scene headline
  const hlPaths = host.querySelectorAll(".hl-path");
  const uProg = easeOut(clamp((p + 0.05) / 0.25, 0, 1));
  hlPaths.forEach((path) => {{
    path.style.strokeDashoffset = String((240 * (1 - uProg)).toFixed(1));
  }});

  if (sc.type === "agenda-cards") {{
    setCursor(false, 0, 0);
    const cards = sc.cards || [];
    cards.forEach((_, ci) => {{
      const el = $(`ag-c-${{ci}}`);
      if (!el) return;
      // Card 0 is already visible at t=0.00s for instant golden-hook readability!
      const delay = ci === 0 ? 0.0 : 0.14 + ci * 0.16;
      const cp = ci === 0 ? 1.0 : easeOut(clamp((p - delay) / 0.22, 0, 1));
      el.style.opacity = String(ci === 0 ? 1 : cp.toFixed(3));
      el.style.transform = `translateY(${{((1 - cp) * 28).toFixed(1)}}px)`;
      const bar = $(`ag-line-${{ci}}`);
      if (bar) bar.style.width = `${{(44 + cp * 56).toFixed(0)}}px`;
    }});
  }} else if (sc.type === "thesis-compare") {{
    setCursor(false, 0, 0);
    const bEl = $("tc-before");
    const aEl = $("tc-after");
    const bp = easeOut(clamp(p / 0.22, 0, 1));
    const ap = easeOut(clamp((p - 0.26) / 0.24, 0, 1));
    if (bEl) {{ bEl.style.opacity = String((0.4 + bp * 0.6).toFixed(3)); bEl.style.transform = `translateY(${{((1 - bp) * 20).toFixed(1)}}px)`; }}
    if (aEl) {{ aEl.style.opacity = String(ap.toFixed(3)); aEl.style.transform = `translateY(${{((1 - ap) * 32).toFixed(1)}}px) scale(${{(0.96 + ap * 0.04).toFixed(4)}})`; }}
  }} else if (sc.type === "interactive-workflow") {{
    const fullPrompt = String(sc.prompt || "");
    const sent = p >= 0.35;
    const welEl = $("iw-welcome");
    const thrEl = $("iw-thread");
    const compAtt = $("iw-comp-att");
    const inputRow = $("iw-input-row");
    const typedEl = $("iw-typed");
    const caret = $("iw-caret");
    const sendBtn = $("iw-send");

    // Transition smoothly between Doubao Work Welcome Canvas (0–34%) and Chat Thread (35%–100%)
    if (!sent) {{
      if (welEl) {{ welEl.style.opacity = "1"; welEl.style.pointerEvents = "auto"; }}
      if (thrEl) {{ thrEl.style.opacity = "0"; }}
      if (compAtt) compAtt.style.display = "inline-flex";
      if (inputRow) inputRow.style.color = "#1d2129";
      const typeP = clamp(p / 0.30, 0, 1);
      if (typedEl) typedEl.textContent = fullPrompt.slice(0, Math.max(1, Math.floor(typeP * fullPrompt.length)));
      if (caret) caret.style.opacity = (Math.floor(lt * 4) % 2 === 0) ? "1" : "0";
    }} else {{
      const tp = easeOut(clamp((p - 0.35) / 0.08, 0, 1));
      if (welEl) {{ welEl.style.opacity = String((1 - tp).toFixed(3)); welEl.style.pointerEvents = "none"; }}
      if (thrEl) {{ thrEl.style.opacity = String(tp.toFixed(3)); }}
      if (compAtt) compAtt.style.display = "none";
      if (inputRow) inputRow.style.color = "#a3aab4";
      if (typedEl) typedEl.textContent = sc.composerPlaceholder || "继续对话微调，例如「切换配色」或「调整重点标注」...";
      if (caret) caret.style.opacity = "0";
    }}

    if (sendBtn) {{
      sendBtn.style.transform = (p >= 0.32 && p < 0.37) ? "scale(0.84)" : "scale(1)";
      sendBtn.style.background = sent ? "#cbd5e1" : "#1664ff";
    }}

    // Step chips check off cleanly from 38% to 56%
    const steps = sc.steps || [];
    steps.forEach((_, si) => {{
      const stEl = $(`iw-st-${{si}}`);
      const icEl = $(`iw-st-ic-${{si}}`);
      if (!stEl || !icEl) return;
      const threshold = 0.38 + si * (0.17 / Math.max(1, steps.length));
      if (p >= threshold) {{
        stEl.style.opacity = "1";
        stEl.style.borderColor = "#10b981";
        stEl.style.background = "#ecfdf5";
        stEl.style.color = "#047857";
        icEl.textContent = "✓";
      }} else {{
        stEl.style.opacity = "0.40";
        stEl.style.borderColor = "#e5e6eb";
        stEl.style.background = "#f7f8fa";
        stEl.style.color = "#86909c";
        icEl.textContent = "○";
      }}
    }});

    // Result chart appears at 55% inside Doubao reply bubble and becomes interactive!
    const resBox = $("iw-result-box");
    const actRow = $("iw-actions");
    const rp = easeOut(clamp((p - 0.54) / 0.11, 0, 1));
    if (resBox) {{
      resBox.style.opacity = String(rp.toFixed(3));
      resBox.style.transform = `translateY(${{((1 - rp) * 16).toFixed(1)}}px)`;
    }}
    if (actRow) actRow.style.opacity = String(rp.toFixed(3));

    const tooltips = sc.tooltips || [
      {{ x: 0.70, y: 0.36, title: "关键数据点 · 第 1 项", rows: ["核心数值：540", "整体占比：30.0%"] }},
      {{ x: 0.66, y: 0.52, title: "关键数据点 · 第 2 项", rows: ["核心数值：430", "前两项合计：53.9%"] }}
    ];
    const dot = $("iw-hl-dot");
    const tip = $("iw-tooltip");
    const toast = $("iw-toast");
    const act0 = $("iw-act-0");

    if (p < 0.37) {{
      const mp = easeInOut(clamp((p - 0.16) / 0.16, 0, 1));
      const sr = sendBtn ? canvasRect(sendBtn) : {{ cx: 970, cy: 1120 }};
      const startX = sr.cx - 210, startY = sr.cy - 140;
      setCursor(p >= 0.14, startX + mp * (sr.cx - startX), startY + mp * (sr.cy - startY), (p >= 0.32 && p < 0.37) ? 0.84 : 1.0);
      if (dot) dot.style.opacity = "0";
      if (tip) tip.style.opacity = "0";
      if (toast) toast.style.opacity = "0";
    }} else if (p < 0.87) {{
      const hp = clamp((p - 0.60) / 0.27, 0, 1);
      const ti = Math.min(tooltips.length - 1, Math.floor(hp * tooltips.length));
      const tt = tooltips[ti];
      const prev = tooltips[Math.max(0, ti - 1)];
      const segP = clamp(hp * tooltips.length - ti, 0, 1);
      const mv = easeInOut(clamp(segP / 0.35, 0, 1));
      const tx = prev.x + (tt.x - prev.x) * mv;
      const ty = prev.y + (tt.y - prev.y) * mv;

      const rb = resBox ? canvasRect(resBox) : {{ left: 266, top: 600, width: 730, height: 390 }};
      const absX = rb.left + tx * rb.width;
      const absY = rb.top + ty * rb.height;
      setCursor(p >= 0.58, absX, absY, 1.0);

      if (p >= 0.62 && dot && tip) {{
        dot.style.opacity = "1";
        dot.style.left = `${{(tx * 100).toFixed(1)}}%`;
        dot.style.top = `${{(ty * 100).toFixed(1)}}%`;
        tip.style.opacity = "1";
        tip.style.left = `${{(Math.min(0.58, Math.max(0.06, tx - 0.32)) * 100).toFixed(1)}}%`;
        tip.style.top = `${{(Math.min(0.56, Math.max(0.08, ty - 0.08)) * 100).toFixed(1)}}%`;
        $("iw-tt-title").textContent = tt.title || "";
        $("iw-tt-rows").innerHTML = (tt.rows || []).map((r) => `<div>● ${{esc(r)}}</div>`).join("");
      }}
      if (toast) toast.style.opacity = "0";
    }} else {{
      const cp = easeInOut(clamp((p - 0.87) / 0.045, 0, 1));
      const ar = act0 ? canvasRect(act0) : {{ cx: 340, cy: 1030 }};
      const rb = resBox ? canvasRect(resBox) : {{ left: 266, top: 600, width: 730, height: 390 }};
      const fromX = rb.left + 0.68 * rb.width;
      const fromY = rb.top + 0.50 * rb.height;
      setCursor(true, fromX + cp * (ar.cx - fromX), fromY + cp * (ar.cy - fromY), (p >= 0.91 && p < 0.95) ? 0.84 : 1.0);
      if (dot) dot.style.opacity = "0";
      if (tip) tip.style.opacity = "0";
      if (act0) act0.style.transform = (p >= 0.91 && p < 0.95) ? "scale(0.92)" : "scale(1)";
      if (toast) toast.style.opacity = String(easeOut(clamp((p - 0.91) / 0.06, 0, 1)).toFixed(3));
    }}
  }} else if (sc.type === "chart-spotlight") {{
    setCursor(false, 0, 0);
    const callouts = sc.callouts || [];
    if (callouts.length) {{
      const ci = Math.min(callouts.length - 1, Math.floor(p * callouts.length));
      const cp = clamp((p * callouts.length) - ci, 0, 1);
      const co = callouts[ci];
      const prev = callouts[Math.max(0, ci - 1)];
      const move = easeInOut(clamp(cp / 0.26, 0, 1));
      const rx = prev.x + (co.x - prev.x) * move;
      const ry = prev.y + (co.y - prev.y) * move;

      const ring = $("cs-ring");
      const imgEl = $("cs-img");
      const frameEl = $("cs-frame");
      let dispX = rx * 976, dispY = ry * 645;
      if (imgEl && frameEl && imgEl.naturalWidth > 0 && imgEl.naturalHeight > 0) {{
        const pad = 18;
        const fw = frameEl.clientWidth - pad * 2;
        const fh = frameEl.clientHeight - pad * 2;
        const arImg = imgEl.naturalWidth / imgEl.naturalHeight;
        const arBox = fw / fh;
        let rw = fw, rh = fh, oxImg = pad, oyImg = pad;
        if (arImg > arBox) {{
          rh = fw / arImg;
          oyImg = pad + (fh - rh) / 2;
        }} else {{
          rw = fh * arImg;
          oxImg = pad + (fw - rw) / 2;
        }}
        dispX = oxImg + rx * rw;
        dispY = oyImg + ry * rh;

        const mag = $("cs-mag-bg");
        if (mag) {{
          const zoom = Number(co.zoom || 2.0);
          const mb = $("cs-mag-badge");
          if (mb) mb.textContent = `细节放大 · ${{zoom.toFixed(1)}}×`;
          const mw = mag.clientWidth || 430;
          const mh = mag.clientHeight || 252;
          const bgW = rw * zoom;
          const bgH = rh * zoom;
          const px = mw * 0.5 - rx * bgW;
          const py = mh * 0.5 - ry * bgH;
          mag.style.backgroundSize = `${{bgW.toFixed(1)}}px ${{bgH.toFixed(1)}}px`;
          mag.style.backgroundPosition = `${{px.toFixed(1)}}px ${{py.toFixed(1)}}px`;
        }}
      }}
      if (ring) {{
        ring.style.opacity = "1";
        ring.style.left = `${{dispX.toFixed(1)}}px`;
        ring.style.top = `${{dispY.toFixed(1)}}px`;
        const pulse = 1 + 0.10 * Math.sin(lt * 5.2);
        ring.style.transform = `scale(${{pulse.toFixed(3)}})`;
      }}

      const cIdx = $("cs-c-idx"); if (cIdx) cIdx.textContent = `标注焦点 0${{ci + 1}} / 0${{callouts.length}}`;
      const cLbl = $("cs-c-lbl"); if (cLbl) cLbl.textContent = co.label || "";
      const cSub = $("cs-c-sub"); if (cSub) cSub.textContent = co.sublabel || "";
    }}
  }} else if (sc.type === "doc-embed-demo") {{
    const cards = sc.cards || [];
    const outline = sc.outline || cards.map((c, i) => `${{i + 1}}. ${{c.label}}`);
    let cardIdx = 0;
    if (p >= 0.64 && cards.length >= 2) cardIdx = 1;
    if (p >= 0.84 && cards.length >= 3) cardIdx = 2;
    const cd = cards[cardIdx] || {{}};

    const img = $("de-img");
    if (img && cd.image && cd.image !== lastImgSrc) {{
      lastImgSrc = cd.image;
      img.src = cd.image;
      try {{ await img.decode(); }} catch (_) {{}}
    }}
    const sTitle = $("de-sec-title");
    if (sTitle && cd.docHeading) sTitle.firstElementChild.textContent = cd.docHeading;
    const cTxt = $("de-callout-txt");
    if (cTxt && cd.callout) cTxt.textContent = cd.callout;

    outline.forEach((_, oi) => {{
      const olEl = $(`de-ol-${{oi}}`);
      if (!olEl) return;
      const active = (cardIdx === 0 && oi === 0) || (cardIdx === 1 && oi === 1) || (cardIdx === 2 && oi === 2);
      olEl.style.background = active ? "#eef4ff" : "transparent";
      olEl.style.borderLeftColor = active ? "#3370ff" : "transparent";
      olEl.style.color = active ? "#3370ff" : "#646a73";
      olEl.style.fontWeight = active ? "800" : "600";
    }});

    const box = $("de-card-box");
    const fbar = $("de-feishu-bar");
    const vtip = $("de-vtip");
    const hdot = $("de-hl-dot");
    const drawer = $("de-drawer");
    const toast = $("de-toast");
    const cmt = $("de-comment");
    const editVal = $("de-edit-val");
    const editRow = $("de-edit-row");
    const thDark = $("de-th-dark");
    const applyBtn = $("de-apply-btn");

    const hoverTips = sc.hoverTips || [
      {{ title: "核心维度 · 目标对比", lines: ["■ 目标：350", "■ 实际：300（偏差 -14.3%）"] }},
      {{ title: "近期趋势 · 同比变化", lines: ["■ 本期：430", "■ 同比：+12.4%"] }}
    ];
    const editTableCfg = sc.editTable || {{ beforeVal: "300", afterVal: "348 ✎" }};

    if (p < 0.36) {{
      const sp = clamp(p / 0.36, 0, 1);
      const br = box ? canvasRect(box) : {{ left: 256, top: 560, width: 750, height: 560 }};
      const tx = 0.30 + easeInOut(sp) * 0.34;
      const ty = 0.56 - Math.sin(sp * Math.PI) * 0.14;
      setCursor(sp > 0.08, br.left + tx * br.width, br.top + ty * br.height, 1.0);
      if (box) {{ box.style.borderColor = "#3370ff"; box.style.boxShadow = "0 0 0 3px rgba(51,112,255,0.14)"; }}
      if (fbar) fbar.style.opacity = String(easeOut(clamp((sp - 0.14) / 0.18, 0, 1)).toFixed(3));
      if (hdot) {{
        hdot.style.opacity = String(easeOut(clamp((sp - 0.20) / 0.14, 0, 1)).toFixed(3));
        hdot.style.left = `${{(tx * 100).toFixed(1)}}%`;
        hdot.style.top = `${{(ty * 100).toFixed(1)}}%`;
      }}
      if (vtip) {{
        const ht = hoverTips[sp < 0.62 ? 0 : Math.min(1, hoverTips.length - 1)] || hoverTips[0];
        vtip.style.opacity = String(easeOut(clamp((sp - 0.22) / 0.18, 0, 1)).toFixed(3));
        vtip.style.left = sp < 0.62 ? "34%" : "58%";
        vtip.style.top = sp < 0.62 ? "44%" : "40%";
        $("de-vtip-t").textContent = ht.title || "";
        $("de-vtip-b").innerHTML = (ht.lines || []).map((ln) => esc(ln)).join("<br/>");
      }}
      if (drawer) drawer.style.transform = "translateX(320px)";
      if (toast) toast.style.opacity = "0";
      if (cmt) cmt.style.opacity = "0";
    }} else if (p < 0.66) {{
      const sp = clamp((p - 0.36) / 0.30, 0, 1);
      const slideIn = easeOut(clamp(sp / 0.22, 0, 1));
      const slideOut = sp > 0.88 ? easeInOut((sp - 0.88) / 0.12) : 0;
      const dx = 320 * (1 - slideIn) + 320 * slideOut;
      if (drawer) drawer.style.transform = `translateX(${{dx.toFixed(1)}}px)`;
      if (vtip) vtip.style.opacity = "0";
      if (hdot) hdot.style.opacity = "0";
      if (fbar) fbar.style.opacity = "1";
      if (cmt) cmt.style.opacity = "0";
      if (toast) toast.style.opacity = "0";

      if (editVal) editVal.textContent = sp < 0.42 ? String(editTableCfg.beforeVal ?? "300") : String(editTableCfg.afterVal ?? "348 ✎");
      if (thDark) {{
        thDark.style.boxShadow = sp >= 0.56 ? "0 0 0 3px #3370ff" : "none";
        thDark.style.transform = (sp >= 0.56 && sp < 0.64) ? "scale(0.95)" : "scale(1)";
      }}
      if (applyBtn) applyBtn.style.transform = (sp >= 0.80 && sp < 0.88) ? "scale(0.94)" : "scale(1)";

      const rRow = editRow ? canvasRect(editRow) : {{ cx: 900, cy: 660 }};
      const rDark = thDark ? canvasRect(thDark) : {{ cx: 930, cy: 760 }};
      const rApp = applyBtn ? canvasRect(applyBtn) : {{ cx: 880, cy: 1090 }};
      const rEditBtn = $("de-btn-edit") ? canvasRect($("de-btn-edit")) : {{ cx: 640, cy: 580 }};

      let cx = rRow.cx, cy = rRow.cy, cs = 1.0;
      if (sp < 0.48) {{
        const mp = easeInOut(sp / 0.48);
        cx = rEditBtn.cx + mp * (rRow.cx - rEditBtn.cx);
        cy = rEditBtn.cy + mp * (rRow.cy - rEditBtn.cy);
      }} else if (sp < 0.72) {{
        const mp = easeInOut((sp - 0.48) / 0.24);
        cx = rRow.cx + mp * (rDark.cx - rRow.cx);
        cy = rRow.cy + mp * (rDark.cy - rRow.cy);
        if (sp >= 0.56 && sp < 0.64) cs = 0.85;
      }} else {{
        const mp = easeInOut((sp - 0.72) / 0.14);
        cx = rDark.cx + mp * (rApp.cx - rDark.cx);
        cy = rDark.cy + mp * (rApp.cy - rDark.cy);
        if (sp >= 0.80 && sp < 0.88) cs = 0.85;
      }}
      setCursor(true, cx, cy, cs);
    }} else {{
      const sp = clamp((p - 0.66) / 0.34, 0, 1);
      if (drawer) drawer.style.transform = "translateX(320px)";
      if (vtip) vtip.style.opacity = "0";
      if (hdot) hdot.style.opacity = "0";
      if (fbar) fbar.style.opacity = "0";
      if (box) {{ box.style.borderColor = "#00b578"; box.style.boxShadow = "0 0 0 3px rgba(0,181,120,0.14)"; }}
      if (toast) {{
        const to = sp < 0.58 ? easeOut(clamp(sp / 0.14, 0, 1)) : clamp((0.72 - sp) / 0.14, 0, 1);
        toast.style.opacity = String(to.toFixed(3));
      }}
      if (cmt) {{
        const co = easeOut(clamp((sp - 0.34) / 0.18, 0, 1));
        cmt.style.opacity = String(co.toFixed(3));
        cmt.style.transform = `translateY(${{((1 - co) * 14).toFixed(1)}}px)`;
      }}
      setCursor(false, 0, 0);
    }}
  }} else if (sc.type === "catalog-gallery") {{
    setCursor(false, 0, 0);
    const items = sc.items || [];
    const cats = sc.categories || [];
    if (items.length) {{
      const ii = Math.min(items.length - 1, Math.floor(p * items.length));
      const ip = clamp((p * items.length) - ii, 0, 1);
      const it = items[ii];
      const img = $("cg-img");
      if (img && it.image) {{
        if (it.image !== lastImgSrc) {{
          lastImgSrc = it.image;
          img.src = it.image;
          try {{ await img.decode(); }} catch (_) {{}}
        }}
        img.style.transform = `scale(${{(1.0 + easeInOut(ip) * 0.045).toFixed(4)}})`;
      }}
      const tt = $("cg-it-title"); if (tt) tt.textContent = it.title || "";
      const tn = $("cg-it-note"); if (tn) tn.textContent = it.note || "";
      const tb = $("cg-it-badge"); if (tb) tb.textContent = it.badge || "参考图复刻";

      const activeCat = Number(it.catIdx ?? (ii % Math.max(1, cats.length)));
      cats.forEach((_, ci) => {{
        const el = $(`cg-cat-${{ci}}`);
        if (!el) return;
        if (ci === activeCat) {{
          el.style.background = D.palette.accent;
          el.style.color = "#ffffff";
          el.style.borderColor = D.palette.accent;
        }} else {{
          el.style.background = D.palette.cardBg;
          el.style.color = D.palette.muted;
          el.style.borderColor = D.palette.cardBorder;
        }}
      }});
    }}
  }} else if (sc.type === "outro-card") {{
    setCursor(false, 0, 0);
    const wrap = $("oc-wrap");
    const pop = easeOutBack(clamp(p / 0.28, 0, 1));
    if (wrap) {{
      wrap.style.opacity = String(clamp(p / 0.14, 0, 1).toFixed(3));
      wrap.style.transform = `scale(${{(0.93 + pop * 0.07).toFixed(4)}})`;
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
