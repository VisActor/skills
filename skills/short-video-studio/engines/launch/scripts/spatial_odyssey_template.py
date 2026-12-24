#!/usr/bin/env python3
"""General-purpose One-Shot Continuous 3D Spatial Camera Odyssey Compiler (`spatial-odyssey`).

Distills the infinite-canvas 3D camera-flight grammar into a 100% domain-agnostic narrated template:
- Realistic everyday software opener window (e.g. PowerPoint / Keynote / Doc deck) stepping an
  animated pointer across numbered real-photo thumbnails (`Slide 1 -> 2 -> 3`) before dissolving.
- Smooth continuous camera lift-off into a `4200x4200` luminous dark spatial universe:
  - 3 counter-rotating concentric compass rings + glowing radial spokes + multi-zone ambient glows
  - Up to 8 real-scene satellite photo cards revolving continuously on an `R=780` planetary ring
    (counter-rotated automatically so every card stays crisp and horizontal while orbiting!)
  - Clean unobstructed Central Spatial Core Hub (no trigger line cutting across the center!)
- Graceful 3D camera swoops, banking, and full-width dives into 4 hero spatial islands
  (each accepting real `video` MP4/MOV/GIF auto-extracted to 10fps frames, `framesDir`, or static
  `image`), optional mid-air floating prompt node between islands 3 & 4, and a grand orbital
  pull-back finale with all 4 hero worlds playing simultaneously around the central CTA card.
- Built-in punchy driving studio BGM (`cutting-edge.mp3`, CC BY 4.0) with vocal-pocket EQ
  (`-4 dB @ 2.4kHz`) or custom `--bgm`, plus natural conversational TTS (`zh-CN-YunxiNeural +8%`).
"""
from __future__ import annotations

import html as html_lib
import json
import math
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

import studio_voice  # noqa: E402
from studio_fonts import build_studio_font_assets  # noqa: E402

SPATIAL_ODYSSEY_MECHANISMS = ("spatial-odyssey",)

PALETTES: dict[str, dict[str, str]] = {
    "midnight-cosmos": {
        "bg": "#0a0e17",
        "vpCenter": "#151c2c",
        "vpMid": "#0b0f19",
        "vpEdge": "#070a11",
        "islandBg": "#131926",
        "islandHead": "#101622",
        "islandFoot": "#0d121d",
        "satBg": "#141b2a",
        "accent": "#fb923c",
        "ctaGrad": "linear-gradient(135deg, #f97316, #e11d48)",
    },
    "deep-slate": {
        "bg": "#0b111c",
        "vpCenter": "#162134",
        "vpMid": "#0c1320",
        "vpEdge": "#070b13",
        "islandBg": "#141d2e",
        "islandHead": "#101827",
        "islandFoot": "#0c1320",
        "satBg": "#151f31",
        "accent": "#38bdf8",
        "ctaGrad": "linear-gradient(135deg, #0ea5e9, #6366f1)",
    },
    "warm-obsidian": {
        "bg": "#110d0b",
        "vpCenter": "#221915",
        "vpMid": "#140f0c",
        "vpEdge": "#0a0806",
        "islandBg": "#1c1512",
        "islandHead": "#17110e",
        "islandFoot": "#120d0b",
        "satBg": "#1f1714",
        "accent": "#f59e0b",
        "ctaGrad": "linear-gradient(135deg, #f59e0b, #dc2626)",
    },
}

DEFAULT_ISLAND_ACCENTS = ("#fb923c", "#facc15", "#fb7185", "#34d399")
DEFAULT_ISLAND_BORDERS = (
    "rgba(249,115,22,0.55)",
    "rgba(234,179,8,0.55)",
    "rgba(244,63,94,0.55)",
    "rgba(52,211,153,0.55)",
)
DEFAULT_ISLAND_COORDS = (
    {"left": 440,  "top": 440,  "cx": 950,  "cy": 790,  "rot": -2.2},
    {"left": 2740, "top": 440,  "cx": 3250, "cy": 790,  "rot":  2.2},
    {"left": 440,  "top": 3060, "cx": 950,  "cy": 3410, "rot":  2.0},
    {"left": 2740, "top": 3060, "cx": 3250, "cy": 3410, "rot": -2.0},
)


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


def _resolve_path(raw: str | None, spec_dir: Path) -> Path | None:
    if not raw:
        return None
    p = Path(str(raw))
    if p.is_absolute() and p.exists():
        return p
    for base in (spec_dir, Path.cwd(), STUDIO_ROOT):
        cand = (base / p).resolve()
        if cand.exists():
            return cand
    return None


def _split_subtitle_beats(text: str, v_start: float, v_dur: float) -> list[dict[str, Any]]:
    raw = [p.strip() for p in re.split(r"(?<=[。！？；!?，,])", str(text or "").strip()) if p.strip()]
    merged: list[str] = []
    for seg in raw:
        clean = seg.rstrip("，,。！？；!?")
        if not clean:
            continue
        if merged and len(merged[-1]) + len(clean) <= 15:
            merged[-1] = merged[-1] + "，" + clean
        else:
            merged.append(clean)
    if not merged:
        return []
    weights = [max(2, len(m)) for m in merged]
    tot = sum(weights)
    beats: list[dict[str, Any]] = []
    cur = v_start
    for txt, w in zip(merged, weights):
        dur = v_dur * (w / tot)
        beats.append({"start": round(cur, 3), "end": round(cur + dur, 3), "text": txt})
        cur += dur
    return beats


def _extract_video_seq(src: Path, dst_sub: Path, rel_prefix: str, extract_fps: int = 10, max_w: int = 860) -> list[str]:
    if dst_sub.exists():
        shutil.rmtree(dst_sub)
    dst_sub.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _bin("ffmpeg"), "-y", "-loglevel", "error",
            "-i", str(src),
            "-vf", f"fps={extract_fps},scale={max_w}:-2:flags=lanczos",
            "-q:v", "4",
            str(dst_sub / "f_%03d.jpg"),
        ],
        check=True,
    )
    frames = sorted(dst_sub.glob("f_*.jpg"))
    return [f"{rel_prefix}/{f.name}" for f in frames]


def _copy_asset(src: Path, dst_dir: Path, stem_hint: str) -> str:
    dst_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower() or ".png"
    dst = dst_dir / f"{stem_hint}{ext}"
    shutil.copy2(src, dst)
    return f"assets/media/{dst.name}"


