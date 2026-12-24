#!/usr/bin/env python3
"""Generic Beat-Locked Zero-Voiceover Flash Launch Templates for short-video-studio (`engines/launch`).

Provides two high-tempo, strict-BPM, chaptered, zero-voiceover vertical (3:4 default) templates:
  1. `art-style-flash`     (default 128 BPM, ~24s) — Anchored brand emblem hard-cutting across
     wildly contrasting visual era worlds (vaporwave / blueprint / optics prism / golden / pop)
     -> 0.5-beat hyper-strobe -> sudden quiet obsidian black & white luxury finale.
  2. `kinetic-drop-launch` (default 120 BPM, ~28s) — Commercial sneaker/hardware drop aesthetic:
     horizontal filmstrip ticker + 3-bar diagonal slash mask -> giant kinetic chapter slams
     (cobalt athletic / CAD wireframe / repeating brand wall / crimson drop) -> chalk-white
     concentric crimson ring finale.

Both compilers are 100% data-driven from generic JSON specs and support static `image`,
animated `framesDir` (`_frames`), optional `browserBar` webpage-preview framing, and clean
typographic fallback cards when media is omitted.
"""
from __future__ import annotations

import array
import html as html_lib
import json
import math
import random
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BGM = ENGINE_ROOT / "assets/audio/opus_showcase_bgm.m4a"
SR = 48000

BEAT_FLASH_MECHANISMS = ("art-style-flash", "kinetic-drop-launch")


def _bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for cand in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}", f"/usr/bin/{name}"):
        if Path(cand).is_file():
            return cand
    return name


def _write_stereo_wav(path: Path, left: list[float], right: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(left), len(right))
    pcm = array.array("h", [0] * (n * 2))
    for i in range(n):
        pcm[2 * i] = int(max(-0.98, min(0.98, left[i])) * 32767)
        pcm[2 * i + 1] = int(max(-0.98, min(0.98, right[i])) * 32767)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _add_boom(bl: list[float], br: list[float], t0: float, amp: float = 0.50, dur: float = 0.36) -> None:
    s = int(t0 * SR)
    e = min(len(bl), s + int(dur * SR))
    for idx in range(max(0, s), e):
        dt = (idx - s) / SR
        freq = 128.0 * math.exp(-dt * 9.5) + 42.0
        env = math.exp(-dt * 7.2) * (1.0 - math.exp(-dt * 260.0))
        click = math.sin(2.0 * math.pi * 1200.0 * dt) * math.exp(-dt * 120.0) * 0.28
        v = (math.sin(2.0 * math.pi * freq * dt) + click) * env * amp
        bl[idx] += v
        br[idx] += v


def _add_snap(bl: list[float], br: list[float], t0: float, amp: float = 0.32) -> None:
    rng = random.Random(int(t0 * 10000) + 13)
    s = int(t0 * SR)
    e = min(len(bl), s + int(0.085 * SR))
    prev = 0.0
    for idx in range(max(0, s), e):
        dt = (idx - s) / SR
        noise = rng.uniform(-1.0, 1.0)
        hp = noise - 0.65 * prev
        prev = noise
        tone = math.sin(2.0 * math.pi * 1780.0 * dt) * math.exp(-dt * 55.0)
        v = (hp * 0.65 + tone * 0.55) * math.exp(-dt * 38.0) * amp
        bl[idx] += v * 0.96
        br[idx] += v * 1.04


def _add_whoosh(bl: list[float], br: list[float], t_hit: float, dur: float = 0.24, amp: float = 0.22) -> None:
    rng = random.Random(int(t_hit * 1000) + 77)
    s = int((t_hit - dur * 0.72) * SR)
    n = max(1, int(dur * SR))
    e = min(len(bl), s + n)
    lp = 0.0
    for idx in range(max(0, s), e):
        p = (idx - s) / n
        env = math.sin(math.pi * p) ** 1.6
        lp += (0.06 + 0.38 * (p ** 1.5)) * (rng.uniform(-1.0, 1.0) - lp)
        v = lp * env * amp
        bl[idx] += v * (1.2 - 0.3 * p)
        br[idx] += v * (0.8 + 0.3 * p)


def _add_chime(bl: list[float], br: list[float], t0: float, freqs: tuple[float, ...], dur: float = 2.6, amp: float = 0.16) -> None:
    s = int(t0 * SR)
    e = min(len(bl), s + int(dur * SR))
    for idx in range(max(0, s), e):
        dt = (idx - s) / SR
        env = math.exp(-dt * 2.0) * (1.0 - math.exp(-dt * 90.0))
        v = sum(math.sin(2.0 * math.pi * f * dt) for f in freqs) / len(freqs) * env * amp
        bl[idx] += v
        br[idx] += v


def mix_beat_flash_audio(
    out_wav: Path,
    *,
    duration: float,
    bpm: float,
    bgm_path: Path | None,
    bgm_offset: float,
    bgm_cut_at: float | None,
    booms: list[float],
    snaps: list[float],
    whooshes: list[float],
    chimes: list[tuple[float, tuple[float, ...], float]],
    bgm_vol: float = 0.84,
) -> str:
    """Mix beat-locked BGM + procedural transient SFX into stereo 48kHz WAV (zero voiceover)."""
    n_samples = int(math.ceil(duration * SR))
    bl = [0.0] * n_samples
    br = [0.0] * n_samples

    for t in booms:
        _add_boom(bl, br, t)
    for t in snaps:
        _add_snap(bl, br, t)
    for t in whooshes:
        _add_whoosh(bl, br, t)
    for t, freqs, cdur in chimes:
        _add_chime(bl, br, t, freqs, dur=cdur)

    src_bgm = bgm_path if (bgm_path and bgm_path.is_file()) else (DEFAULT_BGM if DEFAULT_BGM.is_file() else None)
    if not src_bgm:
        # Procedural fallback pulse bed if BGM file missing
        beat_sec = 60.0 / bpm
        for i in range(n_samples):
            t = i / SR
            if bgm_cut_at is not None and t >= bgm_cut_at:
                continue
            bt = t % beat_sec
            kick = math.sin(2.0 * math.pi * (96.0 * math.exp(-bt * 16.0) + 46.0) * bt) * math.exp(-bt * 10.0) * 0.36
            bass = math.sin(2.0 * math.pi * 55.0 * t) * 0.18
            bl[i] += kick + bass
            br[i] += kick + bass
        _write_stereo_wav(out_wav, bl, br)
        return "procedural_beat"

    sfx_tmp = out_wav.parent / "_beat_flash_sfx.wav"
    _write_stereo_wav(sfx_tmp, bl, br)

    tempo = max(0.5, min(2.0, bpm / 120.0))
    bgm_filters = [f"atempo={tempo:.6f}", f"volume={bgm_vol:.2f}"]
    if bgm_cut_at is not None and bgm_cut_at < duration - 0.4:
        bgm_filters.append(f"afade=t=out:st={max(0.0, bgm_cut_at - 0.12):.3f}:d=0.14")
        bgm_filters.append(f"atrim=0:{bgm_cut_at + 0.05:.3f}")
        bgm_filters.append(f"apad=whole_dur={duration:.3f}")
    else:
        bgm_filters.append(f"atrim=0:{duration:.3f}")
        bgm_filters.append(f"afade=t=out:st={max(0.0, duration - 1.1):.3f}:d=1.1")

    fc = (
        f"[0:a]{','.join(bgm_filters)},aresample={SR}[bgm];"
        f"[1:a]aresample={SR}[sfx];"
        f"[bgm][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]"
    )
    subprocess.run(
        [
            _bin("ffmpeg"), "-y", "-v", "error",
            "-ss", f"{bgm_offset:.3f}", "-stream_loop", "-1", "-i", str(src_bgm),
            "-i", str(sfx_tmp),
            "-filter_complex", fc,
            "-map", "[out]", "-ar", str(SR), "-ac", "2", "-t", f"{duration:.3f}",
            str(out_wav),
        ],
        check=True,
    )
    sfx_tmp.unlink(missing_ok=True)
    return src_bgm.name