def _synth_driving_pulse_bgm(out_wav: Path, duration: float, bpm: float = 122.0) -> None:
    """Clean fallback driving modern pulse BGM if no external studio MP3 is present."""
    sr = 48000
    n = int(round((duration + 2.0) * sr))
    t = np.arange(n, dtype=np.float32) / sr
    beat = 60.0 / bpm
    bar = beat * 4.0
    beat_phase = (t % beat) / beat
    eigth_phase = (t % (beat / 2.0)) / (beat / 2.0)

    # Punchy tight kick on 4-on-the-floor
    kick_env = np.exp(-beat_phase * 18.0)
    kick_f = 52.0 + 95.0 * np.exp(-beat_phase * 36.0)
    kick = np.sin(2.0 * math.pi * np.cumsum(kick_f) / sr) * kick_env * 0.42

    # Crisp soft hi-hat pulse on 8th notes
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n).astype(np.float32)
    hat = (noise - np.roll(noise, 1)) * np.exp(-eigth_phase * 28.0) * 0.055

    # Warm major-7th driving synth bass + clean pluck chord progression (F - G - Em - Am)
    roots = [174.61, 196.00, 164.81, 220.00]
    bar_idx = (t / bar).astype(np.int32) % 4
    root_f = np.choose(bar_idx, roots).astype(np.float32)
    bass_env = np.exp(-eigth_phase * 8.5)
    bass = np.sin(2.0 * math.pi * (root_f * 0.5) * t) * bass_env * 0.24

    chord_env = np.exp(-beat_phase * 5.0)
    pad = (
        np.sin(2.0 * math.pi * root_f * t) * 0.11
        + np.sin(2.0 * math.pi * (root_f * 1.25) * t) * 0.08
        + np.sin(2.0 * math.pi * (root_f * 1.50) * t) * 0.07
    ) * chord_env

    mix = np.tanh((kick + hat + bass + pad) * 1.15) * 0.65
    stereo = np.stack([mix, mix], axis=1)
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _mix_spatial_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path | None,
    bgm_vol: float,
    bgm_offset: float,
    voice_cues: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> str:
    if bgm_path and bgm_path.is_file():
        cmd = [_bin("ffmpeg"), "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{bgm_offset:.2f}", "-i", str(bgm_path)]
        parts = [
            f"[0:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"equalizer=f=2400:t=q:w=1.4:g=-4,"
            f"afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.0, duration - 1.6):.3f}:d=1.6,volume={bgm_vol:.3f}[bgm]"
        ]
        bgm_name = bgm_path.name
    else:
        cmd = [_bin("ffmpeg"), "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={duration:.3f}"]
        parts = ["[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[bgm]"]
        bgm_name = "none"

    labels = ["[bgm]"]
    idx = 1
    for vc in voice_cues:
        if vc.get("wav") and Path(vc["wav"]).is_file():
            cmd += ["-i", vc["wav"]]
            ms = int(round(vc["voiceStart"] * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume=1.28[v{idx}]"
            )
            labels.append(f"[v{idx}]")
            idx += 1

    for t_sec, sp, vol in sfx_cues:
        if sp and sp.is_file() and 0.0 <= t_sec < duration - 0.1:
            cmd += ["-i", str(sp)]
            ms = int(round(t_sec * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume={vol:.3f}[s{idx}]"
            )
            labels.append(f"[s{idx}]")
            idx += 1

    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        + "alimiter=limit=0.93:attack=5:release=60[out]"
    )
    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[out]",
        "-t", f"{duration:.3f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True)
    return bgm_name


def _render_html(payload: dict[str, Any], pal: dict[str, str], font_css: str, font_loader_html: str) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False)
    width = payload["width"]
    height = payload["height"]
    fps = payload["fps"]
    duration = payload["duration"]
    brand = payload["brand"]
    opener = payload["opener"]
    islands = payload["islands"]
    sats = payload["satellites"]
    prompt_node = payload.get("promptNode")
    finale = payload["finale"]

    icon_html_small = (
        f'<img src="{html_lib.escape(brand["logo"])}" style="width:22px;height:22px;object-fit:contain;" />'
        if brand.get("logo")
        else '<span style="width:12px;height:12px;border-radius:50%;background:#fb923c;display:inline-block;"></span>'
    )
    icon_html_big = (
        f'<img src="{html_lib.escape(brand["logo"])}" style="width:100%;height:100%;object-fit:contain;" />'
        if brand.get("logo")
        else f'<span class="display" style="font-size:44px;color:{pal["accent"]};">{html_lib.escape(brand["name"][:2])}</span>'
    )

    # Opening realistic software thumbs
    thumbs_html = []
    for i, sl in enumerate(opener["slides"][:4]):
        active_cls = " active" if i == 0 else ""
        img_tag = (
            f'<img src="{html_lib.escape(sl["image"])}" style="width:62px;height:48px;object-fit:cover;border-radius:2px;" />'
            if sl.get("image")
            else f'<div style="width:62px;height:48px;border-radius:2px;background:{sl.get("borderColor","#cbd5e1")};opacity:0.28;"></div>'
        )
        thumbs_html.append(f"""
          <div class="ppt-thumb-row">
            <div class="ppt-thumb-num">{i + 1}</div>
            <div id="ppt-th-{i}" class="ppt-thumb{active_cls}">
              <div style="font-size:9px;font-weight:800;color:#1e293b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html_lib.escape(sl.get("thumbTitle") or sl["title"][:10])}</div>
              <div style="display:flex;gap:4px;align-items:center;margin-top:3px;">
                <div style="flex:1;display:flex;flex-direction:column;gap:3px;">
                  <div style="height:4px;background:#cbd5e1;border-radius:2px;"></div>
                  <div style="height:4px;width:80%;background:#cbd5e1;border-radius:2px;"></div>
                  <div style="height:4px;width:65%;background:#cbd5e1;border-radius:2px;"></div>
                </div>
                {img_tag}
              </div>
            </div>
          </div>""")

    ribbon_html = "".join(
        f'<span class="{"active-tab" if i == 0 else ""}">{html_lib.escape(tab)}</span>'
        for i, tab in enumerate(opener.get("ribbonTabs") or ["开始", "插入", "设计", "切换", "动画", "放映"])
    )

    hub_tags_html = "".join(
        f'<span class="mono" style="padding:6px 14px;border-radius:999px;background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.20);color:#f1f5f9;font-size:15px;font-weight:700;">{html_lib.escape(t)}</span>'
        for t in (brand.get("hubTags") or ["全局鸟瞰", "镜头漫游", "自由缩放"])[:3]
    )

    sat_cards_html = []
    for idx, s in enumerate(sats):
        media_block = (
            f'<img src="{html_lib.escape(s["image"])}" />'
            if s.get("image")
            else f'<div style="width:100%;height:100%;background:linear-gradient(135deg,#1e293b,#0f172a);display:flex;align-items:center;justify-content:center;color:{s["accent"]};font-size:28px;font-weight:900;">{html_lib.escape(s["tag"])}</div>'
        )
        sat_cards_html.append(f"""
        <div id="sat-card-{idx}" class="sat-card" style="left:2100px;top:2100px;border-color:{s['border']};">
          <div class="sat-img-wrap">
            {media_block}
            <div class="sat-badge mono" style="background:rgba(15,23,42,0.86);color:{s['accent']};">{html_lib.escape(s['tag'])}</div>
          </div>
          <div class="sat-foot">
            <span class="sat-dot" style="background:{s['accent']};"></span>
            <span class="sat-label">{html_lib.escape(s['label'])}</span>
          </div>
        </div>""")

    islands_html = []
    for idx, isl in enumerate(islands):
        first_src = isl["frames"][0] if isl["frames"] else ""
        media_inner = (
            f'<img id="img-isl-{idx}" src="{html_lib.escape(first_src)}" style="object-fit:{isl.get("fit", "cover")};" />'
            if first_src
            else f'<div style="width:100%;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:48px;text-align:center;background:linear-gradient(145deg,#182133,#0e1420);"><div class="display" style="font-size:52px;color:{isl["accent"]};">{html_lib.escape(isl["title"])}</div><div style="margin-top:18px;font-size:26px;color:#cbd5e1;">{html_lib.escape(isl.get("footer",""))}</div></div>'
        )
        islands_html.append(f"""
        <div class="island" style="left:{isl['left']}px;top:{isl['top']}px;transform:rotate({isl['rot']}deg);border-color:{isl['border']};">
          <div class="island-head">
            <span class="display" style="font-size:28px;color:{isl['accent']};letter-spacing:0.04em;">{html_lib.escape(isl['title'])}</span>
            <span class="mono" style="font-size:15px;color:#94a3b8;">{html_lib.escape(isl.get('subtitle',''))}</span>
          </div>
          <div class="island-media" style="background:{isl.get('mediaBg','#10141e')};">
            {media_inner}
          </div>
          <div class="island-foot">
            <span style="font-size:20px;font-weight:700;color:#e2e8f0;">{html_lib.escape(isl.get('footer',''))}</span>
            <span class="mono" style="font-size:15px;color:{isl['accent']};">{html_lib.escape(isl.get('tag',''))}</span>
          </div>
        </div>""")

    prompt_html = ""
    if prompt_node:
        prompt_html = f"""
        <div id="prompt-node">
          <div class="mono" style="font-size:14px;font-weight:700;color:{pal['accent']};letter-spacing:0.14em;">{html_lib.escape(prompt_node.get('kicker','ONE SENTENCE PROMPT'))}</div>
          <div style="margin-top:10px;font-size:26px;font-weight:800;color:#f8fafc;line-height:1.4;">{html_lib.escape(prompt_node.get('prompt',''))}</div>
          <div class="mono" style="margin-top:12px;font-size:15px;color:#34d399;font-weight:700;">{html_lib.escape(prompt_node.get('meta',''))}</div>
        </div>"""

    finale_badges_html = "".join(
        f'<span class="mono" style="padding:8px 18px;border-radius:999px;background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.18);font-size:17px;color:#e2e8f0;">{html_lib.escape(b)}</span>'
        for b in (finale.get("badges") or [])[:3]
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{html_lib.escape(brand['name'])} — Spatial Odyssey</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden; background: {pal['bg']};
    font-family: var(--font-sans, "Noto Sans SC", "PingFang SC", sans-serif);
    -webkit-font-smoothing: antialiased; user-select: none;
  }}
  .display {{ font-family: var(--font-display, "Smiley Sans", "Noto Sans SC", sans-serif); }}
  .mono    {{ font-family: var(--font-mono, "Space Grotesk", "Barlow Condensed", monospace); }}

  #viewport {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background:
      radial-gradient(circle at 22% 24%, rgba(249, 115, 22, 0.10) 0%, transparent 42%),
      radial-gradient(circle at 78% 24%, rgba(234, 179, 8, 0.08) 0%, transparent 42%),
      radial-gradient(circle at 22% 78%, rgba(244, 63, 94, 0.09) 0%, transparent 42%),
      radial-gradient(circle at 78% 78%, rgba(16, 185, 129, 0.09) 0%, transparent 42%),
      radial-gradient(circle at 50% 48%, {pal['vpCenter']} 0%, {pal['vpMid']} 66%, {pal['vpEdge']} 100%);
  }}

  #world {{
    position: absolute; left: 0; top: 0; width: 4200px; height: 4200px;
    transform-origin: 0 0; will-change: transform;
  }}
  .world-grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(to right, rgba(148,163,184,0.085) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(148,163,184,0.085) 1px, transparent 1px),
      radial-gradient(rgba(251,146,60,0.32) 2px, transparent 2px);
    background-size: 120px 120px, 120px 120px, 240px 240px;
  }}
  .zone-glow {{ position: absolute; border-radius: 50%; pointer-events: none; }}
  #orbital-layer {{ position: absolute; inset: 0; pointer-events: none; opacity: 0; }}

  .island {{
    position: absolute; width: 1020px; border-radius: 18px; overflow: hidden;
    background: {pal['islandBg']};
    border: 2px solid rgba(255,255,255,0.20);
    box-shadow: 0 42px 100px rgba(0,0,0,0.72), 0 0 0 1px rgba(255,255,255,0.06);
  }}
  .island-head {{
    padding: 16px 24px; background: {pal['islandHead']};
    border-bottom: 1px solid rgba(255,255,255,0.10);
    display: flex; justify-content: space-between; align-items: center;
  }}
  .island-media {{
    position: relative; width: 1020px; height: 574px; background: #10141e; overflow: hidden;
  }}
  .island-media img {{ width: 100%; height: 100%; display: block; }}
  .island-foot {{
    padding: 14px 24px; background: {pal['islandFoot']};
    border-top: 1px solid rgba(255,255,255,0.08);
    display: flex; justify-content: space-between; align-items: center;
  }}

  .sat-card {{
    position: absolute; width: 340px; margin-left: -170px; margin-top: -112px;
    border-radius: 14px; overflow: hidden; background: {pal['satBg']};
    border: 2px solid rgba(255,255,255,0.22);
    box-shadow: 0 24px 60px rgba(0,0,0,0.65); will-change: transform;
  }}
  .sat-img-wrap {{ position: relative; width: 340px; height: 184px; overflow: hidden; background: #0e131e; }}
  .sat-img-wrap img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .sat-badge {{
    position: absolute; left: 10px; top: 10px; padding: 3px 9px; border-radius: 999px;
    font-size: 13px; font-weight: 800; letter-spacing: 0.08em; border: 1px solid rgba(255,255,255,0.16);
  }}
  .sat-foot {{ padding: 9px 14px; background: #101624; display: flex; align-items: center; gap: 9px; }}
  .sat-dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}
  .sat-label {{ font-size: 17px; font-weight: 800; color: #f1f5f9; }}

  #spatial-hub {{
    position: absolute; left: 1840px; top: 1840px; width: 520px; height: 520px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(28, 36, 56, 0.96) 0%, rgba(16, 22, 35, 0.94) 68%, rgba(12, 16, 26, 0.88) 100%);
    border: 2.5px solid rgba(251, 146, 60, 0.55);
    box-shadow: 0 0 110px rgba(249, 115, 22, 0.24), inset 0 0 50px rgba(244, 63, 94, 0.16);
    display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
  }}

  #ppt-node {{
    position: absolute; left: 1670px; top: 1812px; width: 860px; height: 576px;
    border-radius: 14px; overflow: hidden; background: #f3f4f6;
    border: 1.5px solid rgba(255,255,255,0.22);
    box-shadow: 0 42px 110px rgba(0,0,0,0.75); display: flex; flex-direction: column;
  }}
  .ppt-topbar {{
    height: 44px; background: {html_lib.escape(opener.get('chromeColor','#c43e1c'))}; color: #fff;
    padding: 0 16px; display: flex; align-items: center; justify-content: space-between;
  }}
  .ppt-dots {{ display: flex; gap: 7px; }}
  .ppt-dot  {{ width: 11px; height: 11px; border-radius: 50%; }}
  .ppt-ribbon {{
    height: 36px; background: #ffffff; border-bottom: 1px solid #d1d5db;
    padding: 0 18px; display: flex; align-items: center; gap: 22px; font-size: 13px; font-weight: 700; color: #4b5563;
  }}
  .ppt-ribbon .active-tab {{ color: #c43e1c; border-bottom: 2.5px solid #c43e1c; padding: 8px 2px; }}
  .ppt-workspace {{ flex: 1; display: flex; background: #e5e7eb; overflow: hidden; position: relative; }}
  .ppt-sidebar {{
    width: 176px; background: #f3f4f6; border-right: 1px solid #d1d5db;
    padding: 12px 10px; display: flex; flex-direction: column; gap: 10px;
  }}
  .ppt-thumb-row {{ display: flex; align-items: flex-start; gap: 7px; }}
  .ppt-thumb-num {{ width: 14px; font-size: 12px; font-weight: 700; color: #6b7280; text-align: right; padding-top: 2px; }}
  .ppt-thumb {{
    flex: 1; height: 84px; border-radius: 4px; background: #ffffff; border: 2px solid #cbd5e1;
    overflow: hidden; padding: 5px 6px; display: flex; flex-direction: column; justify-content: space-between;
  }}
  .ppt-thumb.active {{ border: 3px solid #d24726; box-shadow: 0 0 0 2px rgba(210, 71, 38, 0.22); }}
  .ppt-stage-wrap {{ flex: 1; display: flex; align-items: center; justify-content: center; padding: 22px 24px; }}
  .ppt-slide {{
    width: 632px; height: 392px; background: #ffffff; border: 1px solid #cbd5e1;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14); display: flex; flex-direction: column; overflow: hidden;
  }}
  .ppt-slide-hdr {{
    padding: 20px 26px 14px; border-bottom: 3px solid #1d4ed8;
    display: flex; justify-content: space-between; align-items: baseline;
  }}
  .ppt-slide-body {{ flex: 1; padding: 20px 26px; display: flex; gap: 22px; align-items: center; }}
  .ppt-bullets {{ flex: 1; display: flex; flex-direction: column; gap: 13px; color: #334155; font-size: 16px; line-height: 1.48; }}
  .ppt-photo-box {{
    width: 274px; height: 222px; border-radius: 4px; overflow: hidden;
    border: 1px solid #cbd5e1; background: #f8fafc; flex-shrink: 0;
  }}
  .ppt-photo-box img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .ppt-slide-ftr {{
    height: 30px; padding: 0 26px; background: #f8fafc; border-top: 1px solid #e2e8f0;
    display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: #64748b; font-weight: 600;
  }}
  .ppt-statusbar {{
    height: 28px; background: #f3f4f6; border-top: 1px solid #d1d5db;
    padding: 0 16px; display: flex; align-items: center; justify-content: space-between; font-size: 12px; color: #4b5563; font-weight: 600;
  }}
  #ppt-cursor {{ position: absolute; width: 26px; height: 26px; z-index: 30; pointer-events: none; filter: drop-shadow(0 3px 5px rgba(0,0,0,0.35)); }}

  #prompt-node {{
    position: absolute; left: 1820px; top: 3300px; width: 560px; padding: 24px 28px; border-radius: 16px;
    background: #141c2c; border: 2px solid rgba(251, 146, 60, 0.65);
    box-shadow: 0 32px 80px rgba(0,0,0,0.68), 0 0 48px rgba(251,146,60,0.22);
  }}

  #hud-tl {{
    position: absolute; left: 36px; top: 34px; z-index: 60; display: flex; align-items: center; gap: 10px;
    padding: 8px 16px; border-radius: 999px; background: rgba(13, 18, 29, 0.90); border: 1px solid rgba(255,255,255,0.16);
  }}
  #hud-tr {{
    position: absolute; right: 36px; top: 34px; z-index: 60; padding: 8px 16px; border-radius: 999px;
    background: rgba(13, 18, 29, 0.90); border: 1px solid rgba(255,255,255,0.16);
    color: rgba(248, 250, 252, 0.84); font-size: 14px; font-weight: 700; letter-spacing: 0.08em;
  }}

  #float-banner {{ position: absolute; left: 56px; right: 56px; top: 106px; z-index: 55; pointer-events: none; text-align: center; }}

  #finale-card {{
    position: absolute; left: 86px; right: 86px; top: 50%; transform: translateY(-50%) scale(0.92);
    z-index: 70; opacity: 0; pointer-events: none; padding: 46px 42px; border-radius: 26px; text-align: center;
    background: rgba(13, 18, 29, 0.94); border: 1.5px solid rgba(255, 255, 255, 0.24);
    box-shadow: 0 40px 120px rgba(0,0,0,0.85), 0 0 80px rgba(240, 96, 76, 0.24);
    display: flex; flex-direction: column; align-items: center;
  }}

  #sub-wrap {{ position: absolute; left: 54px; right: 54px; bottom: 68px; z-index: 90; text-align: center; pointer-events: none; }}
  #sub-text {{
    display: inline-block; max-width: 960px; color: #ffffff; font-size: 38px; font-weight: 800; line-height: 1.38;
    letter-spacing: 0.02em; -webkit-text-stroke: 7px rgba(8, 11, 18, 0.90); paint-order: stroke fill;
    text-shadow: 0 6px 24px rgba(0, 0, 0, 0.80);
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="viewport">
  <div id="world">
    <div class="world-grid"></div>
    <div class="zone-glow" style="left:160px;top:120px;width:1580px;height:1360px;background:radial-gradient(circle, rgba(249,115,22,0.20) 0%, rgba(249,115,22,0.04) 55%, transparent 74%);"></div>
    <div class="zone-glow" style="left:2460px;top:120px;width:1580px;height:1360px;background:radial-gradient(circle, rgba(234,179,8,0.18) 0%, rgba(234,179,8,0.04) 55%, transparent 74%);"></div>
    <div class="zone-glow" style="left:160px;top:2720px;width:1580px;height:1360px;background:radial-gradient(circle, rgba(244,63,94,0.20) 0%, rgba(244,63,94,0.04) 55%, transparent 74%);"></div>
    <div class="zone-glow" style="left:2460px;top:2720px;width:1580px;height:1360px;background:radial-gradient(circle, rgba(16,185,129,0.20) 0%, rgba(16,185,129,0.04) 55%, transparent 74%);"></div>
    <div class="zone-glow" style="left:1300px;top:1300px;width:1600px;height:1600px;background:radial-gradient(circle, rgba(99,102,241,0.14) 0%, rgba(249,115,22,0.06) 45%, transparent 72%);"></div>

    <div id="orbital-layer">
      <svg width="4200" height="4200" style="position:absolute;inset:0;pointer-events:none;">
        <defs>
          <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#f97316" stop-opacity="0.65" />
            <stop offset="35%" stop-color="#facc15" stop-opacity="0.45" />
            <stop offset="70%" stop-color="#f43f5e" stop-opacity="0.50" />
            <stop offset="100%" stop-color="#34d399" stop-opacity="0.65" />
          </linearGradient>
        </defs>
        <g id="ring-inner" transform="rotate(0 2100 2100)">
          <circle cx="2100" cy="2100" r="410" fill="none" stroke="url(#ringGrad)" stroke-width="3.5" stroke-dasharray="14 14" />
          <circle cx="2510" cy="2100" r="9" fill="#fb923c" />
          <circle cx="1690" cy="2100" r="9" fill="#34d399" />
          <circle cx="2100" cy="1690" r="9" fill="#facc15" />
          <circle cx="2100" cy="2510" r="9" fill="#fb7185" />
        </g>
        <g id="ring-mid" transform="rotate(0 2100 2100)">
          <circle cx="2100" cy="2100" r="780" fill="none" stroke="url(#ringGrad)" stroke-width="3.5" stroke-opacity="0.72" />
          <circle cx="2100" cy="2100" r="820" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="2" stroke-dasharray="6 18" />
        </g>
        <g id="ring-outer" transform="rotate(0 2100 2100)">
          <circle cx="2100" cy="2100" r="1540" fill="none" stroke="rgba(148,163,184,0.16)" stroke-width="3" stroke-dasharray="22 18" />
          <circle cx="3640" cy="2100" r="10" fill="#facc15" opacity="0.7" />
          <circle cx="560"  cy="2100" r="10" fill="#fb7185" opacity="0.7" />
          <circle cx="2100" cy="560"  r="10" fill="#fb923c" opacity="0.7" />
          <circle cx="2100" cy="3640" r="10" fill="#34d399" opacity="0.7" />
        </g>
        <line x1="1840" y1="1840" x2="950" y2="790" stroke="rgba(249,115,22,0.28)" stroke-width="3.5" stroke-dasharray="10 12" />
        <line x1="2360" y1="1840" x2="3250" y2="790" stroke="rgba(234,179,8,0.28)" stroke-width="3.5" stroke-dasharray="10 12" />
        <line x1="1840" y1="2360" x2="950" y2="3410" stroke="rgba(244,63,94,0.28)" stroke-width="3.5" stroke-dasharray="10 12" />
        <line x1="2360" y1="2360" x2="3250" y2="3410" stroke="rgba(52,211,153,0.28)" stroke-width="3.5" stroke-dasharray="10 12" />
      </svg>

      <svg width="4200" height="4200" style="position:absolute;inset:0;pointer-events:none;">
        <defs>
          <linearGradient id="flightGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#f97316" />
            <stop offset="35%" stop-color="#facc15" />
            <stop offset="68%" stop-color="#f43f5e" />
            <stop offset="100%" stop-color="#34d399" />
          </linearGradient>
        </defs>
        <path id="flight-active"
          d="M 950 790 C 1660 360, 2540 360, 3250 790 C 2820 1980, 1480 2280, 950 3410 C 1420 3640, 1780 3480, 2100 3405 C 2420 3330, 2780 3640, 3250 3410"
          fill="none" stroke="url(#flightGrad)" stroke-width="8" stroke-linecap="round" opacity="0" />
      </svg>

      {"".join(sat_cards_html)}

      <div id="spatial-hub">
        <div style="width:94px;height:94px;border-radius:22px;background:#1e1416;border:2px solid rgba(244,63,94,0.52);padding:14px;display:flex;align-items:center;justify-content:center;box-shadow:0 12px 36px rgba(244,63,94,0.30);">
          {icon_html_big}
        </div>
        <div class="mono" style="margin-top:18px;font-size:17px;font-weight:800;color:{pal['accent']};letter-spacing:0.18em;">{html_lib.escape(brand.get('hubKicker','INFINITE CANVAS'))}</div>
        <div class="display" style="margin-top:8px;font-size:46px;color:#ffffff;letter-spacing:0.04em;">{html_lib.escape(brand['name'])}</div>
        <div style="margin-top:14px;display:flex;gap:10px;">{hub_tags_html}</div>
      </div>
    </div>

    <div id="ppt-node">
      <div class="ppt-topbar">
        <div class="ppt-dots">
          <span class="ppt-dot" style="background:#ff5f56;"></span>
          <span class="ppt-dot" style="background:#ffbd2e;"></span>
          <span class="ppt-dot" style="background:#27c93f;"></span>
        </div>
        <div style="font-size:14px;font-weight:700;">{html_lib.escape(opener.get('windowTitle','Presentation.pptx — PowerPoint'))}</div>
        <div class="mono" style="font-size:12px;opacity:0.88;">自动保存：开</div>
      </div>
      <div class="ppt-ribbon">{ribbon_html}<span style="margin-left:auto;color:#9ca3af;font-weight:600;">普通视图</span></div>
      <div class="ppt-workspace">
        <div class="ppt-sidebar">{"".join(thumbs_html)}</div>
        <div class="ppt-stage-wrap">
          <div class="ppt-slide">
            <div class="ppt-slide-hdr" id="ppt-hdr">
              <div id="ppt-title" style="font-size:24px;font-weight:900;color:#0f172a;"></div>
              <div id="ppt-sec" class="mono" style="font-size:13px;font-weight:700;color:#64748b;">SECTION 01</div>
            </div>
            <div class="ppt-slide-body">
              <div class="ppt-bullets" id="ppt-bullets"></div>
              <div class="ppt-photo-box" id="ppt-photo-box">
                <img id="ppt-main-img" src="" />
              </div>
            </div>
            <div class="ppt-slide-ftr">
              <span>{html_lib.escape(opener.get('footerHint','常规线性翻页模式 · 难以纵览全局'))}</span>
              <span id="ppt-page-num" class="mono">1 / 12</span>
            </div>
          </div>
        </div>
        <svg id="ppt-cursor" viewBox="0 0 28 28" style="left:112px;top:52px;">
          <path d="M4 2 L4 23 L10 17.5 L14.5 25 L18 23.2 L13.5 15.8 L21.5 15.8 Z" fill="#111827" stroke="#ffffff" stroke-width="2" stroke-linejoin="round" />
        </svg>
      </div>
      <div class="ppt-statusbar">
        <span id="ppt-status-slide">幻灯片 1 / 12</span>
        <span>备注 · 批注 · 82%</span>
      </div>
    </div>

    {"".join(islands_html)}
    {prompt_html}
  </div>

  <div id="hud-tl">
    {icon_html_small}
    <span style="font-size:16px;font-weight:800;color:#f8fafc;letter-spacing:0.04em;">{html_lib.escape(brand['name'])}</span>
  </div>
  <div id="hud-tr" class="mono">ZOOM 114%</div>

  <div id="float-banner">
    <div id="fb-kicker" class="mono" style="font-size:16px;font-weight:700;color:{pal['accent']};letter-spacing:0.18em;"></div>
    <div id="fb-title" class="display" style="margin-top:6px;font-size:64px;color:#ffffff;line-height:1.12;text-shadow:0 10px 36px rgba(0,0,0,0.88);"></div>
  </div>

  <div id="finale-card">
    <div style="width:98px;height:98px;border-radius:22px;background:#1c1312;border:1.5px solid rgba(244,63,94,0.48);padding:15px;display:flex;align-items:center;justify-content:center;box-shadow:0 16px 40px rgba(244,63,94,0.28);">
      {icon_html_big}
    </div>
    <div class="display" style="margin-top:22px;font-size:62px;color:#ffffff;letter-spacing:0.03em;line-height:1.1;">{html_lib.escape(brand['name'])}</div>
    <div style="margin-top:12px;font-size:24px;font-weight:600;color:#cbd5e1;">{html_lib.escape(finale.get('slogan') or brand.get('slogan',''))}</div>
    <div style="margin-top:24px;display:flex;gap:16px;">{finale_badges_html}</div>
    <div style="margin-top:28px;padding:18px 42px;border-radius:14px;background:{pal['ctaGrad']};color:#ffffff;font-size:26px;font-weight:800;letter-spacing:0.04em;box-shadow:0 16px 44px rgba(225,29,72,0.42);">{html_lib.escape(finale.get('cta') or brand.get('cta',''))}</div>
  </div>

  <div id="sub-wrap"><div id="sub-text"></div></div>
</div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="none"></audio>

<script>
const D = {payload_json};
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * clamp(t, 0, 1);
const easeInOut = (x) => {{ const t = clamp(x, 0, 1); return t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2; }};
const easeOut = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);

const preloadUrls = [
  D.brand.logo,
  ...D.opener.slides.map((s) => s.image),
  ...D.satellites.map((s) => s.image),
  ...D.islands.map((isl) => (isl.frames && isl.frames[0]) || ""),
].filter(Boolean);

window.__mediaReady = Promise.all(preloadUrls.map((u) => new Promise((res) => {{
  const im = new Image();
  im.onload = () => (im.decode ? im.decode().catch(() => {{}}).finally(res) : res());
  im.onerror = () => res();
  im.src = u;
}})));

const worldEl = $("world");
const orbEl = $("orbital-layer");
const pptNode = $("ppt-node");
const pptCursor = $("ppt-cursor");
const hudTr = $("hud-tr");
const fbK = $("fb-kicker");
const fbT = $("fb-title");
const fbWrap = $("float-banner");
const finEl = $("finale-card");
const subEl = $("sub-text");
const flightPath = $("flight-active");
const ringInner = $("ring-inner");
const ringMid = $("ring-mid");
const ringOuter = $("ring-outer");
const satEls = D.satellites.map((_, i) => $(`sat-card-${{i}}`));
const pathLen = flightPath ? flightPath.getTotalLength() : 6000;
if (flightPath) {{
  flightPath.style.strokeDasharray = String(pathLen);
  flightPath.style.strokeDashoffset = String(pathLen);
}}

let curPptIdx = -1;
function updatePptSlide(idx) {{
  const slides = D.opener.slides;
  idx = clamp(idx, 0, slides.length - 1);
  if (idx === curPptIdx) return;
  curPptIdx = idx;
  const s = slides[idx];
  $("ppt-title").textContent = s.title || "";
  $("ppt-sec").textContent = s.section || `SECTION 0${{idx + 1}}`;
  $("ppt-hdr").style.borderBottomColor = s.borderColor || "#1d4ed8";
  const mainImg = $("ppt-main-img");
  if (s.image) {{
    mainImg.style.display = "block";
    mainImg.src = s.image;
  }} else {{
    mainImg.style.display = "none";
  }}
  $("ppt-page-num").textContent = `${{idx + 1}} / ${{Math.max(slides.length, 12)}}`;
  $("ppt-status-slide").textContent = `幻灯片 ${{idx + 1}} / ${{Math.max(slides.length, 12)}}`;
  $("ppt-bullets").innerHTML = (s.bullets || []).map((b) => `<div>${{b}}</div>`).join("");
  for (let i = 0; i < 4; i++) {{
    const el = $(`ppt-th-${{i}}`);
    if (el) el.className = i === idx ? "ppt-thumb active" : "ppt-thumb";
  }}
}}

const imgCache = {{}};
async function setIslFrame(idx, normP) {{
  const arr = (D.islands[idx] && D.islands[idx].frames) || [];
  if (!arr.length) return;
  const src = arr[clamp(Math.floor(normP * (arr.length - 1)), 0, arr.length - 1)];
  const key = `img-isl-${{idx}}`;
  if (imgCache[key] === src) return;
  imgCache[key] = src;
  const el = $(key);
  if (!el) return;
  el.src = src;
  try {{ await el.decode(); }} catch (_) {{}}
}}

const K = D.camKeys;
function evalCamera(t) {{
  if (t <= K[0].t) return K[0];
  for (let i = 0; i < K.length - 1; i++) {{
    const a = K[i], b = K[i + 1];
    if (t <= b.t) {{
      const u = easeInOut(clamp((t - a.t) / Math.max(0.001, b.t - a.t), 0, 1));
      return {{
        cx: lerp(a.cx, b.cx, u),
        cy: lerp(a.cy, b.cy, u),
        zoom: lerp(a.zoom, b.zoom, u),
        rot: lerp(a.rot, b.rot, u),
      }};
    }}
  }}
  return K[K.length - 1];
}}

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);
  const cam = evalCamera(t);
  worldEl.style.transform = `translate(${{(D.width / 2).toFixed(1)}}px, ${{(D.height / 2).toFixed(1)}}px) scale(${{cam.zoom.toFixed(4)}}) rotate(${{cam.rot.toFixed(2)}}deg) translate(${{(-cam.cx).toFixed(1)}}px, ${{(-cam.cy).toFixed(1)}}px)`;
  hudTr.textContent = `X ${{Math.round(cam.cx)}} · Y ${{Math.round(cam.cy)}} · ${{Math.round(cam.zoom * 100)}}%`;

  if (t < 0.95) {{
    updatePptSlide(0);
    const mv = easeInOut(clamp((t - 0.55) / 0.35, 0, 1));
    pptCursor.style.left = `${{lerp(116, 110, mv).toFixed(1)}}px`;
    pptCursor.style.top  = `${{lerp(54, 146, mv).toFixed(1)}}px`;
  }} else if (t < 1.80) {{
    updatePptSlide(1);
    const mv = easeInOut(clamp((t - 1.38) / 0.36, 0, 1));
    pptCursor.style.left = `${{lerp(110, 112, mv).toFixed(1)}}px`;
    pptCursor.style.top  = `${{lerp(146, 240, mv).toFixed(1)}}px`;
  }} else {{
    updatePptSlide(2);
    pptCursor.style.left = "112px";
    pptCursor.style.top  = "240px";
  }}

  const pptFade = easeOut(clamp((t - 2.35) / 1.35, 0, 1));
  pptNode.style.opacity = String((1 - pptFade).toFixed(3));
  pptNode.style.transform = `scale(${{(1 - pptFade * 0.16).toFixed(4)}})`;

  const orbAppear = easeOut(clamp((t - 2.45) / 1.35, 0, 1));
  const zoomCalm = clamp((0.86 - cam.zoom) / 0.36, 0.0, 1.0);
  orbEl.style.opacity = String((orbAppear * zoomCalm).toFixed(3));

  const orbitDeg = t * 7.2;
  if (ringInner) ringInner.setAttribute("transform", `rotate(${{(t * 14).toFixed(2)}} 2100 2100)`);
  if (ringMid)   ringMid.setAttribute("transform", `rotate(${{(-t * 7.2).toFixed(2)}} 2100 2100)`);
  if (ringOuter) ringOuter.setAttribute("transform", `rotate(${{(t * 4.5).toFixed(2)}} 2100 2100)`);

  const orbitRadius = 780;
  const nSat = Math.max(1, satEls.length);
  for (let i = 0; i < satEls.length; i++) {{
    const el = satEls[i];
    if (!el) continue;
    const baseDeg = i * (360 / nSat) - 90;
    const rad = ((baseDeg + orbitDeg) * Math.PI) / 180;
    const dx = Math.cos(rad) * orbitRadius;
    const dy = Math.sin(rad) * orbitRadius;
    const cardTilt = (-cam.rot + (i % 2 === 0 ? -1.8 : 1.8)).toFixed(2);
    el.style.transform = `translate(${{dx.toFixed(1)}}px, ${{dy.toFixed(1)}}px) rotate(${{cardTilt}}deg)`;
  }}

  const a = D.acts;
  const a1 = a[0], a2 = a[1], a3 = a[2], a4 = a[3], a5 = a[4], a6 = a[5];
  if (flightPath) {{
    if (t < a2.start + 0.8) {{
      flightPath.setAttribute("opacity", "0");
    }} else {{
      const fp = clamp((t - (a2.start + 0.8)) / Math.max(1.0, a6.start - a2.start - 1.5), 0, 1);
      flightPath.setAttribute("opacity", "0.75");
      flightPath.style.strokeDashoffset = String((pathLen * (1 - fp)).toFixed(1));
    }}
  }}

  if (t < a2.start) {{
    const p = clamp((t - 2.4) / Math.max(0.1, a1.duration - 2.4), 0, 1);
    for (let i = 0; i < 4; i++) await setIslFrame(i, 0.08 + p * 0.25);
  }} else if (t < a3.start) {{
    await setIslFrame(0, clamp((t - a2.start) / Math.max(0.1, a2.duration), 0, 1));
  }} else if (t < a4.start) {{
    await setIslFrame(1, clamp((t - a3.start) / Math.max(0.1, a3.duration), 0, 1));
  }} else if (t < a5.start) {{
    await setIslFrame(2, clamp((t - a4.start) / Math.max(0.1, a4.duration), 0, 1));
  }} else if (t < a6.start) {{
    await setIslFrame(3, clamp((t - a5.start) / Math.max(0.1, a5.duration), 0, 1));
  }} else {{
    const fp = clamp((t - a6.start) / Math.max(0.1, a6.duration), 0, 1);
    for (let i = 0; i < 4; i++) await setIslFrame(i, 0.30 + fp * 0.35);
  }}

  let kTxt = "", tTxt = "", bOp = 0;
  if (t < a2.start - 0.3) {{
    kTxt = t < 2.7 ? D.opener.kicker : D.orbit.kicker;
    tTxt = t < 2.7 ? D.opener.title : D.orbit.title;
    bOp = 1;
  }} else if (t >= a2.start + 0.6 && t < a3.start - 0.5) {{
    kTxt = D.islands[0].bannerKicker; tTxt = D.islands[0].bannerTitle; bOp = 1;
  }} else if (t >= a3.start + 0.6 && t < a4.start - 0.5) {{
    kTxt = D.islands[1].bannerKicker; tTxt = D.islands[1].bannerTitle; bOp = 1;
  }} else if (t >= a4.start + 0.6 && t < a5.start - 0.5) {{
    kTxt = D.islands[2].bannerKicker; tTxt = D.islands[2].bannerTitle; bOp = 1;
  }} else if (t >= a5.start + 1.2 && t < a6.start - 0.5) {{
    kTxt = D.islands[3].bannerKicker; tTxt = D.islands[3].bannerTitle; bOp = 1;
  }}
  fbWrap.style.opacity = String(bOp);
  if (bOp) {{ fbK.textContent = kTxt; fbT.textContent = tTxt; }}

  const finP = easeOut(clamp((t - (a6.start + 0.8)) / 1.1, 0, 1));
  finEl.style.opacity = String(finP.toFixed(3));
  finEl.style.transform = `translateY(-50%) scale(${{(0.92 + 0.08 * finP).toFixed(4)}})`;

  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{ activeSub = sb.text; break; }}
  }}
  subEl.textContent = activeSub;
}};