def _normalize_chapters_art(spec: dict[str, Any]) -> list[dict[str, Any]]:
    default_themes = ["blueprint", "prism", "gold", "pop"]
    raw = spec.get("chapters") or []
    if not raw:
        raw = [
            {"kicker": "CHAPTER 01 · DATA", "title": "交互图表", "subtitle": "确定性可视化渲染", "theme": "blueprint", "tags": ["CHART", "DASHBOARD"], "items": [{"label": "Live Dashboard", "pill": "01"}]},
            {"kicker": "CHAPTER 02 · SPATIAL", "title": "3D 空间", "subtitle": "立体实时态势联动", "theme": "prism", "tags": ["WEBGL 3D", "MAP"], "items": [{"label": "3D Spatial View", "pill": "02"}]},
            {"kicker": "CHAPTER 03 · EDITORIAL", "title": "杂志排版", "subtitle": "出版级版式输出", "theme": "gold", "tags": ["EDITORIAL", "3:4"], "items": [{"label": "Magazine Spread", "pill": "03"}]},
            {"kicker": "CHAPTER 04 · SOCIAL", "title": "交互预览", "subtitle": "多端翻页一键导出", "theme": "pop", "tags": ["WEB PREVIEW", "EXPORT"], "items": [{"label": "Web Preview App", "pill": "04", "browserBar": True}]},
        ]
    out = []
    for i, ch in enumerate(raw[:5]):
        c = dict(ch)
        c.setdefault("num", f"{i + 1:02d}")
        c.setdefault("theme", default_themes[i % len(default_themes)])
        c.setdefault("kicker", f"CHAPTER {i + 1:02d}")
        c.setdefault("title", f"模块 {i + 1}")
        c.setdefault("subtitle", "")
        c.setdefault("tags", [])
        c.setdefault("items", [{"label": c["title"], "pill": c["num"]}])
        out.append(c)
    return out


def _normalize_chapters_drop(spec: dict[str, Any]) -> list[dict[str, Any]]:
    default_styles = ["cobalt", "wireframe", "repeat-wall", "crimson-drop"]
    raw = spec.get("chapters") or []
    if not raw:
        raw = [
            {"num": "01", "kicker": "CHAPTER 01 · ENGINE", "title": "交互图表与看板", "subtitle": "SCROLLED LIVE CHARTS", "style": "cobalt", "items": [{"label": "Live Dashboard", "pill": "DASHBOARD"}]},
            {"num": "02", "kicker": "CHAPTER 02 · SPATIAL 3D", "title": "3D 空间大屏", "subtitle": "60 FPS WEBGL", "style": "wireframe", "items": [{"label": "3D Spatial Globe", "pill": "3D MAP"}]},
            {"num": "03", "kicker": "CHAPTER 03 · EDITORIAL", "title": "杂志风图文", "subtitle": "PRINT-GRADE HTML", "style": "repeat-wall", "wallWords": ["magazine", "editorial", "layout", "print"], "items": [{"label": "Editorial Cover", "pill": "MAGAZINE"}]},
            {"num": "04", "kicker": "CHAPTER 04 · WEB APP", "title": "爆款图文预览页", "subtitle": "INTERACTIVE WEB OUTPUT", "style": "crimson-drop", "wallWords": ["WEB PREVIEW", "CAROUSEL", "ONE PROMPT"], "items": [{"label": "Web Preview", "pill": "WEB APP", "browserBar": True}]},
        ]
    out = []
    for i, ch in enumerate(raw[:5]):
        c = dict(ch)
        c.setdefault("num", f"{i + 1:02d}")
        c.setdefault("style", default_styles[i % len(default_styles)])
        c.setdefault("kicker", f"CHAPTER {i + 1:02d}")
        c.setdefault("title", f"模块 {i + 1}")
        c.setdefault("subtitle", "")
        c.setdefault("wallWords", ["launch", "studio", "motion", "build"])
        c.setdefault("items", [{"label": c["title"], "pill": c["num"]}])
        out.append(c)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# TEMPLATE 5: art-style-flash (128 BPM Art-History Style Flash, Zero Voiceover)
# ─────────────────────────────────────────────────────────────────────────────

def build_art_style_flash_html(
    spec: dict[str, Any],
    width: int,
    height: int,
    fps: int,
    *,
    font_css: str = "",
    font_loader_html: str = "",
) -> tuple[str, dict[str, Any]]:
    bpm = float(spec.get("bpm", 128.0))
    beat = 60.0 / bpm
    chapters = _normalize_chapters_art(spec)
    n_ch = len(chapters)

    # Beat layout:
    # Opener: 4 beats | Each chapter: 2-beat title + 6-beat stage = 8 beats | Strobe: 6 beats | Quiet finale: 9.2 beats
    opener_end = 4.0
    ch_beats = 8.0
    strobe_start = opener_end + n_ch * ch_beats
    finale_start = strobe_start + 6.0
    total_beats = finale_start + 9.2
    duration = round(total_beats * beat, 3)

    opener = spec.get("opener") or {}
    finale = spec.get("finale") or {}
    brand = str(spec.get("brand") or finale.get("brand") or "VisActor / skills")
    logo_image = str(spec.get("logoImage") or opener.get("logoImage") or finale.get("logoImage") or "").strip()
    logo_char = str(opener.get("logoChar") or spec.get("logoChar") or "").strip()
    left_digits = str(opener.get("leftDigits") or f"{n_ch * 3:02d}")
    right_digits = str(opener.get("rightDigits") or "UI")
    opener_sub = str(opener.get("subtitle") or "ONE REPO · VISUAL SKILL MATRIX")

    # Derive strobe items automatically from chapters if not explicitly given
    strobe_items = spec.get("strobe") or []
    if not strobe_items:
        for ch in chapters:
            for it in ch.get("items", []):
                strobe_items.append({
                    "image": it.get("image", ""),
                    "_frames": it.get("_frames", []),
                    "label": str(it.get("pill") or it.get("label") or ch["title"]).upper()[:24],
                })
    if not strobe_items:
        strobe_items = [{"image": "", "_frames": [], "label": brand.upper()[:24]}]

    payload = {
        "bpm": bpm,
        "beat": beat,
        "brand": brand,
        "logoImage": logo_image,
        "logoChar": logo_char,
        "leftDigits": left_digits,
        "rightDigits": right_digits,
        "openerSub": opener_sub,
        "chapters": chapters,
        "strobe": strobe_items,
        "openerEnd": opener_end,
        "chBeats": ch_beats,
        "strobeStart": strobe_start,
        "finaleStart": finale_start,
        "finale": {
            "tagline": str(finale.get("tagline") or "One repo. Visual skills that ship."),
            "ctaCmd": str(finale.get("ctaCmd") or spec.get("installCmd") or "$ npx skills add your-org/skills"),
            "url": str(finale.get("url") or spec.get("repoUrl") or ""),
        },
    }
    title = html_lib.escape(str(spec.get("title") or f"{brand} — Art-Style Flash"))
    payload_json = json.dumps(payload, ensure_ascii=False)

    html_str = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width={width},height={height},initial-scale=1"/>