window.__seek = (t) => window.__seekAsync(t);
window.__seekAsync(0);
</script>
</body>
</html>"""


def compile_spatial_odyssey(
    spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    media_dir = out_dir / "assets/media"
    voice_dir = out_dir / "assets/voice"
    media_dir.mkdir(parents=True, exist_ok=True)
    voice_dir.mkdir(parents=True, exist_ok=True)

    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1440))
    fps = int(spec.get("fps", 30))
    aspect = str(spec.get("aspect", "")).strip()
    if aspect == "9:16":
        width, height = 1080, 1920
    elif aspect == "16:9":
        width, height = 1920, 1080
    elif aspect == "1:1":
        width, height = 1080, 1080

    theme_name = str(spec.get("theme", {}).get("palette", "midnight-cosmos") if isinstance(spec.get("theme"), dict) else spec.get("theme", "midnight-cosmos"))
    pal = PALETTES.get(theme_name, PALETTES["midnight-cosmos"])

    brand_in = spec.get("brand") or {}
    logo_rel = ""
    logo_src = _resolve_path(brand_in.get("logoImage"), spec_dir)
    if logo_src and logo_src.is_file():
        logo_rel = _copy_asset(logo_src, media_dir, "brand_logo")
    brand = {
        "name": str(brand_in.get("name") or spec.get("title") or "Spatial Canvas"),
        "logo": logo_rel,
        "hubKicker": str(brand_in.get("hubKicker") or "INFINITE CANVAS"),
        "hubTags": list(brand_in.get("hubTags") or ["路线漫游", "立体书册", "地图联动"]),
        "slogan": str(brand_in.get("slogan") or "把内容铺成一张可游览的空间画布"),
        "cta": str(brand_in.get("cta") or "立即体验"),
    }

    opener_in = spec.get("opener") or {}
    raw_slides = opener_in.get("slides") or [
        {"title": "Slide 01 · 线性翻页", "section": "SECTION 01", "bullets": ["• 只能按顺序一页页往后翻", "• 很难一次看清全局结构"]},
        {"title": "Slide 02 · 孤立图文", "section": "SECTION 02", "bullets": ["• 拆成多页后前后关联变弱", "• 观众容易忘记前文位置"]},
        {"title": "Slide 03 · 固定版式", "section": "SECTION 03", "bullets": ["• 无法自由缩放与跨节点跳转"]},
    ]
    slides_out = []
    for i, sl in enumerate(raw_slides[:4]):
        img_rel = ""
        img_src = _resolve_path(sl.get("image"), spec_dir)
        if img_src and img_src.is_file():
            img_rel = _copy_asset(img_src, media_dir, f"ppt_slide_{i}")
        slides_out.append({
            "title": str(sl.get("title") or f"Slide 0{i+1}"),
            "thumbTitle": str(sl.get("thumbTitle") or sl.get("title") or f"Slide 0{i+1}"),
            "section": str(sl.get("section") or f"SECTION 0{i+1}"),
            "borderColor": str(sl.get("borderColor") or "#1d4ed8"),
            "bullets": [str(b) for b in (sl.get("bullets") or [])],
            "image": img_rel,
        })
    opener = {
        "windowTitle": str(opener_in.get("windowTitle") or "Presentation.pptx — PowerPoint"),
        "chromeColor": str(opener_in.get("chromeColor") or "#c43e1c"),
        "ribbonTabs": list(opener_in.get("ribbonTabs") or ["开始", "插入", "设计", "切换", "动画", "幻灯片放映"]),
        "footerHint": str(opener_in.get("footerHint") or "常规线性汇报模板 · 只能按顺序一页页翻看"),
        "kicker": str(opener_in.get("kicker") or "GOODBYE LINEAR SLIDES"),
        "title": str(opener_in.get("title") or "别再一页页翻 PPT"),
        "spoken": str(opener_in.get("spoken") or "还在做一页页往下翻的 PPT 吗？换个思路，把整份内容铺成一张可以游览的空间画布。"),
        "slides": slides_out,
    }

    orbit_in = spec.get("orbit") or {}
    orbit_meta = {
        "kicker": str(orbit_in.get("kicker") or "INFINITE SPATIAL CANVAS"),
        "title": str(orbit_in.get("title") or "把内容铺成可游览的画布"),
    }

    raw_sats = orbit_in.get("satellites") or []
    sats_out = []
    for i, s in enumerate(raw_sats[:8]):
        img_rel = ""
        img_src = _resolve_path(s.get("image"), spec_dir)
        if img_src and img_src.is_file():
            img_rel = _copy_asset(img_src, media_dir, f"sat_{i}")
        acc = str(s.get("accent") or DEFAULT_ISLAND_ACCENTS[i % 4])
        sats_out.append({
            "image": img_rel,
            "tag": str(s.get("tag") or f"NODE 0{i+1}"),
            "label": str(s.get("label") or f"空间节点 0{i+1}"),
            "accent": acc,
            "border": str(s.get("border") or DEFAULT_ISLAND_BORDERS[i % 4]),
        })

    raw_islands = list(spec.get("islands") or [])
    if len(raw_islands) < 4:
        while len(raw_islands) < 4:
            k = len(raw_islands)
            raw_islands.append({"title": f"0{k+1} · 空间场景", "spoken": f"第 {k+1} 个空间演示场景。"})

    islands_out = []
    prompt_node = None
    for i in range(4):
        isl = raw_islands[i]
        coords = DEFAULT_ISLAND_COORDS[i]
        frames: list[str] = []
        vid_src = _resolve_path(isl.get("video"), spec_dir)
        fdir_src = _resolve_path(isl.get("framesDir"), spec_dir)
        img_src = _resolve_path(isl.get("image"), spec_dir)
        if vid_src and vid_src.is_file():
            frames = _extract_video_seq(vid_src, media_dir / f"seq_isl_{i}", f"assets/media/seq_isl_{i}")
        elif fdir_src and fdir_src.is_dir():
            dst_sub = media_dir / f"seq_isl_{i}"
            dst_sub.mkdir(parents=True, exist_ok=True)
            src_fs = sorted([p for p in fdir_src.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")])
            for j, fp in enumerate(src_fs):
                dst_f = dst_sub / f"f_{j:03d}{fp.suffix.lower()}"
                shutil.copy2(fp, dst_f)
                frames.append(f"assets/media/seq_isl_{i}/{dst_f.name}")
        elif img_src and img_src.is_file():
            frames = [_copy_asset(img_src, media_dir, f"isl_{i}")]

        if i == 3 and isinstance(isl.get("promptCard"), dict):
            prompt_node = isl["promptCard"]

        islands_out.append({
            **coords,
            "title": str(isl.get("title") or f"0{i+1} · 空间场景"),
            "subtitle": str(isl.get("subtitle") or ""),
            "footer": str(isl.get("footer") or ""),
            "tag": str(isl.get("tag") or f"MODE 0{i+1}"),
            "accent": str(isl.get("accent") or DEFAULT_ISLAND_ACCENTS[i]),
            "border": str(isl.get("border") or DEFAULT_ISLAND_BORDERS[i]),
            "mediaBg": str(isl.get("mediaBg") or "#10141e"),
            "fit": str(isl.get("fit") or "cover"),
            "bannerKicker": str(isl.get("bannerKicker") or f"WAYPOINT 0{i+1}"),
            "bannerTitle": str(isl.get("bannerTitle") or isl.get("title") or f"场景 0{i+1}"),
            "spoken": str(isl.get("spoken") or ""),
            "frames": frames,
        })

    # If user didn't supply 8 explicit satellites, auto-populate cleanly from island stills!
    if not sats_out:
        for i in range(8):
            isl = islands_out[i % 4]
            f_list = isl["frames"]
            pick = f_list[len(f_list) // 2] if f_list else ""
            sats_out.append({
                "image": pick,
                "tag": isl["tag"],
                "label": isl["title"],
                "accent": isl["accent"],
                "border": isl["border"],
            })

    finale_in = spec.get("finale") or {}
    finale = {
        "spoken": str(finale_in.get("spoken") or f"现在就来体验 {brand['name']}，把想法铺成一张空间画布。"),
        "slogan": str(finale_in.get("slogan") or brand["slogan"]),
        "badges": list(finale_in.get("badges") or ["离线播放包", "在线链接分享"]),
        "cta": str(finale_in.get("cta") or brand["cta"]),
    }

    acts_def = [
        {"id": "act1", "prePad": 0.16, "postPad": 0.30, "spoken": opener["spoken"], "fallbackDur": 9.5},
        {"id": "act2", "prePad": 0.25, "postPad": 0.35, "spoken": islands_out[0]["spoken"], "fallbackDur": 9.0},
        {"id": "act3", "prePad": 0.25, "postPad": 0.35, "spoken": islands_out[1]["spoken"], "fallbackDur": 8.5},
        {"id": "act4", "prePad": 0.25, "postPad": 0.35, "spoken": islands_out[2]["spoken"], "fallbackDur": 8.5},
        {"id": "act5", "prePad": 0.25, "postPad": 0.38, "spoken": islands_out[3]["spoken"], "fallbackDur": 9.5},
        {"id": "act6", "prePad": 0.25, "postPad": 0.90, "spoken": finale["spoken"], "fallbackDur": 7.0},
    ]

    texts = [a["spoken"] for a in acts_def]
    voice_gender = str(spec.get("voiceGender") or "male")
    voice_rate = str(spec.get("voiceRate") or "+8%")
    wav_paths: list[str] = []
    if tts_mode != "none" and any(t.strip() for t in texts):
        wav_paths = studio_voice.synthesize_studio_edge(texts, voice_dir, voice_gender=voice_gender, rate=voice_rate)
    else:
        wav_paths = ["" for _ in texts]

    acts_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    cursor_t = 0.0
    for act, wp in zip(acts_def, wav_paths):
        vdur = round(_probe_dur(Path(wp)), 3) if (wp and Path(wp).is_file()) else float(act["fallbackDur"])
        pre, post = act["prePad"], act["postPad"]
        dur = round(pre + vdur + post, 3)
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)
        v_start = round(start_t + pre, 3)
        if wp and Path(wp).is_file():
            voice_cues.append({"actId": act["id"], "voiceStart": v_start, "voiceDur": vdur, "wav": str(wp)})
        if act["spoken"]:
            sub_beats.extend(_split_subtitle_beats(act["spoken"], v_start, vdur))
        acts_tl.append({"id": act["id"], "spoken": act["spoken"], "start": start_t, "end": end_t, "duration": dur})
        cursor_t = end_t

    total_dur = round(cursor_t, 3)
    a1, a2, a3, a4, a5, a6 = acts_tl

    cam_keys = [
        {"t": 0.0,               "cx": 2100, "cy": 2100, "zoom": 1.14,  "rot": 0.0},
        {"t": 2.35,              "cx": 2100, "cy": 2100, "zoom": 1.12,  "rot": 0.0},
        {"t": 4.7,               "cx": 2100, "cy": 2100, "zoom": 0.276, "rot": -5.2},
        {"t": 8.0,               "cx": 2100, "cy": 2100, "zoom": 0.282, "rot": 4.5},
        {"t": a2["start"],       "cx": 2100, "cy": 2100, "zoom": 0.292, "rot": 0.0},
        {"t": a2["start"] + 1.3, "cx": 950,  "cy": 790,  "zoom": 0.96,  "rot": 2.2},
        {"t": a3["start"] - 0.6, "cx": 950,  "cy": 790,  "zoom": 1.00,  "rot": 2.2},
        {"t": a3["start"] + 0.1, "cx": 2100, "cy": 740,  "zoom": 0.46,  "rot": 0.0},
        {"t": a3["start"] + 1.1, "cx": 3250, "cy": 790,  "zoom": 0.96,  "rot": -2.2},
        {"t": a4["start"] - 0.6, "cx": 3250, "cy": 790,  "zoom": 1.00,  "rot": -2.2},
        {"t": a4["start"] + 0.1, "cx": 2100, "cy": 2100, "zoom": 0.40,  "rot": 0.0},
        {"t": a4["start"] + 1.1, "cx": 950,  "cy": 3410, "zoom": 0.96,  "rot": -2.0},
        {"t": a5["start"] - 0.6, "cx": 950,  "cy": 3410, "zoom": 1.00,  "rot": -2.0},
    ]
    if prompt_node:
        cam_keys.extend([
            {"t": a5["start"] + 0.5, "cx": 2100, "cy": 3405, "zoom": 1.16, "rot": 0.0},
            {"t": a5["start"] + 1.9, "cx": 2100, "cy": 3405, "zoom": 1.20, "rot": 0.0},
            {"t": a5["start"] + 2.9, "cx": 3250, "cy": 3410, "zoom": 0.96, "rot": 2.0},
        ])
    else:
        cam_keys.extend([
            {"t": a5["start"] + 0.1, "cx": 2100, "cy": 3405, "zoom": 0.46, "rot": 0.0},
            {"t": a5["start"] + 1.1, "cx": 3250, "cy": 3410, "zoom": 0.96, "rot": 2.0},
        ])
    cam_keys.extend([
        {"t": a6["start"] - 0.5, "cx": 3250, "cy": 3410, "zoom": 1.01,  "rot": 2.0},
        {"t": a6["start"] + 1.1, "cx": 2100, "cy": 2100, "zoom": 0.305, "rot": 0.0},
        {"t": total_dur,         "cx": 2100, "cy": 2100, "zoom": 0.288, "rot": 0.0},
    ])

    sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_whoosh = sfx_dir / "sfx-whoosh.wav" if (sfx_dir / "sfx-whoosh.wav").is_file() else sfx_dir / "scrapbook-paper-turn.wav"
    sfx_ding = sfx_dir / "sfx-ding.wav"
    sfx_cues = [
        (2.35, sfx_whoosh, 0.34),
        (a2["start"], sfx_whoosh, 0.30),
        (a3["start"] - 0.5, sfx_whoosh, 0.30),
        (a4["start"] - 0.5, sfx_whoosh, 0.30),
        (a5["start"] + (2.0 if prompt_node else 0.0), sfx_whoosh, 0.30),
        (a6["start"] - 0.4, sfx_whoosh, 0.32),
        (a6["start"] + 0.9, sfx_ding, 0.26),
    ]

    tracks_dir = STUDIO_ROOT / "assets/music/tracks"
    bgm_path: Path | None = None
    bgm_vol = float(spec.get("bgmVolume", 0.22))
    bgm_offset = float(spec.get("bgmOffset", 0.0))
    if bgm_arg == "none":
        bgm_path = None
    elif bgm_arg not in ("auto", "default", "procedural"):
        bgm_path = _resolve_path(bgm_arg, spec_dir)
    elif bgm_arg == "procedural":
        bgm_path = out_dir / "assets/spatial_pulse_bgm.wav"
        _synth_driving_pulse_bgm(bgm_path, total_dur)
    else:
        if (tracks_dir / "cutting-edge.mp3").is_file():
            bgm_path = tracks_dir / "cutting-edge.mp3"
        else:
            bgm_path = out_dir / "assets/spatial_pulse_bgm.wav"
            _synth_driving_pulse_bgm(bgm_path, total_dur)

    bgm_name = _mix_spatial_audio(
        out_dir / "assets/audio.wav", total_dur, bgm_path, bgm_vol, bgm_offset, voice_cues, sfx_cues
    )

    font_spec = {
        "fontPreset": str(spec.get("fontPreset") or "tech-cinema"),
        "title": brand["name"],
        "texts": texts + [opener["title"], orbit_meta["title"], finale["cta"]] + [x["title"] for x in islands_out],
    }
    font_css, font_loader_html = build_studio_font_assets(font_spec, out_dir, default_preset="tech-cinema")

    payload = {
        "duration": total_dur,
        "width": width,
        "height": height,
        "fps": fps,
        "brand": brand,
        "opener": opener,
        "orbit": orbit_meta,
        "satellites": sats_out,
        "islands": islands_out,
        "promptNode": prompt_node,
        "finale": finale,
        "acts": acts_tl,
        "camKeys": cam_keys,
        "subs": sub_beats,
    }
    (out_dir / "index.html").write_text(_render_html(payload, pal, font_css, font_loader_html), encoding="utf-8")
    tl = {
        "mechanism": "spatial-odyssey",
        "width": width,
        "height": height,
        "fps": fps,
        "duration": total_dur,
        "bgmSource": bgm_name,
        "voiceCount": len(voice_cues),
        "acts": acts_tl,
    }
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    return tl