<title>{title}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden; background: #0d0d10;
    font-family: var(--font-sans, "Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif);
    color: #fff; -webkit-font-smoothing: antialiased;
  }}
  .display {{ font-family: var(--font-display, "Smiley Sans", "Syne", "Noto Sans SC", sans-serif); }}
  .serif {{ font-family: var(--font-serif, "Noto Serif SC", "Songti SC", Georgia, serif); }}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace); }}
  #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
  .layer {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; pointer-events: none; }}
  #hud {{
    position: absolute; top: 44px; left: 52px; right: 52px; z-index: 80;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 19px; font-weight: 800; letter-spacing: 0.14em; pointer-events: none;
  }}
  .hud-pill {{
    padding: 8px 18px; border-radius: 999px;
    background: rgba(10,10,14,0.72); border: 1.5px solid rgba(255,255,255,0.22); color: #fff;
  }}
  .vw-grid {{
    position: absolute; left: -240px; right: -240px; bottom: -120px; height: 640px;
    background-image:
      linear-gradient(rgba(255,110,199,0.55) 2px, transparent 2px),
      linear-gradient(90deg, rgba(120,210,255,0.5) 2px, transparent 2px);
    background-size: 84px 64px;
    transform: perspective(520px) rotateX(64deg);
  }}
  .klimt-col {{
    position: absolute; top: 0; bottom: 0; width: 165px;
    background-image:
      radial-gradient(circle at 30% 25%, #f59e0b 10px, transparent 11px),
      radial-gradient(circle at 70% 65%, #38bdf8 9px, transparent 10px),
      repeating-linear-gradient(45deg, #1c1917 0 18px, #eab308 18px 36px, #fef08a 36px 46px);
    opacity: 0.88;
  }}
  .stage-card {{
    border-radius: 26px; overflow: hidden;
    box-shadow: 0 36px 90px rgba(0,0,0,0.62);
    border: 2.5px solid rgba(255,255,255,0.22);
  }}
  .browser-chrome {{
    background: #1b1d24; padding: 14px 20px; display: flex; align-items: center; gap: 10px;
    border-bottom: 1.5px solid rgba(255,255,255,0.1);
  }}
  #flash {{
    position: absolute; inset: 0; z-index: 95; background: #ffffff;
    opacity: 0; pointer-events: none;
  }}
</style>
</head>
<body data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
<div id="root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
  <div id="hud">
    <div id="hud-ch" class="hud-pill mono"></div>
    <div id="hud-tag" class="hud-pill mono"></div>
  </div>

  <!-- Opener -->
  <div id="sc-open" class="layer" style="background:linear-gradient(180deg,#1d1145 0%,#6d2879 44%,#ec7fa9 72%,#26113a 100%);">
    <div class="vw-grid"></div>
    <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding-bottom:150px;">
      <div style="display:flex;align-items:center;gap:34px;">
        <div id="open-l" style="font-size:164px;font-weight:900;letter-spacing:-0.05em;background:linear-gradient(180deg,#fff 0%,#a5b4fc 48%,#312e81 52%,#f472b6 100%);-webkit-background-clip:text;-webkit-text-fill-color:transparent;"></div>
        <div id="open-logo" style="width:236px;height:236px;border-radius:58px 58px 58px 14px;background:linear-gradient(135deg,#fde047,#f472b6,#60a5fa);padding:16px;box-shadow:0 0 80px rgba(244,114,182,0.72);">
          <div style="width:100%;height:100%;border-radius:44px 44px 44px 8px;background:rgba(24,14,52,0.88);display:flex;align-items:center;justify-content:center;font-size:118px;font-weight:900;color:#fff;" id="open-char"></div>
        </div>
        <div id="open-r" style="font-size:164px;font-weight:900;letter-spacing:-0.05em;background:linear-gradient(180deg,#fff 0%,#a5b4fc 48%,#312e81 52%,#f472b6 100%);-webkit-background-clip:text;-webkit-text-fill-color:transparent;"></div>
      </div>
      <div id="open-sub" class="mono" style="margin-top:44px;font-size:30px;font-weight:900;letter-spacing:0.2em;color:#fef08a;text-shadow:0 6px 20px rgba(0,0,0,0.5);"></div>
    </div>
  </div>

  <!-- Dynamic Chapter Layer -->
  <div id="sc-ch" class="layer"></div>

  <!-- Hyper Strobe Layer -->
  <div id="sc-strobe" class="layer" style="background:#0a0a0d;">
    <img id="st-bg" src="" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:brightness(0.45) saturate(1.25);display:none;"/>
    <div id="st-fallback" style="position:absolute;inset:0;background:radial-gradient(circle at 50% 45%,#312e81,#09090b 70%);"></div>
    <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;">
      <div id="st-emblem" style="width:300px;height:300px;border-radius:76px 76px 76px 20px;background:#ffffff;box-shadow:0 0 110px rgba(255,255,255,0.45);display:flex;align-items:center;justify-content:center;font-size:152px;font-weight:900;color:#0a0a0d;"></div>
      <div id="st-label" class="mono" style="margin-top:42px;background:#0a0a0d;color:#fff;padding:12px 32px;border-radius:999px;border:2px solid #fff;font-size:28px;font-weight:900;letter-spacing:0.14em;"></div>
    </div>
  </div>

  <!-- Dead-Quiet Minimalist Finale -->
  <div id="sc-fin" class="layer" style="background:#111113;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
    <div id="fin-wrap" style="display:flex;flex-direction:column;align-items:center;padding:0 64px;">
      <div id="fin-logo" style="width:206px;height:206px;border-radius:54px 54px 54px 14px;background:#ffffff;display:flex;align-items:center;justify-content:center;font-size:108px;font-weight:900;color:#111113;margin-bottom:50px;"></div>
      <div id="fin-brand" style="font-size:84px;font-weight:900;letter-spacing:-0.03em;color:#ffffff;"></div>
      <div id="fin-tag" style="margin-top:20px;font-size:32px;font-weight:500;color:rgba(255,255,255,0.68);"></div>
      <div id="fin-cmd" class="mono" style="margin-top:50px;padding:18px 38px;border-radius:999px;border:1.5px solid rgba(255,255,255,0.28);background:rgba(255,255,255,0.06);font-size:24px;color:#e2e8f0;font-weight:700;"></div>
      <div id="fin-url" class="mono" style="margin-top:22px;font-size:20px;color:rgba(255,255,255,0.42);"></div>
    </div>
  </div>

  <div id="flash"></div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="auto"></audio>
<script>
const D = {payload_json};
const BEAT = D.beat;
const $ = id => document.getElementById(id);
const cl = (v,a,b)=>Math.max(a,Math.min(b,v));
const eo = x=>1-Math.pow(1-cl(x,0,1),3);
const esc = s => String(s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");

$("open-l").textContent = D.leftDigits;
$("open-r").textContent = D.rightDigits;
if (D.logoImage) {{
  $("open-char").innerHTML = `<img src="${{esc(D.logoImage)}}" style="width:76%;height:76%;object-fit:contain;border-radius:24px;"/>`;
  $("st-emblem").innerHTML = `<img src="${{esc(D.logoImage)}}" style="width:76%;height:76%;object-fit:contain;border-radius:36px;"/>`;
  $("fin-logo").innerHTML = `<img src="${{esc(D.logoImage)}}" style="width:76%;height:76%;object-fit:contain;border-radius:28px;"/>`;
}} else if (D.logoChar) {{
  $("open-char").textContent = D.logoChar;
  $("st-emblem").textContent = D.logoChar;
  $("fin-logo").textContent = D.logoChar;
}} else {{
  $("open-logo").style.display = "none";
  $("st-emblem").style.display = "none";
  $("fin-logo").style.display = "none";
}}
$("open-sub").textContent = D.openerSub;
$("fin-brand").textContent = D.brand;
$("fin-tag").textContent = D.finale.tagline;
$("fin-cmd").textContent = D.finale.ctaCmd;
$("fin-url").textContent = D.finale.url;

const THEMES = {{
  blueprint: {{
    accent: "#38bdf8", accentInk: "#061326", bg: "#0a1930", stageBg: "#0a1930",
    titleBg: "background:#0a1930;background-image:linear-gradient(rgba(96,165,250,0.16) 1px,transparent 1px),linear-gradient(90deg,rgba(96,165,250,0.16) 1px,transparent 1px);background-size:48px 48px;",
    kind: "blueprint"
  }},
  prism: {{
    accent: "#4ade80", accentInk: "#050608", bg: "#050608", stageBg: "#050608",
    titleBg: "background:#050608;",
    kind: "prism"
  }},
  gold: {{
    accent: "#fde047", accentInk: "#161412", bg: "#9d7b24", stageBg: "#161412",
    titleBg: "background:#9d7b24;",
    kind: "gold"
  }},
  pop: {{
    accent: "#fb7185", accentInk: "#111114", bg: "#fde047", stageBg: "#111114",
    titleBg: "background:radial-gradient(rgba(220,38,38,0.18) 3px,transparent 3px),#fde047;background-size:24px 24px;",
    kind: "pop"
  }},
}};

let lastKey = "";
let lastStSrc = "";

function pickMediaSrc(item, segNorm) {{
  const frames = item._frames || [];
  if (frames.length) {{
    const fi = Math.min(frames.length - 1, Math.floor(cl(segNorm, 0, 0.999) * frames.length));
    return frames[fi];
  }}
  return item.image || "";
}}

function renderChapterTitle(ch, th) {{
  const lc = esc(D.logoChar);
  if (th.kind === "prism") {{
    return `<div style="position:absolute;inset:0;${{th.titleBg}}display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
      <svg viewBox="0 0 1080 1440" width="1080" height="1440" style="position:absolute;inset:0;">
        <line x1="0" y1="680" x2="420" y2="575" stroke="#ffffff" stroke-width="10" opacity="0.95"/>
        <polygon points="650,550 1080,460 1080,498 650,560" fill="#ef4444" opacity="0.9"/>
        <polygon points="650,560 1080,498 1080,536 650,570" fill="#f97316" opacity="0.9"/>
        <polygon points="650,570 1080,536 1080,574 650,580" fill="#eab308" opacity="0.9"/>
        <polygon points="650,580 1080,574 1080,612 650,590" fill="#22c55e" opacity="0.9"/>
        <polygon points="650,590 1080,612 1080,652 650,600" fill="#3b82f6" opacity="0.9"/>
        <polygon points="650,600 1080,652 1080,694 650,610" fill="#a855f7" opacity="0.9"/>
      </svg>
      <div style="position:relative;z-index:10;width:240px;height:240px;border-radius:62px 62px 62px 16px;background:rgba(12,14,18,0.88);border:6px solid #fff;box-shadow:0 0 70px rgba(96,165,250,0.65);display:flex;align-items:center;justify-content:center;font-size:122px;font-weight:900;color:#fff;">${{lc}}</div>
      <div style="position:relative;z-index:10;margin-top:64px;padding:0 56px;">
        <div class="mono" style="font-size:26px;color:#a5f3fc;letter-spacing:0.22em;">${{esc(ch.kicker)}}</div>
        <div style="font-size:126px;font-weight:900;letter-spacing:-0.04em;margin-top:12px;">${{esc(ch.title)}}</div>
      </div>
    </div>`;
  }}
  if (th.kind === "gold") {{
    return `<div style="position:absolute;inset:0;${{th.titleBg}}display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
      <div class="klimt-col" style="left:0;"></div><div class="klimt-col" style="right:0;"></div>
      <div style="position:relative;z-index:10;background:#1c1917;border:6px solid #fde047;border-radius:58px 58px 58px 14px;width:225px;height:225px;display:flex;align-items:center;justify-content:center;font-size:116px;font-weight:900;color:#fde047;box-shadow:0 24px 60px rgba(0,0,0,0.45);">${{lc}}</div>
      <div class="serif" style="position:relative;z-index:10;margin-top:44px;font-size:30px;color:#fef08a;letter-spacing:0.18em;font-weight:900;">${{esc(ch.kicker)}}</div>
      <div class="serif" style="position:relative;z-index:10;font-size:124px;font-weight:900;color:#1c1917;background:#fef08a;padding:8px 42px;border-radius:16px;margin-top:18px;box-shadow:12px 12px 0 #1c1917;">${{esc(ch.title)}}</div>
    </div>`;
  }}
  if (th.kind === "pop") {{
    return `<div style="position:absolute;inset:0;${{th.titleBg}}display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
      <div style="background:#ef4444;border:7px solid #111;border-radius:58px 58px 58px 14px;width:225px;height:225px;display:flex;align-items:center;justify-content:center;font-size:116px;font-weight:900;color:#fff;box-shadow:14px 14px 0 #111;">${{lc}}</div>
      <div class="mono" style="margin-top:42px;font-size:28px;color:#111;font-weight:900;letter-spacing:0.2em;">${{esc(ch.kicker)}}</div>
      <div style="font-size:132px;font-weight:900;color:#111;margin-top:10px;line-height:1.0;">${{esc(ch.title)}}</div>
    </div>`;
  }}
  return `<div style="position:absolute;inset:0;${{th.titleBg}}display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 56px;">
    <div class="mono" style="font-size:28px;color:${{th.accent}};letter-spacing:0.24em;font-weight:800;">${{esc(ch.kicker)}}</div>
    <div style="font-size:132px;font-weight:900;letter-spacing:-0.04em;margin-top:14px;line-height:1.04;">${{esc(ch.title)}}</div>
    ${{ch.subtitle ? `<div style="margin-top:26px;background:${{th.accent}};color:${{th.accentInk}};padding:12px 30px;border-radius:999px;font-size:26px;font-weight:900;">${{esc(ch.subtitle)}}</div>` : ""}}
  </div>`;
}}

function renderChapterStage(ch, th, item, src) {{
  const isBrowser = !!item.browserBar;
  const isPortraitImg = th.kind === "gold" && !isBrowser;
  let mediaHtml = "";
  if (src) {{
    if (isBrowser) {{
      mediaHtml = `<div class="stage-card" style="border-color:${{th.accent}};background:#ffffff;">
        <div class="browser-chrome">
          <span style="width:14px;height:14px;border-radius:50%;background:#ff5f56;"></span>
          <span style="width:14px;height:14px;border-radius:50%;background:#ffbd2e;"></span>
          <span style="width:14px;height:14px;border-radius:50%;background:#27c93f;"></span>
          <span class="mono" style="margin-left:14px;font-size:18px;color:#94a3b8;">${{esc(item.urlLabel || "preview.html · Interactive Output")}}</span>
        </div>
        <img id="ch-img" src="${{src}}" style="width:100%;height:auto;max-height:740px;object-fit:contain;background:#ffffff;display:block;"/>
      </div>`;
    }} else if (isPortraitImg) {{
      mediaHtml = `<div class="stage-card" style="border-color:${{th.accent}};background:#0e0d0c;width:690px;margin:0 auto;">
        <img id="ch-img" src="${{src}}" style="width:100%;height:870px;object-fit:contain;background:#0e0d0c;display:block;"/>
      </div>`;
    }} else {{
      mediaHtml = `<div class="stage-card" style="border-color:${{th.accent}};background:#0d1118;">
        <img id="ch-img" src="${{src}}" style="width:100%;height:716px;object-fit:contain;background:#0d1118;display:block;"/>
      </div>`;
    }}
  }} else {{
    mediaHtml = `<div class="stage-card" style="border-color:${{th.accent}};background:linear-gradient(145deg,#181a24,#0d0f15);height:720px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:56px;text-align:center;">
      <div class="mono" style="font-size:24px;color:${{th.accent}};letter-spacing:0.18em;margin-bottom:18px;">${{esc(item.pill || ch.num)}}</div>
      <div style="font-size:66px;font-weight:900;line-height:1.15;">${{esc(item.label || ch.title)}}</div>
      ${{item.sub ? `<div style="margin-top:20px;font-size:28px;color:#cbd5e1;">${{esc(item.sub)}}</div>` : ""}}
    </div>`;
  }}

  const pills = (item.featurePills || ch.tags || []).slice(0, 2);
  const footHtml = pills.length
    ? `<div style="display:flex;gap:14px;flex-wrap:wrap;">${{pills.map(p => `<span class="mono" style="background:rgba(255,255,255,0.08);border:1.5px solid ${{th.accent}};padding:10px 20px;border-radius:12px;font-size:20px;font-weight:800;color:#f8fafc;">${{esc(p)}}</span>`).join("")}}</div>`
    : `<div class="mono" style="font-size:20px;color:#94a3b8;">${{esc(D.brand)}}</div>`;

  return `<div style="position:absolute;inset:0;background:${{th.stageBg}};padding:138px 50px 72px;display:flex;flex-direction:column;justify-content:space-between;">
    <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px;">
      <div>
        <div class="mono" style="font-size:22px;color:${{th.accent}};font-weight:800;">${{esc(ch.num)}} / ${{esc(ch.kicker)}}</div>
        <div style="font-size:48px;font-weight:900;margin-top:6px;">${{esc(item.label || ch.title)}}</div>
      </div>
      <div style="background:${{th.accent}};color:${{th.accentInk}};padding:10px 24px;border-radius:999px;font-size:23px;font-weight:900;flex-shrink:0;">${{esc(item.pill || ch.num)}}</div>
    </div>
    ${{mediaHtml}}
    ${{footHtml}}
  </div>`;
}}

const flashBeats = [D.openerEnd];
for (let i = 0; i < D.chapters.length; i++) {{
  flashBeats.push(D.openerEnd + i * D.chBeats + 2);
  flashBeats.push(D.openerEnd + (i + 1) * D.chBeats);
}}
flashBeats.push(D.finaleStart);

async function seekAsync(t) {{
  const b = t / BEAT;
  const frac = b - Math.floor(b);
  const pulse = Math.exp(-frac * 6.5);

  let fl = 0;
  for (const cb of flashBeats) {{
    if (b >= cb && b < cb + 0.28) fl = Math.max(fl, (1 - (b - cb) / 0.28) * (cb === D.finaleStart ? 0.92 : 0.42));
  }}
  $("flash").style.opacity = fl;

  $("sc-open").style.opacity = 0;
  $("sc-ch").style.opacity = 0;
  $("sc-strobe").style.opacity = 0;
  $("sc-fin").style.opacity = 0;
  $("hud").style.opacity = b < D.finaleStart ? 1 : 0;

  if (b < D.openerEnd) {{
    $("sc-open").style.opacity = 1;
    $("hud-ch").textContent = `▶ PLAY SP · ${{Math.round(D.bpm)}} BPM`;
    $("hud-tag").textContent = D.brand.toUpperCase();
    $("open-logo").style.transform = `scale(${{1 + pulse * 0.08}})`;
  }} else if (b < D.strobeStart) {{
    $("sc-ch").style.opacity = 1;
    const chIdx = Math.min(D.chapters.length - 1, Math.floor((b - D.openerEnd) / D.chBeats));
    const localB = (b - D.openerEnd) - chIdx * D.chBeats;
    const ch = D.chapters[chIdx];
    const th = THEMES[ch.theme] || THEMES.blueprint;
    $("hud-ch").textContent = `CH ${{ch.num}} · ${{ch.title}}`;
    $("hud-tag").textContent = `${{D.brand.toUpperCase()}}`;
    if (localB < 2.0) {{
      const key = `T-${{chIdx}}`;
      if (key !== lastKey) {{ lastKey = key; $("sc-ch").innerHTML = renderChapterTitle(ch, th); }}
      $("sc-ch").style.transform = `scale(${{0.92 + 0.08 * eo(localB / 0.6) + pulse * 0.04}})`;
    }} else {{
      const stageB = localB - 2.0;
      const items = ch.items || [];
      const perItem = 6.0 / Math.max(1, items.length);
      const itIdx = Math.min(items.length - 1, Math.floor(stageB / perItem));
      const item = items[itIdx] || {{}};
      const segNorm = (stageB - itIdx * perItem) / perItem;
      const src = pickMediaSrc(item, segNorm);
      const key = `S-${{chIdx}}-${{itIdx}}`;
      if (key !== lastKey) {{
        lastKey = key;
        $("sc-ch").innerHTML = renderChapterStage(ch, th, item, src);
        const im = $("ch-img");
        if (im && src) {{ try {{ await im.decode(); }} catch (e) {{}} }}
      }} else if (src) {{
        const im = $("ch-img");
        if (im && im.getAttribute("src") !== src) {{
          im.src = src;
          try {{ await im.decode(); }} catch (e) {{}}
        }}
      }}
      $("sc-ch").style.transform = `scale(${{1 + pulse * 0.015}})`;
    }}
  }} else if (b < D.finaleStart) {{
    $("sc-strobe").style.opacity = 1;
    $("hud-ch").textContent = "HYPER STROBE · 0.5 BEAT CUT";
    $("hud-tag").textContent = D.brand.toUpperCase();
    const step = Math.floor((b - D.strobeStart) * 2);
    const st = D.strobe[step % D.strobe.length];
    const src = pickMediaSrc(st, 0.35);
    $("st-label").textContent = st.label || D.brand.toUpperCase();
    if (src) {{
      $("st-bg").style.display = "block";
      $("st-fallback").style.display = "none";
      if (src !== lastStSrc) {{
        lastStSrc = src;
        $("st-bg").src = src;
        try {{ await $("st-bg").decode(); }} catch (e) {{}}
      }}
    }} else {{
      $("st-bg").style.display = "none";
      $("st-fallback").style.display = "block";
    }}
    const sp = Math.exp(-(((b - D.strobeStart) * 2) % 1) * 5);
    $("st-emblem").style.transform = `scale(${{1 + sp * 0.1}})`;
  }} else {{
    $("sc-fin").style.opacity = 1;
    const p = eo((b - D.finaleStart) / 2.2);
    $("fin-wrap").style.opacity = p;
    $("fin-wrap").style.transform = `translateY(${{(1 - p) * 22}}px)`;
  }}
}}
window.__seekAsync = seekAsync;
window.__seek = t => {{ seekAsync(t); }};
window.addEventListener("load", () => seekAsync(0));
</script>
</body>
</html>
"""

    booms = [0.0, opener_end * beat, strobe_start * beat, finale_start * beat]
    snaps = [2.0 * beat]
    whooshes = [opener_end * beat, strobe_start * beat]
    for i in range(n_ch):
        cb = opener_end + i * ch_beats
        booms.append(cb * beat)
        whooshes.append(cb * beat)
        for off in (2, 4, 6):
            snaps.append((cb + off) * beat)
    for k in range(12):
        snaps.append((strobe_start + k * 0.5) * beat)

    audio_meta = {
        "duration": duration,
        "bpm": bpm,
        "bgm_offset": 0.0,
        "bgm_cut_at": finale_start * beat,
        "booms": sorted(set(round(x, 4) for x in booms)),
        "snaps": sorted(set(round(x, 4) for x in snaps)),
        "whooshes": sorted(set(round(x, 4) for x in whooshes)),
        "chimes": [(finale_start * beat, (261.63, 392.0, 523.25), 3.4)],
    }
    return html_str, audio_meta


# ─────────────────────────────────────────────────────────────────────────────
# TEMPLATE 6: kinetic-drop-launch (120 BPM Sneaker/Hardware Drop, Zero Voiceover)
# ─────────────────────────────────────────────────────────────────────────────

def build_kinetic_drop_html(
    spec: dict[str, Any],
    width: int,
    height: int,
    fps: int,
    *,
    font_css: str = "",
    font_loader_html: str = "",
) -> tuple[str, dict[str, Any]]:
    bpm = float(spec.get("bpm", 120.0))
    beat = 60.0 / bpm
    chapters = _normalize_chapters_drop(spec)
    n_ch = len(chapters)

    opener_end = 6.0
    ch_beats = 10.0
    finale_start = opener_end + n_ch * ch_beats
    total_beats = finale_start + 10.0
    duration = round(total_beats * beat, 3)

    finale = spec.get("finale") or {}
    brand = str(spec.get("brand") or finale.get("brand") or "VisActor")
    accent_word = str(spec.get("accentWord") or "SKILLS.")
    logo_image = str(spec.get("logoImage") or finale.get("logoImage") or "").strip()
    logo_char = str(spec.get("logoChar") or "").strip()

    filmstrip = spec.get("filmstrip") or []
    if not filmstrip:
        for ch in chapters:
            it = (ch.get("items") or [{}])[0]
            filmstrip.append({"image": it.get("image", ""), "_frames": it.get("_frames", []), "text": ch["num"]})
        filmstrip.insert(2, {"text": f"{n_ch * 3:02d}", "bg": "#e11d48", "color": "#fff"})
        filmstrip.append({"text": "RUN", "bg": "#fff", "color": "#09090b"})

    slash_hero = spec.get("slashHero") or {}
    if not slash_hero and chapters:
        first_item = (chapters[0].get("items") or [{}])[0]
        slash_hero = {"image": first_item.get("image", ""), "_frames": first_item.get("_frames", [])}

    payload = {
        "bpm": bpm,
        "beat": beat,
        "brand": brand,
        "accentWord": accent_word,
        "logoImage": logo_image,
        "logoChar": logo_char,
        "openerMeta": str(spec.get("openerMeta") or f"0{n_ch} CHAPTERS"),
        "openerSub": str(spec.get("openerSub") or "LIVE INTERACTIVE DEMOS"),
        "filmstrip": filmstrip,
        "slashHero": slash_hero,
        "chapters": chapters,
        "openerEnd": opener_end,
        "chBeats": ch_beats,
        "finaleStart": finale_start,
        "finale": {
            "brandFull": str(finale.get("brand") or f"{brand}/{accent_word.rstrip('.').lower()}"),
            "tagline": str(finale.get("tagline") or "Open-Source Visual & Data Skill Matrix"),
            "ctaCmd": str(finale.get("ctaCmd") or spec.get("installCmd") or "$ npx skills add your-org/skills"),
            "url": str(finale.get("url") or spec.get("repoUrl") or ""),
        },
    }
    title = html_lib.escape(str(spec.get("title") or f"{brand} — Kinetic Drop Launch"))
    payload_json = json.dumps(payload, ensure_ascii=False)

    html_str = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width={width},height={height},initial-scale=1"/>
<title>{title}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden; background: #0a0a0c;
    font-family: var(--font-sans, "Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif);
    color: #fff; -webkit-font-smoothing: antialiased;
  }}
  .display {{ font-family: var(--font-display, "Barlow Condensed", "Smiley Sans", "Noto Sans SC", sans-serif); }}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace); }}
  #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
  .layer {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; pointer-events: none; }}
  .strip-card {{
    width: 240px; height: 170px; border-radius: 18px; overflow: hidden; flex-shrink: 0;
    border: 2px solid rgba(255,255,255,0.16); background: #141418;
    display: flex; align-items: center; justify-content: center; font-size: 48px; font-weight: 900;
  }}
  .strip-card img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .repeat-wall {{
    position: absolute; inset: -40px; display: flex; flex-direction: column;
    justify-content: space-between; overflow: hidden; pointer-events: none;
    font-size: 92px; font-weight: 900; letter-spacing: -0.04em; line-height: 1.05;
    color: rgba(24,24,27,0.12); white-space: nowrap;
  }}
  .red-wall {{
    position: absolute; inset: -20px; display: flex; flex-direction: column;
    justify-content: space-between; overflow: hidden; pointer-events: none;
    font-size: 132px; font-weight: 900; letter-spacing: -0.05em; line-height: 0.92;
    color: rgba(255,255,255,0.13); white-space: nowrap;
  }}
  .browser-chrome {{
    background: #1b1d24; padding: 14px 20px; display: flex; align-items: center; gap: 10px;
    border-bottom: 1.5px solid rgba(255,255,255,0.1);
  }}
  #flash {{
    position: absolute; inset: 0; z-index: 95; background: #ffffff;
    opacity: 0; pointer-events: none;
  }}
</style>
</head>
<body data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
<div id="root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">

  <!-- Opener: Black Filmstrip + 3-Bar Diagonal Slash Mask -->
  <div id="k-open" class="layer" style="background:#09090b;">
    <div style="position:absolute;top:110px;left:56px;right:56px;display:flex;justify-content:space-between;align-items:center;">
      <span id="ko-bpm" class="mono" style="font-size:20px;letter-spacing:0.2em;color:rgba(255,255,255,0.55);"></span>
      <span class="mono" style="font-size:20px;color:#f43f5e;font-weight:800;">● NO VOICEOVER · PURE MOTION</span>
    </div>
    <div id="k0-strip" style="position:absolute;top:245px;left:0;display:flex;gap:22px;padding-left:40px;"></div>
    <div id="k0-slash" style="position:absolute;left:90px;right:90px;top:510px;height:640px;">
      <svg viewBox="0 0 900 640" width="900" height="640">
        <defs>
          <clipPath id="drop-slash-clip">
            <polygon points="90,620 260,620 390,340 220,340"/>
            <polygon points="330,620 500,620 710,180 540,180"/>
            <polygon points="570,620 740,620 890,30 720,30"/>
          </clipPath>
          <linearGradient id="slash-fallback" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#3b82f6"/><stop offset="50%" stop-color="#f43f5e"/><stop offset="100%" stop-color="#f59e0b"/>
          </linearGradient>
        </defs>
        <rect x="0" y="0" width="900" height="640" fill="url(#slash-fallback)" clip-path="url(#drop-slash-clip)"/>
        <image id="k0-clip-img" href="" x="0" y="0" width="900" height="640" preserveAspectRatio="xMidYMid slice" clip-path="url(#drop-slash-clip)"/>
      </svg>
    </div>
    <div style="position:absolute;left:64px;right:64px;bottom:100px;display:flex;justify-content:space-between;align-items:flex-end;">
      <div style="font-size:84px;font-weight:900;letter-spacing:-0.04em;line-height:0.95;"><span id="ko-b1"></span><br/><span id="ko-b2" style="color:#f43f5e;"></span></div>
      <div id="ko-meta" class="mono" style="font-size:22px;color:#94a3b8;text-align:right;line-height:1.4;"></div>
    </div>
  </div>

  <!-- Dynamic Chapter Layer -->
  <div id="k-ch" class="layer"></div>

  <!-- Chalk-White Concentric Crimson Ring Finale -->
  <div id="k-fin" class="layer" style="background:#f5f5f2;color:#111113;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
    <svg id="kf-ring" width="320" height="320" viewBox="0 0 320 320" style="margin-bottom:44px;">
      <circle cx="160" cy="160" r="126" fill="none" stroke="#e11d48" stroke-width="26"/>
      <circle cx="160" cy="160" r="106" fill="none" stroke="#f43f5e" stroke-width="4" opacity="0.5"/>
      <text id="kf-char" x="160" y="196" text-anchor="middle" fill="#111113" font-size="112" font-weight="900"></text>
    </svg>
    <div id="kf-txt" style="padding:0 56px;">
      <div id="kf-brand" style="font-size:84px;font-weight:900;letter-spacing:-0.04em;"></div>
      <div id="kf-tag" style="margin-top:16px;font-size:32px;font-weight:700;color:#475569;"></div>
      <div id="kf-cmd" class="mono" style="margin-top:46px;display:inline-block;background:#111113;color:#ffffff;padding:20px 44px;border-radius:999px;font-size:25px;font-weight:800;"></div>
      <div id="kf-url" class="mono" style="margin-top:22px;font-size:20px;color:#64748b;"></div>
    </div>
  </div>

  <div id="flash"></div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="auto"></audio>
<script>
const D = {payload_json};
const BEAT = D.beat;
const $ = id => document.getElementById(id);
const cl = (v,a,b)=>Math.max(a,Math.min(b,v));
const eo = x=>1-Math.pow(1-cl(x,0,1),3);
const eob = x=>{{const t=cl(x,0,1),c1=1.70158,c3=c1+1;return 1+c3*Math.pow(t-1,3)+c1*Math.pow(t-1,2);}};
const esc = s => String(s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");

$("ko-bpm").textContent = `${{D.brand.toUpperCase()}} DROP · ${{Math.round(D.bpm)}} BPM`;
$("ko-b1").textContent = D.brand.toUpperCase();
$("ko-b2").textContent = D.accentWord.toUpperCase();
$("ko-meta").innerHTML = `${{esc(D.openerMeta)}}<br/>${{esc(D.openerSub)}}`;
if (D.logoImage) {{
  $("kf-ring").outerHTML = `<div id="kf-ring" style="width:220px;height:220px;border-radius:52px;background:#ffffff;padding:24px;margin-bottom:44px;box-shadow:0 24px 64px rgba(15,23,42,0.14);display:flex;align-items:center;justify-content:center;"><img src="${{esc(D.logoImage)}}" style="width:100%;height:100%;object-fit:contain;"/></div>`;
}} else if (D.logoChar) {{
  $("kf-char").textContent = D.logoChar;
}} else {{
  $("kf-ring").style.display = "none";
}}
$("kf-brand").textContent = D.finale.brandFull;
$("kf-tag").textContent = D.finale.tagline;
$("kf-cmd").textContent = D.finale.ctaCmd;
$("kf-url").textContent = D.finale.url;

// Build filmstrip cards
$("k0-strip").innerHTML = D.filmstrip.map(c => {{
  const src = (c._frames && c._frames.length) ? c._frames[Math.min(c._frames.length - 1, Math.floor(c._frames.length * 0.35))] : (c.image || "");
  if (src) return `<div class="strip-card"><img src="${{src}}"/></div>`;
  return `<div class="strip-card" style="background:${{c.bg || '#1e293b'}};color:${{c.color || '#fff'}};">${{esc(c.text || '01')}}</div>`;
}}).join("");

function pickSrc(item, segNorm) {{
  const frames = item._frames || [];
  if (frames.length) return frames[Math.min(frames.length - 1, Math.floor(cl(segNorm, 0, 0.999) * frames.length))];
  return item.image || "";
}}

function renderDropSlam(ch) {{
  const st = ch.style || "cobalt";
  if (st === "wireframe") {{
    return `<div style="position:absolute;inset:0;background:#0b0c10;background-image:radial-gradient(rgba(244,63,94,0.28) 2px,transparent 2px),radial-gradient(rgba(56,189,248,0.22) 1.5px,transparent 1.5px);background-size:26px 26px,44px 44px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 56px;">
      <div class="mono" style="font-size:24px;color:#f43f5e;letter-spacing:0.24em;font-weight:800;">${{esc(ch.kicker)}}</div>
      <div style="font-size:168px;font-weight:900;letter-spacing:0.04em;margin-top:16px;text-shadow:0 0 50px rgba(244,63,94,0.48),6px 0 0 rgba(56,189,248,0.45);">${{esc(ch.num)}}</div>
      <div style="font-size:74px;font-weight:900;color:#e2e8f0;margin-top:8px;">${{esc(ch.title)}}</div>
    </div>`;
  }}
  if (st === "crimson-drop") {{
    const lines = Array.from({{length: 8}}, (_, i) => `<div>${{esc((ch.wallWords || ["DROP"]).join(" ").toUpperCase())}}</div>`).join("");
    return `<div style="position:absolute;inset:0;background:#d9163c;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
      <div class="red-wall">${{lines}}</div>
      <div style="position:relative;z-index:10;padding:0 56px;">
        <div class="mono" style="display:inline-block;font-size:28px;letter-spacing:0.22em;background:#111;color:#fff;padding:10px 26px;border-radius:10px;">${{esc(ch.kicker)}}</div>
        <div style="font-size:138px;font-weight:900;letter-spacing:-0.04em;margin-top:20px;line-height:1.0;">${{esc(ch.title)}}</div>
        ${{ch.subtitle ? `<div style="margin-top:22px;font-size:34px;font-weight:900;color:#ffe4e6;">${{esc(ch.subtitle)}}</div>` : ""}}
      </div>
    </div>`;
  }}
  return `<div style="position:absolute;inset:0;background:linear-gradient(180deg,#1d5fd6 0%,#3b82f6 55%,#93c5fd 100%);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 56px;">
    <div style="font-size:250px;font-weight:900;line-height:0.85;letter-spacing:-0.06em;color:rgba(15,23,42,0.22);">${{esc(ch.num)}}</div>
    <div style="font-size:130px;font-weight:900;letter-spacing:-0.04em;margin-top:-56px;">${{esc(ch.title)}}</div>
    ${{ch.subtitle ? `<div class="mono" style="margin-top:20px;font-size:26px;font-weight:900;background:#0f172a;color:#93c5fd;padding:10px 28px;border-radius:999px;">${{esc(ch.subtitle)}}</div>` : ""}}
  </div>`;
}}

function renderDropStage(ch, item, src) {{
  const st = ch.style || "cobalt";
  const fallbackBox = (accent) => `<div style="height:680px;border-radius:18px;background:linear-gradient(145deg,#181a24,#0d0f15);display:flex;flex-direction:column;align-items:center;justify-content:center;padding:48px;text-align:center;color:#fff;">
    <div class="mono" style="font-size:24px;color:${{accent}};margin-bottom:14px;">${{esc(item.pill || ch.num)}}</div>
    <div style="font-size:62px;font-weight:900;line-height:1.15;">${{esc(item.label || ch.title)}}</div>
    ${{item.sub ? `<div style="margin-top:18px;font-size:26px;color:#cbd5e1;">${{esc(item.sub)}}</div>` : ""}}
  </div>`;

  if (st === "repeat-wall") {{
    const words = ch.wallWords || ["visactor", "editorial", "magazine", "layout"];
    const rows = Array.from({{length: 10}}, (_, r) => `<div>${{Array(5).fill(words[r % words.length]).join(" ")}}</div>`).join("");
    const body = src
      ? `<img id="kd-img" src="${{src}}" style="max-width:100%;max-height:100%;border-radius:24px;box-shadow:0 40px 90px rgba(0,0,0,0.34);display:block;"/>`
      : fallbackBox("#141416");
    return `<div style="position:absolute;inset:0;background:#ebe7e0;color:#141416;">
      <div id="kd-wall" class="repeat-wall">${{rows}}</div>
      <div style="position:absolute;top:76px;left:56px;right:56px;display:flex;justify-content:space-between;align-items:center;z-index:10;">
        <div style="font-size:46px;font-weight:900;letter-spacing:-0.04em;">${{esc(ch.num)}} · ${{esc(ch.title)}}</div>
        <div class="mono" style="font-size:21px;font-weight:800;color:#64748b;">${{esc(ch.subtitle || 'PRINT-GRADE')}}</div>
      </div>
      <div id="kd-frame" style="position:absolute;left:130px;right:130px;top:195px;bottom:175px;z-index:15;display:flex;align-items:center;justify-content:center;">${{body}}</div>
      <div style="position:absolute;left:0;right:0;bottom:76px;display:flex;justify-content:center;z-index:20;">
        <div class="mono" style="background:#111113;color:#ffffff;padding:18px 46px;border-radius:999px;font-size:24px;font-weight:800;box-shadow:0 14px 34px rgba(0,0,0,0.22);">${{esc(item.label || item.pill || ch.title)}}</div>
      </div>
    </div>`;
  }}

  if (st === "wireframe") {{
    const body = src
      ? `<img id="kd-img" src="${{src}}" style="width:100%;height:780px;object-fit:cover;border-radius:16px;display:block;"/>`
      : fallbackBox("#38bdf8");
    return `<div style="position:absolute;inset:0;background:#0b0c10;background-image:radial-gradient(rgba(244,63,94,0.28) 2px,transparent 2px),radial-gradient(rgba(56,189,248,0.22) 1.5px,transparent 1.5px);background-size:26px 26px,44px 44px;padding:84px 52px 68px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div>
          <div class="mono" style="font-size:21px;color:#38bdf8;letter-spacing:0.16em;">${{esc(ch.num)}} / ${{esc(ch.kicker)}}</div>
          <div style="font-size:52px;font-weight:900;margin-top:6px;">${{esc(item.label || ch.title)}}</div>
        </div>
        <div class="mono" style="border:2px solid #f43f5e;color:#f43f5e;padding:10px 20px;border-radius:12px;font-size:22px;font-weight:900;">${{esc(item.pill || 'LIVE 3D')}}</div>
      </div>
      <div style="position:relative;border:2px dashed rgba(56,189,248,0.7);border-radius:26px;padding:18px;background:rgba(15,23,42,0.75);">
        <div class="mono" style="position:absolute;top:-12px;left:30px;background:#0b0c10;padding:0 12px;color:#38bdf8;font-size:18px;font-weight:800;">VIEWPORT {width}×{height} · WIREFRAME LOCK</div>
        ${{body}}
      </div>
      <div class="mono" style="display:flex;justify-content:space-between;font-size:21px;color:#94a3b8;">
        <span>${{esc(ch.subtitle || D.brand)}}</span><span style="color:#38bdf8;">DETERMINISTIC RENDER</span>
      </div>
    </div>`;
  }}

  if (st === "crimson-drop") {{
    const lines = Array.from({{length: 8}}, () => `<div>${{esc((ch.wallWords || ["WEB PREVIEW"]).join(" ").toUpperCase())}}</div>`).join("");
    const isBrowser = !!item.browserBar;
    const card = src
      ? (isBrowser
          ? `<div style="background:#ffffff;border-radius:26px;overflow:hidden;box-shadow:0 40px 90px rgba(0,0,0,0.48);border:4px solid #111113;">
              <div class="browser-chrome">
                <span style="width:14px;height:14px;border-radius:50%;background:#ff5f56;"></span>
                <span style="width:14px;height:14px;border-radius:50%;background:#ffbd2e;"></span>
                <span style="width:14px;height:14px;border-radius:50%;background:#27c93f;"></span>
                <span class="mono" style="margin-left:14px;font-size:18px;color:#cbd5e1;">${{esc(item.urlLabel || "preview.html")}}</span>
              </div>
              <img id="kd-img" src="${{src}}" style="width:100%;height:auto;max-height:740px;object-fit:contain;background:#ffffff;display:block;"/>
            </div>`
          : `<div style="width:710px;margin:0 auto;background:#111113;padding:16px;border-radius:28px;box-shadow:0 40px 90px rgba(0,0,0,0.48);">
              <img id="kd-img" src="${{src}}" style="width:100%;height:840px;object-fit:contain;border-radius:16px;display:block;"/>
            </div>`)
      : fallbackBox("#ffffff");
    const pills = item.featurePills || ["实时翻页 · 多端视图切换", "一键复制文案 · 打包导出"];
    return `<div style="position:absolute;inset:0;background:#d9163c;color:#fff;padding:96px 46px 72px;display:flex;flex-direction:column;justify-content:space-between;">
      <div class="red-wall">${{lines}}</div>
      <div style="position:relative;z-index:10;display:flex;justify-content:space-between;align-items:center;">
        <div style="font-size:50px;font-weight:900;">${{esc(ch.num)}} · ${{esc(ch.title)}}</div>
        <div style="background:#ffffff;color:#d9163c;padding:12px 26px;border-radius:999px;font-size:25px;font-weight:900;">${{esc(item.pill || ch.num)}}</div>
      </div>
      <div style="position:relative;z-index:10;">${{card}}</div>
      <div style="position:relative;z-index:10;display:grid;grid-template-columns:1fr 1fr;gap:16px;">
        <div style="background:rgba(17,17,19,0.85);padding:16px 20px;border-radius:16px;font-size:21px;font-weight:900;text-align:center;">${{esc(pills[0] || '')}}</div>
        <div style="background:rgba(17,17,19,0.85);padding:16px 20px;border-radius:16px;font-size:21px;font-weight:900;text-align:center;">${{esc(pills[1] || '')}}</div>
      </div>
    </div>`;
  }}

  // Default: cobalt athletic drop
  const body = src
    ? `<img id="kd-img" src="${{src}}" style="width:100%;height:690px;object-fit:contain;background:#0d1118;border-radius:18px;display:block;"/>`
    : fallbackBox("#60a5fa");
  return `<div style="position:absolute;inset:0;background:linear-gradient(180deg,#1d5fd6 0%,#3b82f6 55%,#93c5fd 100%);">
    <div style="position:absolute;top:52px;left:56px;right:56px;display:flex;justify-content:space-between;" class="mono">
      <span style="font-size:21px;font-weight:800;letter-spacing:0.18em;">${{esc(ch.kicker)}}</span>
      <span style="font-size:21px;font-weight:800;">${{esc(ch.subtitle || D.brand)}}</span>
    </div>
    <div style="position:absolute;left:56px;top:150px;font-size:168px;font-weight:900;line-height:0.86;letter-spacing:-0.05em;color:rgba(255,255,255,0.92);">${{esc(ch.num)}}</div>
    <div style="position:absolute;right:56px;top:175px;text-align:right;">
      <div style="font-size:52px;font-weight:900;line-height:1.08;">${{esc(ch.title)}}</div>
      <div class="mono" style="margin-top:12px;font-size:22px;color:#0f172a;font-weight:800;">${{esc(item.label || item.pill || 'LIVE')}}</div>
    </div>
    <div id="kd-card" style="position:absolute;left:52px;right:52px;top:415px;background:#0f172a;padding:16px;border-radius:28px;box-shadow:0 44px 100px rgba(15,23,42,0.52);transform:rotate(-1.6deg);">${{body}}</div>
    <div style="position:absolute;left:56px;right:56px;bottom:68px;display:flex;justify-content:space-between;align-items:center;">
      <div style="background:#0f172a;color:#fff;padding:14px 28px;border-radius:999px;font-size:24px;font-weight:900;">● ${{esc(item.pill || 'LIVE RENDER')}}</div>
      <div class="mono" style="font-size:22px;font-weight:900;color:#0f172a;">${{esc(D.brand.toUpperCase())}}</div>
    </div>
  </div>`;
}}

const flashBeats = [D.openerEnd];
for (let i = 0; i < D.chapters.length; i++) {{
  if ((D.chapters[i].style || "cobalt") !== "repeat-wall") flashBeats.push(D.openerEnd + i * D.chBeats + 2);
  flashBeats.push(D.openerEnd + (i + 1) * D.chBeats);
}}

let lastKey = "";
async function seekAsync(t) {{
  const b = t / BEAT;
  const frac = b - Math.floor(b);
  const pulse = Math.exp(-frac * 6.0);

  let fl = 0;
  for (const cb of flashBeats) {{
    if (b >= cb && b < cb + 0.25) fl = Math.max(fl, (1 - (b - cb) / 0.25) * 0.48);
  }}
  $("flash").style.opacity = fl;
  $("k-open").style.opacity = 0;
  $("k-ch").style.opacity = 0;
  $("k-fin").style.opacity = 0;

  if (b < D.openerEnd) {{
    $("k-open").style.opacity = 1;
    $("k0-strip").style.transform = `translateX(${{-b * 145}}px)`;
    const sSrc = pickSrc(D.slashHero, b / D.openerEnd);
    if (sSrc) $("k0-clip-img").setAttribute("href", sSrc);
    $("k0-slash").style.transform = `scale(${{0.94 + 0.06 * eo(b / 1.5) + pulse * 0.025}})`;
  }} else if (b < D.finaleStart) {{
    $("k-ch").style.opacity = 1;
    const chIdx = Math.min(D.chapters.length - 1, Math.floor((b - D.openerEnd) / D.chBeats));
    const localB = (b - D.openerEnd) - chIdx * D.chBeats;
    const ch = D.chapters[chIdx];
    const hasSlam = (ch.style || "cobalt") !== "repeat-wall";
    if (hasSlam && localB < 2.0) {{
      const key = `T-${{chIdx}}`;
      if (key !== lastKey) {{ lastKey = key; $("k-ch").innerHTML = renderDropSlam(ch); }}
      $("k-ch").style.transform = `scale(${{0.86 + 0.14 * eob(localB / 0.7) + pulse * 0.04}})`;
    }} else {{
      const stageB = hasSlam ? (localB - 2.0) : localB;
      const stageLen = hasSlam ? (D.chBeats - 2.0) : D.chBeats;
      const items = ch.items || [];
      const perItem = stageLen / Math.max(1, items.length);
      const itIdx = Math.min(items.length - 1, Math.floor(stageB / perItem));
      const item = items[itIdx] || {{}};
      const segNorm = (stageB - itIdx * perItem) / perItem;
      const src = pickSrc(item, segNorm);
      const key = `S-${{chIdx}}-${{itIdx}}`;
      if (key !== lastKey) {{
        lastKey = key;
        $("k-ch").innerHTML = renderDropStage(ch, item, src);
        const im = $("kd-img");
        if (im && src) {{ try {{ await im.decode(); }} catch (e) {{}} }}
      }} else if (src) {{
        const im = $("kd-img");
        if (im && im.getAttribute("src") !== src) {{
          im.src = src;
          try {{ await im.decode(); }} catch (e) {{}}
        }}
      }}
      const wall = $("kd-wall");
      if (wall) wall.style.transform = `translateX(${{-(stageB * 28)}}px)`;
      const fr = $("kd-frame");
      if (fr) fr.style.transform = `scale(${{0.92 + 0.08 * eob((stageB - itIdx * perItem) / 0.45) + pulse * 0.015}})`;
      $("k-ch").style.transform = `scale(${{1 + pulse * 0.015}})`;
    }}
  }} else {{
    $("k-fin").style.opacity = 1;
    const p = eob((b - D.finaleStart) / 1.4);
    $("kf-ring").style.transform = `scale(${{0.7 + 0.3 * p + pulse * 0.04}})`;
    const tp = eo((b - D.finaleStart - 1.2) / 1.4);
    $("kf-txt").style.opacity = tp;
    $("kf-txt").style.transform = `translateY(${{(1 - tp) * 26}}px)`;
  }}
}}
window.__seekAsync = seekAsync;
window.__seek = t => {{ seekAsync(t); }};
window.addEventListener("load", () => seekAsync(0));
</script>
</body>
</html>
"""

    booms = [0.0, opener_end * beat, finale_start * beat, (finale_start + 4.0) * beat]
    snaps = [2.0 * beat, 4.0 * beat, (finale_start + 2.0) * beat]
    whooshes = [opener_end * beat, finale_start * beat]
    for i in range(n_ch):
        cb = opener_end + i * ch_beats
        booms.append(cb * beat)
        whooshes.append(cb * beat)
        if chapters[i].get("style", "cobalt") != "repeat-wall":
            booms.append((cb + 2.0) * beat)
        for off in (4, 6, 8):
            snaps.append((cb + off) * beat)

    audio_meta = {
        "duration": duration,
        "bpm": bpm,
        "bgm_offset": 4.0,
        "bgm_cut_at": None,
        "booms": sorted(set(round(x, 4) for x in booms)),
        "snaps": sorted(set(round(x, 4) for x in snaps)),
        "whooshes": sorted(set(round(x, 4) for x in whooshes)),
        "chimes": [((finale_start + 4.0) * beat, (293.66, 440.0, 587.33), 2.5)],
    }
    return html_str, audio_meta
