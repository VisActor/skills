#!/usr/bin/env python3
"""Audio-First Beat-Locked Product / Repo Promo Video Compiler (`prepare_video.py`).

Execution order:
1. Analyze reference BGM (default bundled `opus_showcase_bgm.m4a`, or custom `--bgm`, or `procedural`)
   and generate master frame-locked `beat_grid.json`.
2. Derive visual scene, intertitle, rapid climax montage, and sub-element `timeline.json` strictly from `beat_grid.json`.
3. Mix reference BGM (with subtle cross-cut Whoosh/Riser air polish) or procedural soundtrack into `assets/audio.wav`.
4. Compile deterministic HTML5 + GSAP project (`index.html`) locked to exact beat coordinates.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
from beat_grid import generate_beat_grid, synthesize_click_track  # noqa: E402
from synthesize_promo_audio import (  # noqa: E402
    mix_reference_bgm_with_sfx,
    synthesize_promo_track_from_grid,
)

_STUDIO_SCRIPTS = SKILL_ROOT.parents[1] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_seek_js  # noqa: E402

GSAP_SRC = SKILL_ROOT / "assets/lib/gsap.min.js"
DEFAULT_REF_BGM = SKILL_ROOT / "assets/audio/opus_showcase_bgm.m4a"


def _resolve_asset(raw_path: str, spec_dir: Path, out_media_dir: Path, idx: int) -> str:
    if not raw_path:
        return ""
    if raw_path.startswith(("http://", "https://", "data:")):
        return raw_path
    p = Path(raw_path)
    candidates = [p] if p.is_absolute() else [spec_dir / p, SKILL_ROOT / p, SKILL_ROOT.parents[1] / p]
    for cand in candidates:
        if cand.is_file():
            out_media_dir.mkdir(parents=True, exist_ok=True)
            ext = cand.suffix or ".jpg"
            dst_name = f"media-{idx:02d}-{cand.stem[:24]}{ext}"
            dst = out_media_dir / dst_name
            shutil.copy2(cand, dst)
            return f"assets/media/{dst_name}"
    return raw_path


def _copy_all_media(spec: dict, spec_dir: Path, out_dir: Path) -> dict:
    out_media = out_dir / "assets/media"
    if out_media.exists():
        shutil.rmtree(out_media)
    cloned = json.loads(json.dumps(spec))
    cache: dict[str, str] = {}
    seq_cache: dict[str, list[str]] = {}
    counter = 0

    def _get(raw: str) -> str:
        nonlocal counter
        if raw in cache:
            return cache[raw]
        counter += 1
        resolved = _resolve_asset(raw, spec_dir, out_media, counter)
        cache[raw] = resolved
        return resolved

    def _get_seq(raw: str) -> list[str]:
        nonlocal counter
        if raw in seq_cache:
            return seq_cache[raw]
        p = Path(raw)
        candidates = [p] if p.is_absolute() else [spec_dir / p, SKILL_ROOT / p, SKILL_ROOT.parents[1] / p]
        src_dir = next((c for c in candidates if c.is_dir()), None)
        if not src_dir:
            return []
        files = sorted(f for f in src_dir.iterdir() if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        if not files:
            return []
        counter += 1
        dst_sub = out_media / f"seq-{counter:02d}"
        dst_sub.mkdir(parents=True, exist_ok=True)
        rels: list[str] = []
        for fi, fp in enumerate(files):
            nm = f"f_{fi:03d}{fp.suffix.lower()}"
            shutil.copy2(fp, dst_sub / nm)
            rels.append(f"assets/media/seq-{counter:02d}/{nm}")
        seq_cache[raw] = rels
        return rels

    for mod in cloned.get("modules", []):
        st = mod.get("stage", {})
        if st.get("image"):
            st["image"] = _get(st["image"])
        if st.get("framesDir"):
            st["_frames"] = _get_seq(st["framesDir"])
        if st.get("galleryDir"):
            st["_gallery"] = _get_seq(st["galleryDir"])
        elif isinstance(st.get("gallery"), list):
            st["_gallery"] = [_get(x) for x in st["gallery"] if isinstance(x, str)]
        if st.get("imagesDir"):
            st["images"] = _get_seq(st["imagesDir"])
        elif isinstance(st.get("images"), list):
            st["images"] = [_get(x) for x in st["images"] if isinstance(x, str)]
        for item in st.get("items", []):
            if item.get("image"):
                item["image"] = _get(item["image"])
            if item.get("framesDir"):
                item["_frames"] = _get_seq(item["framesDir"])
            if item.get("galleryDir"):
                item["_gallery"] = _get_seq(item["galleryDir"])
            elif isinstance(item.get("gallery"), list):
                item["_gallery"] = [_get(x) for x in item["gallery"] if isinstance(x, str)]
        for poster in st.get("posters", []):
            if poster.get("image"):
                poster["image"] = _get(poster["image"])
            if poster.get("framesDir"):
                poster["_frames"] = _get_seq(poster["framesDir"])
    return cloned


def _resolve_bgm_path(bgm_arg: str, spec: dict, spec_dir: Path) -> Path | None:
    choice = bgm_arg if bgm_arg != "auto" else str(spec.get("bgm", "opus_showcase"))
    if choice in ("none", "procedural"):
        return None
    if choice in ("opus_showcase", "reference", "default"):
        return DEFAULT_REF_BGM if DEFAULT_REF_BGM.is_file() else None
    p = Path(choice)
    for cand in ([p] if p.is_absolute() else [spec_dir / p, SKILL_ROOT / p, SKILL_ROOT.parents[1] / p]):
        if cand.is_file():
            return cand.resolve()
    return DEFAULT_REF_BGM if DEFAULT_REF_BGM.is_file() else None


def _timeline_from_beat_grid(grid: dict) -> dict:
    sec = grid["sections"]
    return {
        "bgmSource": grid["bgmSource"],
        "bpm": grid["bpm"],
        "fps": grid["fps"],
        "beatSec": grid["beatSec"],
        "barSec": grid["barSec"],
        "framesPerBeat": grid["framesPerBeat"],
        "totalBeats": grid["totalBeats"],
        "totalBars": grid["totalBars"],
        "duration": grid["duration"],
        "s1StartBeat": sec["s1StartBeat"],
        "s1EndBeat": sec["s1EndBeat"],
        "s2EndBeat": sec["s2EndBeat"],
        "introEndBeat": sec["introEndBeat"],
        "s1End": sec["s1End"],
        "s2End": sec["s2End"],
        "introEnd": sec["introEnd"],
        "modules": sec["modules"],
        "rapidMontage": sec.get("rapidMontage"),
        "outroStartBeat": sec["outroStartBeat"],
        "outroMidBeat": sec["outroMidBeat"],
        "outroStart": sec["outroStart"],
        "outroMid": sec["outroMid"],
        "typewriterTicks": grid["typewriterTicks"],
    }


def build_html(spec: dict, tl: dict) -> str:
    aspect = str(spec.get("aspect", "3:4")).strip()
    default_w, default_h = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    width = int(spec.get("width", default_w))
    height = int(spec.get("height", default_h))
    fps = int(tl["fps"])
    duration = tl["duration"]
    title = html.escape(spec.get("title", spec.get("outro", {}).get("brandTitle", "Product Promo")))

    payload_json = json.dumps({"spec": spec, "tl": tl}, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width={width},height={height},initial-scale=1"/>
<title>{title}</title>
<style>
  @font-face {{
    font-family: "DisplayCN";
    src: url("assets/fonts/SmileySans-Oblique.woff2") format("woff2");
    font-weight: 100 900;
    font-style: normal;
    font-display: block;
  }}
  @font-face {{
    font-family: "DisplayEN";
    src: url("assets/fonts/Syne-ExtraBold.woff2") format("woff2");
    font-weight: 700 900;
    font-style: normal;
    font-display: block;
  }}
  @font-face {{
    font-family: "TechUI";
    src: url("assets/fonts/SpaceGrotesk-Bold.woff2") format("woff2");
    font-weight: 500 800;
    font-style: normal;
    font-display: block;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: #0b0b0e;
    font-family: "TechUI", "DisplayCN", "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", sans-serif;
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}
  .display-font {{
    font-family: "DisplayCN", "DisplayEN", "PingFang SC", sans-serif;
    letter-spacing: 0.02em;
    text-wrap: balance;
  }}
  .display-en {{
    font-family: "DisplayEN", "TechUI", sans-serif;
  }}
  .tech-grid {{
    background-image:
      linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
    background-size: 48px 48px;
  }}
  #stage-root {{
    position: relative;
    width: {width}px; height: {height}px;
    overflow: hidden;
    background: #0b0b0e;
    transform-origin: center center;
  }}
  .layer {{
    position: absolute; inset: 0;
    width: 100%; height: 100%;
    pointer-events: none;
    display: none;
    transform-origin: center center;
  }}
  .mono {{
    font-family: "TechUI", "JetBrains Mono", "SF Mono", "Menlo", monospace;
  }}
  .serif {{
    font-family: "DisplayCN", "DisplayEN", "PingFang SC", sans-serif;
  }}
  #flash-overlay {{
    position: absolute; inset: 0; pointer-events: none; z-index: 85;
    background: radial-gradient(circle at 50% 50%, rgba(255,255,255,0.22), rgba(224,122,95,0.06) 65%, transparent 100%);
    opacity: 0;
  }}
  #grain {{
    position: absolute; inset: 0; pointer-events: none; z-index: 90;
    opacity: 0.035;
    background-image: radial-gradient(rgba(255,255,255,0.7) 1px, transparent 0);
    background-size: 3px 3px;
  }}
  {SHORTVIDEO_FX_CSS}
  #act1 {{ background: #0c0c0f; color: #f4f4f6; }}
  #code-bg {{
    position: absolute; inset: -40px 40px;
    font-size: 13px; line-height: 1.75;
    color: rgba(124, 185, 148, 0.14);
    white-space: pre;
    letter-spacing: 0.02em;
  }}
  .center-stack {{
    position: absolute; inset: 0;
    display: flex; flex-direction: column;
    align-items: center; justify-content: center;
    text-align: center; padding: 0 72px;
    text-wrap: balance;
  }}
  .cursor-block {{
    display: inline-block;
    width: 15px; height: 34px;
    background: #d97757;
    vertical-align: -5px;
    margin-left: 6px;
    border-radius: 2px;
  }}
  #act1-bridge {{
    background: radial-gradient(circle at 50% 45%, #e6e5e1 0%, #c8c7c2 100%);
    color: #18181b;
  }}
  .glyph {{
    position: absolute;
    font-weight: 600;
    color: rgba(24, 24, 27, 0.18);
  }}
  .intertitle-wrap {{
    position: absolute; inset: 0; overflow: hidden;
  }}
  .it-watermark {{
    position: absolute;
    right: -30px; top: 50%;
    transform: translateY(-50%);
    width: 1150px; height: 380px;
    pointer-events: none;
  }}
  .it-content {{
    position: absolute;
    left: {76 if height > width else 116}px;
    top: {"50%" if height > width else "195px"};
    {"transform: translateY(-50%);" if height > width else ""}
    right: {76 if height > width else 100}px;
  }}
  .it-kicker {{
    font-family: "DisplayCN", "TechUI", sans-serif;
    font-size: {56 if height > width else 46}px; font-weight: 700; letter-spacing: 0.03em;
    margin-bottom: 18px;
  }}
  .it-headline {{
    font-family: "DisplayCN", "DisplayEN", sans-serif;
    font-size: {122 if height > width else 104}px; font-weight: 900; letter-spacing: 0.02em;
    line-height: 1.08; display: inline-block; position: relative;
  }}
  .it-underline {{
    height: 10px; border-radius: 5px; margin-top: 14px;
    transform-origin: left center;
  }}
  .it-counter {{
    position: absolute; right: 56px; bottom: 38px;
    font-size: 13px; letter-spacing: 0.2em; opacity: 0.58;
  }}
  .stg-badge {{
    display: inline-block;
    padding: 5px 12px; border-radius: 4px;
    font-size: 12px; font-weight: 700; letter-spacing: 0.08em;
  }}
</style>
</head>
<body data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration}">
<div id="stage-root">
  <!-- ACT I: Shot 1 & Shot 2 -->
  <div id="act1" class="layer">
    <div id="code-bg" class="mono"></div>
    <div class="center-stack">
      <div id="a1-top" class="mono" style="font-size:28px;color:#94a3b8;margin-bottom:24px;font-weight:700;letter-spacing:0.04em;"></div>
      <div id="a1-main" class="display-font" style="font-size:56px;font-weight:900;letter-spacing:0.02em;color:#f7f7f8;line-height:1.35;">
        <div id="a1-typed"></div>
        <div style="margin-top:8px;"><span id="a1-accent" style="color:#e07a5f;"></span><span id="a1-cursor" class="cursor-block"></span></div>
      </div>
    </div>
  </div>

  <!-- ACT I: Shot 3 Bridge -->
  <div id="act1-bridge" class="layer">
    <div id="glyph-field" style="position:absolute;inset:0;"></div>
    <div class="center-stack">
      <div id="bridge-text" class="display-font" style="font-size:58px;font-weight:900;letter-spacing:0.02em;color:#18181b;line-height:1.35;"></div>
    </div>
  </div>

  <!-- ACT II: Dynamic Intertitle -->
  <div id="act2-intertitle" class="layer">
    <div id="it-bg" class="intertitle-wrap">
      <svg class="it-watermark" viewBox="0 0 1150 380">
        <text id="it-wm-text" x="1120" y="275" text-anchor="end" font-size="235" font-weight="900" fill="none" stroke-width="2.5"></text>
      </svg>
      <div class="it-content">
        <div id="it-kicker" class="it-kicker"></div>
        <div>
          <div id="it-headline" class="it-headline"></div>
          <div id="it-underline" class="it-underline"></div>
        </div>
      </div>
      <div id="it-counter" class="it-counter mono"></div>
    </div>
  </div>

  <!-- ACT II: Live Capability Stage Container -->
  <div id="act2-stage" class="layer"></div>

  <!-- ACT III: Golden Bokeh Finale -->
  <div id="act3-outro" class="layer" style="background:#100c09;color:#f7f3ee;">
    <canvas id="bokeh-canvas" width="{width}" height="{height}" style="position:absolute;inset:0;"></canvas>
    <div id="outro-s1" class="center-stack">
      <div id="out-sum-top" class="display-font" style="font-size:38px;color:#d6cec4;margin-bottom:16px;font-weight:700;"></div>
      <div id="out-sum-bot" class="display-font" style="font-size:54px;font-weight:900;letter-spacing:0.02em;"></div>
    </div>
    <div id="outro-s2" class="center-stack">
      <div id="out-brand" class="display-en" style="font-size:74px;font-weight:900;letter-spacing:-0.025em;color:#fbf8f3;margin-bottom:18px;white-space:nowrap;text-shadow:0 10px 42px rgba(224,122,95,0.42);"></div>
      <div id="out-spec" class="mono" style="font-size:15px;color:#b8ada1;letter-spacing:0.12em;margin-bottom:28px;"></div>
      <div id="out-cta" style="font-size:26px;font-weight:700;color:#e07a5f;margin-bottom:22px;"></div>
      <div id="out-badge" class="mono" style="padding:10px 24px;border-radius:999px;background:rgba(255,248,240,0.07);border:1px solid rgba(224,122,95,0.42);font-size:15px;color:#f5ede4;letter-spacing:0.06em;"></div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，持续关注更新", compact=True)}
    </div>
  </div>

  <div id="flash-overlay"></div>
  <div id="grain"></div>
</div>

<audio id="master-audio" src="assets/audio.wav" preload="auto"></audio>
<script src="assets/lib/gsap.min.js"></script>
<script>
const PAYLOAD = {payload_json};
const SPEC = PAYLOAD.spec;
const TL = PAYLOAD.tl;
const BEAT_SEC = TL.beatSec;
const W = {width}, H = {height}, IS_PORTRAIT = H > W;

const elFlash = document.getElementById("flash-overlay");
const elAct1 = document.getElementById("act1");
const elCodeBg = document.getElementById("code-bg");
const elA1Top = document.getElementById("a1-top");
const elA1Typed = document.getElementById("a1-typed");
const elA1Accent = document.getElementById("a1-accent");
const elA1Cursor = document.getElementById("a1-cursor");

const elBridge = document.getElementById("act1-bridge");
const elGlyphField = document.getElementById("glyph-field");
const elBridgeText = document.getElementById("bridge-text");

const elIt = document.getElementById("act2-intertitle");
const elItBg = document.getElementById("it-bg");
const elItWm = document.getElementById("it-wm-text");
const elItKicker = document.getElementById("it-kicker");
const elItHeadline = document.getElementById("it-headline");
const elItUnderline = document.getElementById("it-underline");
const elItCounter = document.getElementById("it-counter");

const elStage = document.getElementById("act2-stage");
const elOutro = document.getElementById("act3-outro");
const elOutroS1 = document.getElementById("outro-s1");
const elOutroS2 = document.getElementById("outro-s2");
const bokehCanvas = document.getElementById("bokeh-canvas");
const bctx = bokehCanvas.getContext("2d");

const matrixLines = SPEC.intro.codeMatrix || [
  "packages/core  ->  packages/runtime  ->  packages/renderer",
  "export const pipeline = {{ deterministic: true, fps: 30, generativeModels: 0 }};",
  "modules/charts  ·  modules/infographics  ·  modules/slides  ·  modules/video",
  "npx render-studio build --spec ./launch.json --out ./dist",
];
let fullMatrix = "";
for (let r = 0; r < 18; r++) {{
  fullMatrix += matrixLines[r % matrixLines.length] + "    " + matrixLines[(r + 2) % matrixLines.length] + "\\n";
}}
elCodeBg.textContent = fullMatrix;

const GLYPHS = SPEC.intro.glyphs || ["{{ }}", "<svg>", "Canvas2D", "WebGL", "GSAP", "30fps", "9:16", "16:9", "spec.json", "SKILL.md", "TypeScript", "Python", "CLI", "SDK", "MIT"];
const glyphNodes = GLYPHS.map((g, i) => {{
  const d = document.createElement("div");
  d.className = "glyph mono";
  d.textContent = g;
  const angle = (i / GLYPHS.length) * Math.PI * 2 + 0.3;
  const rad = 250 + (i % 3) * 115;
  d.dataset.ax = Math.cos(angle) * rad;
  d.dataset.ay = Math.sin(angle) * (rad * 0.56);
  d.style.fontSize = (15 + (i % 3) * 5) + "px";
  elGlyphField.appendChild(d);
  return d;
}});

const BOKEH = [];
for (let i = 0; i < 58; i++) {{
  const s = Math.sin(i * 12.9898) * 43758.5453;
  const frac = s - Math.floor(s);
  const s2 = Math.sin((i + 17) * 78.233) * 19341.123;
  const frac2 = s2 - Math.floor(s2);
  BOKEH.push({{
    x: frac * W,
    y: frac2 * H,
    r: 14 + (i % 7) * 13,
    vx: -12 + (i % 5) * 6,
    vy: -18 - (i % 4) * 7,
    alpha: 0.05 + (i % 6) * 0.028,
    hue: i % 3 === 0 ? "228, 135, 92" : (i % 3 === 1 ? "242, 184, 114" : "196, 108, 74"),
  }});
}}

function clamp01(v) {{ return Math.max(0, Math.min(1, v)); }}
function easeOutCubic(x) {{ return 1 - Math.pow(1 - clamp01(x), 3); }}
function easeInQuad(x) {{ const c = clamp01(x); return c * c; }}
function easeOutBack(x) {{
  x = clamp01(x);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
}}

function easeOutExpo(x) {{ x = clamp01(x); return x === 1 ? 1 : 1 - Math.pow(2, -10 * x); }}

function applyTransitionCamera(layerEl, beatInShot, totalShotBeats, riserBeats) {{
  const hitSettle = (1 - easeOutExpo(beatInShot / 0.55)) * 0.075;
  const riserStart = Math.max(0.5, totalShotBeats - riserBeats);
  const riserPush = beatInShot > riserStart ? easeInQuad((beatInShot - riserStart) / riserBeats) * 0.055 : 0;
  const whooshSlideY = (1 - easeOutExpo(beatInShot / 0.45)) * 34;
  const scale = 1.0 + hitSettle + riserPush;
  layerEl.style.transform = `scale(${{scale.toFixed(4)}}) translateY(${{whooshSlideY.toFixed(1)}}px)`;
  elFlash.style.opacity = String(((1 - clamp01(beatInShot / 0.32)) * 0.58).toFixed(3));
}}

const IT_THEMES = {{
  dark:     {{ bg: "#0d0f14", kicker: "#94a3b8", text: "#f8fafc", stroke: "rgba(255,255,255,0.08)" }},
  paper:    {{ bg: "#efede6", kicker: "#3f3f46", text: "#141417", stroke: "rgba(20,20,23,0.08)" }},
  crimson:  {{ bg: "#d44d32", kicker: "#18181b", text: "#ffffff", stroke: "rgba(24,24,27,0.13)" }},
  violet:   {{ bg: "#131022", kicker: "#c4b5fd", text: "#f5f3ff", stroke: "rgba(196,181,253,0.09)" }},
  sage:     {{ bg: "#eaeee8", kicker: "#2f3e34", text: "#131c16", stroke: "rgba(19,28,22,0.08)" }},
  obsidian: {{ bg: "#09090b", kicker: "#a1a1aa", text: "#fafafa", stroke: "rgba(255,255,255,0.08)" }},
}};

function hideAll() {{
  elAct1.style.display = "none";
  elBridge.style.display = "none";
  elIt.style.display = "none";
  elStage.style.display = "none";
  elOutro.style.display = "none";
  elFlash.style.opacity = "0";
}}

function renderIntertitleCard(it, counterLabel, beatInIt, totalItBeats) {{
  elIt.style.display = "block";
  applyTransitionCamera(elIt, beatInIt, totalItBeats, totalItBeats * 0.5);
  const th = IT_THEMES[it.theme || "dark"] || IT_THEMES.dark;
  elItBg.style.background = th.bg;
  elItKicker.style.color = th.kicker;
  elItKicker.textContent = it.kicker || "";
  elItKicker.style.transform = `translateY(${{(1 - easeOutCubic(beatInIt / 0.55)) * 22}}px)`;
  elItKicker.style.opacity = String(clamp01(beatInIt * 3.0));

  const hl = it.headline || "";
  const hi = it.highlight || "";
  if (hi && hl.includes(hi)) {{
    elItHeadline.innerHTML = hl.replace(hi, `<span style="color:${{it.accentColor || '#e07a5f'}};">${{hi}}</span>`);
  }} else {{
    elItHeadline.textContent = hl;
  }}
  elItHeadline.style.color = th.text;
  const hp = easeOutBack(beatInIt / 0.72);
  elItHeadline.style.transform = `translateY(${{(1 - hp) * 32}}px) scale(${{0.94 + 0.06 * hp}})`;
  elItHeadline.style.opacity = String(clamp01(beatInIt * 3.5));

  // Underline whips across DEAD ON THE +0.5*totalItBeats SNARE HIT (e.g. +1.0 beat = +0.500s @ 120 BPM!)
  const snareBeat = totalItBeats * 0.5;
  elItUnderline.style.background = it.accentColor || "#3b82f6";
  elItUnderline.style.width = "320px";
  elItUnderline.style.transform = `scaleX(${{easeOutCubic((beatInIt - snareBeat + 0.1) / 0.55)}})`;

  elItWm.textContent = it.watermark || "";
  elItWm.setAttribute("stroke", th.stroke);
  elItWm.style.transform = `translateX(${{(0.5 - beatInIt / totalItBeats) * 44}}px)`;

  elItCounter.style.color = th.kicker;
  elItCounter.textContent = counterLabel;
}}

function renderRapidFlashCard(card, idx, total, beatFrac) {{
  const pop = 0.92 + 0.08 * easeOutBack(beatFrac / 0.42);
  elStage.style.display = "block";
  elStage.style.transform = "none";
  elFlash.style.opacity = String(((1 - clamp01(beatFrac / 0.25)) * 0.45).toFixed(3));
  elStage.innerHTML = `
    <div style="position:absolute;inset:0;background:${{card.bg || '#0d1117'}};color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:48px;">
      <div class="mono" style="position:absolute;top:36px;right:52px;font-size:14px;color:rgba(255,255,255,0.55);letter-spacing:0.16em;">RAPID FLASH 0${{idx + 1}} / 0${{total}}</div>
      <div style="transform:scale(${{pop.toFixed(4)}});">
        <span class="mono" style="display:inline-block;padding:6px 16px;border-radius:999px;background:${{card.accent || '#e07a5f'}};color:#09090b;font-size:13px;font-weight:900;letter-spacing:0.08em;margin-bottom:18px;">${{card.pkg || 'SKILL'}}</span>
        <div class="display-font" style="font-size:96px;font-weight:900;letter-spacing:0.02em;line-height:1.08;margin-bottom:14px;">${{card.title}}</div>
        <div style="font-size:24px;color:rgba(255,255,255,0.78);font-weight:600;">${{card.sub || ''}}</div>
      </div>
    </div>`;
}}

let _stageCacheKey = "";
let _lastImgSrc = "";
let _needsImgDecode = false;

function renderStage(mod, modIdx, beatInStage, totalStageBeats) {{
  const st = mod.stage;
  const kind = st.stageType;
  const beatPulse = Math.exp(-((beatInStage % 1.0) * 5.0));
  const norm = clamp01(beatInStage / Math.max(1, totalStageBeats));

  if (kind === "waterfall") {{
    const imgs = st.images || [];
    const dark = st.dark === true;
    const bg = st.bg || (dark ? "#0d0e12" : "#f4f0e8");
    const ink = dark ? "#f8fafc" : "#18181b";
    const accent = st.accent || "#b45309";
    const cKey = `wf-${{modIdx}}`;
    const minimal = st.minimal !== false && !st.sub && !(st.pills && st.pills.length);
    const skillName = st.skillName || "";
    const skillEffect = st.skillEffect || st.title || "多场景杂志风画报瀑布流";
    if (_stageCacheKey !== cKey) {{
      _stageCacheKey = cKey;
      const cols = [[], [], []];
      imgs.forEach((src, i) => cols[i % 3].push(src));
      const buildCol = (arr, ci) => {{
        const list = arr.length ? arr.concat(arr.slice(0, Math.min(3, arr.length))) : [];
        return `<div id="wf-col-${{ci}}" style="display:flex;flex-direction:column;gap:16px;will-change:transform;">` +
          list.map(s => `<div style="border-radius:16px;overflow:hidden;background:#fff;box-shadow:0 14px 32px rgba(24,20,14,0.16);border:1.5px solid rgba(24,24,27,0.08);"><img src="${{s}}" decoding="sync" loading="eager" style="width:100%;aspect-ratio:3/4;object-fit:cover;display:block;"/></div>`).join("") +
          `</div>`;
      }};
      const titleHtml = skillName
        ? `<h2 class="display-font" style="font-size:${{IS_PORTRAIT ? 60 : 40}}px;font-weight:900;margin-top:8px;line-height:1.1;"><span style="color:${{accent}};">${{skillName}}</span><span style="opacity:0.35;margin:0 12px;">·</span><span>${{skillEffect}}</span></h2>`
        : `<h2 class="display-font" style="font-size:${{IS_PORTRAIT ? 60 : 40}}px;font-weight:900;margin-top:8px;line-height:1.1;">${{skillEffect}}</h2>`;
      elStage.innerHTML = `
        <div style="position:absolute;inset:0;background:${{bg}};color:${{ink}};padding:${{IS_PORTRAIT ? '66px 32px 40px' : '28px 48px'}};display:flex;flex-direction:column;gap:22px;overflow:hidden;">
          <div style="position:relative;z-index:12;padding:0 8px;">
            <div style="display:flex;align-items:center;gap:12px;">
              <span class="stg-badge display-en" style="background:${{accent}};color:#fff;font-size:14px;padding:6px 14px;border-radius:6px;">${{st.badge || 'EDITORIAL WATERFALL'}}</span>
              <div style="flex:1;height:2px;background:linear-gradient(90deg,${{accent}},transparent);opacity:0.45;"></div>
            </div>
            ${{titleHtml}}
          </div>
          <div id="wf-wrap" style="position:relative;flex:1;overflow:hidden;border-radius:24px;box-shadow:0 24px 60px rgba(24,20,14,0.14);">
            <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:16px;padding:8px 4px;">
              ${{buildCol(cols[0], 0)}}
              ${{buildCol(cols[1], 1)}}
              ${{buildCol(cols[2], 2)}}
            </div>
            <div style="position:absolute;left:0;right:0;top:0;height:56px;background:linear-gradient(180deg,${{bg}},transparent);pointer-events:none;z-index:6;"></div>
            <div style="position:absolute;left:0;right:0;bottom:0;height:76px;background:linear-gradient(0deg,${{bg}},transparent);pointer-events:none;z-index:6;"></div>
          </div>
        </div>`;
      _needsImgDecode = true;
    }}
    const wfIn = easeOutExpo(beatInStage / 0.65);
    const wrap = document.getElementById("wf-wrap");
    if (wrap) {{
      wrap.style.transform = `scale(${{(0.93 + 0.07 * wfIn).toFixed(4)}}) translateY(${{((1 - wfIn) * 44).toFixed(1)}}px)`;
    }}
    const travel = IS_PORTRAIT ? 1040 : 480;
    const c0 = document.getElementById("wf-col-0");
    const c1 = document.getElementById("wf-col-1");
    const c2 = document.getElementById("wf-col-2");
    if (c0) c0.style.transform = `translateY(${{(-norm * travel).toFixed(1)}}px)`;
    if (c1) c1.style.transform = `translateY(${{(-travel * 0.65 + norm * travel * 0.58).toFixed(1)}}px)`;
    if (c2) c2.style.transform = `translateY(${{(-norm * travel * 1.18 - 40).toFixed(1)}}px)`;
    return;
  }}

  if (kind === "live-media") {{
    const items = st.items || [st];
    const perItem = totalStageBeats / Math.max(1, items.length);
    const itIdx = Math.min(items.length - 1, Math.floor(Math.max(0, beatInStage) / perItem));
    const segLocalBeats = Math.max(0, beatInStage - itIdx * perItem);
    const segNorm = clamp01(segLocalBeats / perItem);
    const cur = items[itIdx] || {{}};
    const frames = cur._frames || [];
    const src = frames.length ? frames[Math.min(frames.length - 1, Math.floor(segNorm * frames.length))] : (cur.image || "");
    const cKey = `lm-${{modIdx}}-${{itIdx}}`;
    const accent = cur.accent || st.accent || "#38bdf8";

    // Distinct per-skill entry transition (0..0.62 beats = ~0.31s crisp kinetic reveal!)
    const trP = easeOutExpo(segLocalBeats / 0.62);
    const trBack = easeOutBack(segLocalBeats / 0.68);
    const trKind = (modIdx * 3 + itIdx) % 4;

    // Trigger kinetic flash on EVERY internal skill switch too!
    if (itIdx > 0 && segLocalBeats < 0.30) {{
      elFlash.style.opacity = String(((1 - clamp01(segLocalBeats / 0.30)) * 0.52).toFixed(3));
    }}

    if (_stageCacheKey !== cKey) {{
      _stageCacheKey = cKey;
      const gallery = cur._gallery || [];
      const isGallery = gallery.length > 0;
      const galStyle = cur.galleryStyle || st.galleryStyle || "concave-ribbon";
      const dark = isGallery
        ? (cur.dark !== undefined ? cur.dark : (galStyle === "depth-flythrough"))
        : (cur.dark !== undefined ? cur.dark : st.dark !== false);
      const bg = cur.bg || st.bg || (dark
        ? `radial-gradient(circle at 50% 48%, ${{accent}}2b 0%, #101524 46%, #07090f 100%)`
        : "#f4f4f0");
      const ink = dark ? "#f8fafc" : "#141418";
      const isBrowser = !!cur.browserBar || !!st.browserBar;
      const isPortraitCard = !!cur.portrait || !!st.portrait;
      const wmText = cur.watermark || st.watermark || mod.intertitle?.watermark || "SHOWCASE";
      const skillName = cur.skillName || st.skillName || "";
      const skillEffect = cur.skillEffect || cur.title || st.title || "";

      let mediaBlock = "";
      if (isGallery && galStyle === "depth-flythrough") {{
        // 3D Z-Axis Depth Fly-Through Gallery: 8 hero plates emerging from deep Z into foreground spotlight!
        const picks = gallery.slice(0, Math.min(8, gallery.length));
        const cw = IS_PORTRAIT ? 620 : 470;
        const ch = IS_PORTRAIT ? 392 : 298;
        const cardsHtml = picks.map((imgSrc, pi) =>
          `<div class="fly-card" data-i="${{pi}}" data-n="${{picks.length}}" style="position:absolute;left:50%;top:50%;width:${{cw}}px;height:${{ch}}px;margin-left:${{-cw/2}}px;margin-top:${{-ch/2}}px;border-radius:18px;overflow:hidden;background:#ffffff;border:1.5px solid ${{accent}}66;box-shadow:0 38px 96px rgba(0,0,0,0.75), 0 0 46px ${{accent}}36;will-change:transform,opacity;"><img src="${{imgSrc}}" decoding="sync" loading="eager" style="width:100%;height:100%;object-fit:cover;display:block;"/></div>`
        ).join("");
        mediaBlock = `
          <div id="lm-box" style="position:relative;margin:0 -32px;height:${{IS_PORTRAIT ? 1020 : 520}}px;overflow:hidden;perspective:1350px;transform-style:preserve-3d;">
            <div id="fly-field" style="position:absolute;inset:0;transform-style:preserve-3d;">
              ${{cardsHtml}}
            </div>
          </div>`;
      }} else if (isGallery) {{
        // Refined Lieflat-inspired 3-Track Airy Concave Cylindrical Ribbon (fewer, much larger, zero-overlap cards!)
        const nRows = 3;
        const perRow = 5;
        let cardsHtml = "";
        for (let r = 0; r < nRows; r++) {{
          for (let j = 0; j < perRow; j++) {{
            const imgSrc = gallery[(r * perRow + j) % gallery.length];
            const cw = IS_PORTRAIT ? 342 : 276;
            const ch = IS_PORTRAIT ? 216 : 174;
            cardsHtml += `<div class="rib-card" data-r="${{r - 1}}" data-j="${{j}}" data-n="${{perRow}}" style="position:absolute;left:0;top:0;width:${{cw}}px;height:${{ch}}px;margin-left:${{-cw/2}}px;margin-top:${{-ch/2}}px;border-radius:14px;overflow:hidden;background:#ffffff;border:1px solid ${{dark ? 'rgba(255,255,255,0.12)' : 'rgba(20,24,32,0.09)'}};box-shadow:${{dark ? '0 22px 54px rgba(0,0,0,0.58)' : '0 20px 46px -14px rgba(24,30,42,0.22)'}};will-change:transform;"><img src="${{imgSrc}}" decoding="sync" loading="eager" style="width:100%;height:100%;object-fit:cover;display:block;"/></div>`;
          }}
        }}
        const maskBg = dark ? "#07090f" : bg;
        mediaBlock = `
          <div id="lm-box" style="position:relative;margin:0 -32px;height:${{IS_PORTRAIT ? 1020 : 520}}px;overflow:hidden;">
            <div id="rib-field" style="position:absolute;inset:0;">
              ${{cardsHtml}}
            </div>
            <div style="position:absolute;left:0;right:0;top:0;height:36px;background:linear-gradient(180deg,${{maskBg}},transparent);pointer-events:none;z-index:200;"></div>
            <div style="position:absolute;left:0;right:0;bottom:0;height:36px;background:linear-gradient(0deg,${{maskBg}},transparent);pointer-events:none;z-index:200;"></div>
          </div>`;
      }} else if (isBrowser) {{
        mediaBlock = `
          <div id="lm-box" style="position:relative;border-radius:22px;overflow:hidden;background:#ffffff;box-shadow:0 40px 100px rgba(0,0,0,0.68);">
            <div style="background:#151821;padding:13px 22px;display:flex;align-items:center;gap:10px;border-bottom:1px solid rgba(255,255,255,0.08);">
              <span style="width:13px;height:13px;border-radius:50%;background:#ff5f56;"></span>
              <span style="width:13px;height:13px;border-radius:50%;background:#ffbd2e;"></span>
              <span style="width:13px;height:13px;border-radius:50%;background:#27c93f;"></span>
              <span class="mono" style="margin-left:12px;font-size:17px;color:#94a3b8;">${{cur.urlLabel || st.urlLabel || 'preview.html · Interactive Web Preview'}}</span>
            </div>
            <img id="lm-img" class="lm-img" src="${{src}}" style="width:100%;height:auto;max-height:${{IS_PORTRAIT ? 860 : 470}}px;object-fit:contain;background:#ffffff;display:block;"/>
            <div id="lm-sweep" style="position:absolute;inset:0;background:linear-gradient(115deg,transparent 30%,rgba(255,255,255,0.38) 50%,transparent 70%);pointer-events:none;opacity:0;"></div>
          </div>`;
      }} else if (isPortraitCard) {{
        mediaBlock = `
          <div id="lm-box" style="position:relative;width:${{IS_PORTRAIT ? 770 : 410}}px;margin:0 auto;border-radius:24px;overflow:hidden;box-shadow:0 44px 110px rgba(0,0,0,0.72), 0 0 70px ${{accent}}2e;">
            <img id="lm-img" class="lm-img" src="${{src}}" style="width:100%;height:auto;max-height:${{IS_PORTRAIT ? 1020 : 510}}px;object-fit:contain;display:block;"/>
            <div id="lm-sweep" style="position:absolute;inset:0;background:linear-gradient(115deg,transparent 30%,rgba(255,255,255,0.34) 50%,transparent 70%);pointer-events:none;opacity:0;"></div>
          </div>`;
      }} else {{
        mediaBlock = `
          <div id="lm-box" style="position:relative;border-radius:24px;overflow:hidden;box-shadow:0 44px 110px rgba(0,0,0,0.72), 0 0 70px ${{accent}}28;">
            <img id="lm-img" class="lm-img" src="${{src}}" style="width:100%;height:auto;max-height:${{IS_PORTRAIT ? 920 : 500}}px;object-fit:contain;display:block;"/>
            <div id="lm-sweep" style="position:absolute;inset:0;background:linear-gradient(115deg,transparent 30%,rgba(255,255,255,0.34) 50%,transparent 70%);pointer-events:none;opacity:0;"></div>
          </div>`;
      }}

      const titleHtml = skillName
        ? `<h2 id="lm-title" class="display-font" style="font-size:${{IS_PORTRAIT ? 60 : 38}}px;font-weight:900;margin-top:14px;line-height:1.12;text-shadow:${{dark ? '0 8px 32px rgba(0,0,0,0.55)' : 'none'}};"><span style="color:${{accent}};">${{skillName}}</span><span style="color:${{dark ? 'rgba(255,255,255,0.35)' : 'rgba(20,20,24,0.28)'}};margin:0 12px;">·</span><span style="color:${{ink}};">${{skillEffect}}</span></h2>`
        : `<h2 id="lm-title" class="display-font" style="font-size:${{IS_PORTRAIT ? 58 : 38}}px;font-weight:900;margin-top:14px;line-height:1.12;text-shadow:${{dark ? '0 8px 32px rgba(0,0,0,0.55)' : 'none'}};">${{skillEffect}}</h2>`;

      // Minimalist kinetic beat EQ bars + glowing chapter progress line at bottom (fills visual balance cleanly with zero text clutter!)
      const eqBars = Array.from({{length: 28}}, (_, bi) =>
        `<div class="eq-b" data-i="${{bi}}" style="width:5px;height:14px;border-radius:99px;background:${{accent}};opacity:0.75;transform-origin:bottom center;"></div>`
      ).join("");

      const totalMods = (SPEC.modules || []).length || 8;
      const segDots = Array.from({{length: totalMods}}, (_, di) =>
        `<div style="flex:1;height:4px;border-radius:99px;background:${{di <= modIdx ? accent : (dark ? 'rgba(255,255,255,0.14)' : 'rgba(20,20,24,0.12)')}};opacity:${{di === modIdx ? 1 : (di < modIdx ? 0.55 : 0.45)}};box-shadow:${{di === modIdx ? `0 0 12px ${{accent}}` : 'none'}};"></div>`
      ).join("");

      const gridColor = dark ? "rgba(255,255,255,0.03)" : "rgba(20,24,32,0.035)";
      const bgStyle = dark
        ? `background-color:#07090f;background-image:${{bg}}, linear-gradient(${{gridColor}} 1px, transparent 1px), linear-gradient(90deg, ${{gridColor}} 1px, transparent 1px);background-size:100% 100%, 48px 48px, 48px 48px;`
        : `background-color:${{bg}};background-image:radial-gradient(rgba(140,145,135,0.24) 1px, transparent 1px);background-size:12px 12px;`;

      elStage.innerHTML = `
        <div style="position:absolute;inset:0;${{bgStyle}}color:${{ink}};padding:${{IS_PORTRAIT ? '66px 32px 40px' : '32px 56px'}};display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;">
          ${{isGallery ? '' : `<div id="lm-wm" class="display-en" style="position:absolute;left:-20px;bottom:78px;font-size:${{IS_PORTRAIT ? 210 : 150}}px;font-weight:900;color:transparent;-webkit-text-stroke:2px ${{accent}}26;line-height:0.9;white-space:nowrap;pointer-events:none;letter-spacing:-0.02em;z-index:1;">${{wmText}}</div>`}}
          ${{dark ? `<div style="position:absolute;width:620px;height:620px;border-radius:50%;background:radial-gradient(circle,${{accent}}2e 0%,transparent 70%);left:50%;top:52%;transform:translate(-50%,-50%);filter:blur(28px);pointer-events:none;z-index:1;"></div>` : ''}}

          <div id="lm-head" style="position:relative;z-index:8;padding:0 10px;">
            <div style="display:flex;align-items:center;gap:14px;">
              <span class="stg-badge display-en" style="background:${{accent}};color:${{dark ? '#07090f' : '#ffffff'}};font-size:14px;font-weight:900;padding:6px 14px;border-radius:6px;letter-spacing:0.1em;">${{st.badge || 'CAPABILITY'}}</span>
              <div id="lm-rule" style="flex:1;height:2px;background:linear-gradient(90deg,${{accent}},transparent);transform-origin:left center;"></div>
            </div>
            ${{titleHtml}}
          </div>

          <div style="position:relative;z-index:6;flex:1;display:flex;flex-direction:column;justify-content:center;padding:${{isGallery ? '0' : '12px 0'}};">
            ${{mediaBlock}}
          </div>

          <div style="position:relative;z-index:8;display:flex;flex-direction:column;gap:14px;padding:0 10px;">
            <div style="display:flex;align-items:flex-end;justify-content:center;gap:10px;height:28px;">
              ${{eqBars}}
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
              ${{segDots}}
            </div>
          </div>
        </div>`;
      _lastImgSrc = src;
      _needsImgDecode = true;
    }} else if (src && src !== _lastImgSrc) {{
      const im = document.getElementById("lm-img");
      if (im) {{
        im.src = src;
        _lastImgSrc = src;
        _needsImgDecode = true;
      }}
    }}

    // Animate kinetic entry transition + 120 BPM breathing on media box!
    const box = document.getElementById("lm-box");
    const pop = 1.0 + beatPulse * 0.015;
    if (box) {{
      if (segLocalBeats < 0.72) {{
        if (trKind === 0) {{
          const tx = (1 - trP) * 180;
          const sk = (1 - trP) * -7;
          const sc = (0.91 + 0.09 * trP) * pop;
          box.style.transform = `translateX(${{tx.toFixed(1)}}px) skewX(${{sk.toFixed(2)}}deg) scale(${{sc.toFixed(4)}})`;
          box.style.clipPath = "none";
          box.style.opacity = String(clamp01(trP * 1.6).toFixed(3));
        }} else if (trKind === 1) {{
          const ry = (1 - trP) * 26;
          const rx = (1 - trP) * -8;
          const ty = (1 - trP) * 65;
          const sc = (0.87 + 0.13 * trBack) * pop;
          box.style.transform = `perspective(1400px) rotateY(${{ry.toFixed(2)}}deg) rotateX(${{rx.toFixed(2)}}deg) translateY(${{ty.toFixed(1)}}px) scale(${{sc.toFixed(4)}})`;
          box.style.clipPath = "none";
          box.style.opacity = String(clamp01(trP * 1.7).toFixed(3));
        }} else if (trKind === 2) {{
          const iy = ((1 - trP) * 18).toFixed(1);
          const ix = ((1 - trP) * 8).toFixed(1);
          const sc = (1.13 - 0.13 * trP) * pop;
          box.style.transform = `scale(${{sc.toFixed(4)}})`;
          box.style.clipPath = `inset(${{iy}}% ${{ix}}% ${{iy}}% ${{ix}}% round 28px)`;
          box.style.opacity = String(clamp01(trP * 2.0).toFixed(3));
        }} else {{
          const ty = (1 - trBack) * -105;
          const sc = (0.90 + 0.10 * trBack) * pop;
          const ib = ((1 - trP) * 40).toFixed(1);
          box.style.transform = `translateY(${{ty.toFixed(1)}}px) scale(${{sc.toFixed(4)}})`;
          box.style.clipPath = `inset(0% 0% ${{ib}}% 0% round 28px)`;
          box.style.opacity = String(clamp01(trP * 1.8).toFixed(3));
        }}
      }} else {{
        const floatY = Math.sin(beatInStage * Math.PI * 0.5) * 4;
        box.style.transform = `translateY(${{floatY.toFixed(1)}}px) scale(${{pop.toFixed(4)}})`;
        box.style.clipPath = "none";
        box.style.opacity = "1";
      }}
    }}
    // Diagonal specular light-sweep across the media card on every skill switch!
    const sweep = document.getElementById("lm-sweep");
    if (sweep) {{
      if (segLocalBeats < 0.75) {{
        const sp = clamp01(segLocalBeats / 0.75);
        sweep.style.opacity = String((Math.sin(sp * Math.PI) * 0.72).toFixed(3));
        sweep.style.transform = `translateX(${{(-110 + sp * 220).toFixed(1)}}%)`;
      }} else {{
        sweep.style.opacity = "0";
      }}
    }}
    // Kinetic header slide-in + accent rule wipe!
    const head = document.getElementById("lm-head");
    const rule = document.getElementById("lm-rule");
    if (head) {{
      const hp = easeOutExpo(segLocalBeats / 0.52);
      head.style.transform = `translateY(${{((1 - hp) * 28).toFixed(1)}}px)`;
      head.style.opacity = String(clamp01(hp * 1.6).toFixed(3));
    }}
    if (rule) {{
      rule.style.transform = `scaleX(${{easeOutExpo(segLocalBeats / 0.65).toFixed(3)}})`;
    }}
    // Parallax drift on ghost watermark!
    const wm = document.getElementById("lm-wm");
    if (wm) {{
      wm.style.transform = `translateX(${{(-segNorm * 90).toFixed(1)}}px)`;
    }}
    // Animate Gallery Modes: either 3D Z-Depth Fly-Through OR Airy 3-Track Concave Ribbon!
    if ((cur._gallery || []).length) {{
      const flyField = document.getElementById("fly-field");
      if (flyField) {{
        const cards = flyField.querySelectorAll(".fly-card");
        const n = cards.length;
        // Wide staggered diagonal orbits: flanking cards peek cleanly from opposite corners while hero sits dead-center!
        const laneX = [-295, 295, -275, 285, -305, 280, -270, 290];
        const laneY = [-315, 295, -285, 310, -300, 285, -310, 300];
        const laneRot = [-7.5, 7.0, 6.0, -6.5, -6.0, 6.5, 5.5, -6.0];
        const headPos = segNorm * (n - 1.8) + 0.85;
        for (let ci = 0; ci < n; ci++) {{
          const el = cards[ci];
          // d = 0 dead-center foreground hero spotlight; d < 0 upcoming in 3D depth; d > 0 exiting briskly past corner
          const d = headPos - ci;
          if (d < -2.35 || d > 0.92) {{
            el.style.opacity = "0";
            el.style.transform = "translate3d(0,0,-1400px) scale(0.2)";
            continue;
          }}
          const z = d <= 0 ? (95 + d * 410) : (95 + d * 590);
          // Smooth curve: approaches dead center cleanly when |d| < 0.25, fans outward to distinct diagonal corners when further
          const spread = Math.pow(Math.min(1.6, Math.abs(d)), 0.88) * 1.05;
          const dir = d >= 0 ? 1.72 : 0.94;
          const x = laneX[ci % laneX.length] * spread * dir;
          const y = laneY[ci % laneY.length] * spread * dir;
          const rz = laneRot[ci % laneRot.length] * spread * (d >= 0 ? 1.2 : -0.65);
          const ry = -x * 0.036;
          // Studio-lit depth: recessed cards stay OPAQUE (no double-exposure bleed!) & dim naturally via brightness; exiting card clears swiftly!
          const alpha = d <= -1.75
            ? clamp01((d + 2.35) / 0.60)
            : (d <= 0.14 ? 1.0 : clamp01(1.0 - Math.pow((d - 0.14) / 0.44, 1.45)));
          const bright = d <= 0
            ? Math.max(0.38, 1.0 + d * 0.34)
            : 1.0;
          const spotBoost = Math.exp(-d * d * 2.6) * 0.09;
          const sc = 1.0 + spotBoost;
          el.style.transform = `translate3d(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px, ${{z.toFixed(1)}}px) rotateY(${{ry.toFixed(2)}}deg) rotateZ(${{rz.toFixed(2)}}deg) scale(${{sc.toFixed(3)}})`;
          el.style.opacity = alpha.toFixed(3);
          el.style.filter = `brightness(${{bright.toFixed(3)}})`;
          el.style.zIndex = String(Math.round(500 + z));
        }}
      }}
      const field = document.getElementById("rib-field");
      if (field) {{
        const fw = field.clientWidth || W;
        const fh = field.clientHeight || (IS_PORTRAIT ? 1020 : 520);
        const cx = fw * 0.5;
        const cy = fh * 0.5;
        const cards = field.querySelectorAll(".rib-card");
        for (let ci = 0; ci < cards.length; ci++) {{
          const el = cards[ci];
          const r = parseFloat(el.dataset.r);      // -1, 0, +1 (airy collision-free 3 tracks!)
          const j = parseFloat(el.dataset.j);      // 0..4
          const n = parseFloat(el.dataset.n);
          const speed = (r === 0) ? 0.50 : 0.38;
          const dir = (r === 0) ? -1 : 1;
          const phaseOffset = r * 0.28;
          let frac = ((j / n) + dir * segNorm * speed + phaseOffset) % 1.0;
          if (frac < 0) frac += 1.0;
          const u = (frac - 0.5) * 2.65; // -1.325 .. +1.325
          const au = Math.abs(u);
          // Collision-free 3-track concave cylindrical curve: crisp center cards with clean breathing gap, big dramatic edges!
          const scale = 0.71 + 0.50 * (u * u);
          const x = cx + Math.sign(u) * (au * 0.76 + Math.pow(au, 2.0) * 0.54) * (fw * 0.65);
          const yStep = IS_PORTRAIT ? 268 : 138;
          const yFlare = IS_PORTRAIT ? 128 : 68;
          const y = cy + r * (yStep + yFlare * u * u);
          const rotZ = r * u * 2.8;
          const zIdx = Math.round(scale * 100);
          const alpha = clamp01(1.38 - au * 0.28);
          el.style.transform = `translate3d(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px, 0) scale(${{scale.toFixed(3)}}) rotate(${{rotZ.toFixed(2)}}deg)`;
          el.style.zIndex = String(zIdx);
          el.style.opacity = alpha.toFixed(3);
        }}
      }}
    }}
    // Animate bottom minimalist 120 BPM beat equalizer bars!
    const bars = elStage.querySelectorAll(".eq-b");
    for (let bi = 0; bi < bars.length; bi++) {{
      const wave = 0.28 + 0.72 * Math.abs(Math.sin(beatInStage * 3.14159 + bi * 0.42)) * (0.55 + beatPulse * 0.75);
      bars[bi].style.transform = `scaleY(${{Math.min(1.9, wave * 1.65).toFixed(2)}})`;
    }}
    return;
  }}
  _stageCacheKey = "";

  if (kind === "chart-race") {{
    const bars = st.bars || [];
    const stepB = Math.min(0.65, (totalStageBeats * 0.45) / Math.max(1, bars.length));
    const rowsHtml = bars.map((b, i) => {{
      const bp = easeOutCubic((beatInStage - i * stepB) / 1.8);
      const vis = clamp01((beatInStage - i * stepB + 0.15) * 3.8);
      const pct = (b.value * bp).toFixed(1);
      const num = Math.round(b.value * bp);
      return `
        <div style="display:flex;align-items:center;margin-bottom:15px;opacity:${{vis}};transform:translateX(${{(1 - vis) * -18}}px);">
          <div style="width:148px;text-align:right;padding-right:18px;font-size:15px;color:#cbd5e1;font-weight:600;">${{b.label}}</div>
          <div style="flex:1;height:28px;background:rgba(255,255,255,0.045);border-radius:6px;overflow:hidden;position:relative;">
            <div style="width:${{pct}}%;height:100%;border-radius:6px;background:${{b.gradient || 'linear-gradient(90deg,#3b82f6,#60a5fa)'}};box-shadow:0 0 ${{18 + beatPulse * 10}}px ${{b.glow || 'rgba(59,130,246,0.38)'}};"></div>
          </div>
          <div class="mono" style="width:74px;padding-left:14px;font-size:17px;font-weight:800;color:#f8fafc;">${{num}}${{b.unit || ''}}</div>
        </div>`;
    }}).join("");

    const lineProg = easeOutCubic((beatInStage - 0.3) / (totalStageBeats * 0.55));
    const dashOff = Math.round(520 * (1 - lineProg));
    const calloutTrig = Math.min(3.0, totalStageBeats * 0.5);
    const calloutPop = easeOutBack((beatInStage - calloutTrig) / 0.8);

    elStage.innerHTML = `
      <div style="position:absolute;inset:0;background:radial-gradient(circle at 78% 18%, ${{st.bgGlow || '#172554'}} 0%, #090d16 68%);padding:${{IS_PORTRAIT ? '108px 56px 76px' : '48px 72px'}};color:#f8fafc;display:flex;flex-direction:column;justify-content:${{IS_PORTRAIT ? 'space-between' : 'flex-start'}};">
        <div style="position:absolute;right:54px;bottom:14px;font-size:${{IS_PORTRAIT ? 150 : 190}}px;font-weight:900;color:transparent;-webkit-text-stroke:2px rgba(96,165,250,0.14);letter-spacing:-0.04em;line-height:1;" class="mono">${{st.watermarkYear || 'VChart'}}</div>
        <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:${{IS_PORTRAIT ? 36 : 28}}px;gap:18px;flex-wrap:${{IS_PORTRAIT ? 'wrap' : 'nowrap'}};">
          <div>
            <span class="stg-badge" style="background:${{st.badgeColor || '#ef4444'}};color:#fff;margin-right:10px;">${{st.badge || 'VCHART · DATA STORYTELLING'}}</span>
            <span class="mono" style="font-size:${{IS_PORTRAIT ? 16 : 12}}px;color:#94a3b8;">${{st.note || 'DETERMINISTIC SPEC RENDER · 示例指标演示'}}</span>
            <h2 style="font-size:${{IS_PORTRAIT ? 44 : 34}}px;font-weight:800;margin-top:12px;letter-spacing:-0.015em;line-height:1.2;">${{st.title || 'AI 驱动多维商业图表与动态叙事'}}</h2>
          </div>
          <div style="padding:16px 24px;border-radius:14px;background:rgba(15,23,42,0.78);border:1px solid rgba(96,165,250,${{0.28 + beatPulse * 0.22}});backdrop-filter:blur(10px);transform:translateY(${{(1 - easeOutBack(beatInStage / 1.0)) * 18}}px);">
            <div class="mono" style="font-size:13px;color:#93c5fd;letter-spacing:0.08em;">${{st.kpiLabel || 'SPEC ACCURACY'}}</div>
            <div class="mono" style="font-size:${{IS_PORTRAIT ? 34 : 28}}px;font-weight:900;color:#60a5fa;margin-top:2px;">${{st.kpiValue || '6-Layer Graph'}}</div>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:${{IS_PORTRAIT ? '1fr' : '1.45fr 0.85fr'}};gap:${{IS_PORTRAIT ? 44 : 34}}px;align-items:center;position:relative;z-index:2;flex:1;">
          <div>${{rowsHtml}}</div>
          <div style="background:rgba(15,23,42,0.72);border:1px solid rgba(148,163,184,0.16);border-radius:18px;padding:${{IS_PORTRAIT ? 32 : 24}}px;">
            <div style="font-size:${{IS_PORTRAIT ? 22 : 14}}px;font-weight:700;color:#e2e8f0;margin-bottom:6px;">${{st.sideTitle || '趋势洞察曲线 · 自动标注拐点'}}</div>
            <div class="mono" style="font-size:${{IS_PORTRAIT ? 15 : 12}}px;color:#64748b;margin-bottom:18px;">${{st.sideSub || 'VSeed + VChart Spec Compiler'}}</div>
            <svg viewBox="0 0 320 190" style="width:100%;height:${{IS_PORTRAIT ? 320 : 185}}px;overflow:visible;">
              <defs>
                <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#f97316" stop-opacity="0.38"/>
                  <stop offset="100%" stop-color="#f97316" stop-opacity="0.0"/>
                </linearGradient>
              </defs>
              <line x1="0" y1="160" x2="310" y2="160" stroke="rgba(255,255,255,0.1)" stroke-dasharray="4 4"/>
              <line x1="0" y1="105" x2="310" y2="105" stroke="rgba(255,255,255,0.08)" stroke-dasharray="4 4"/>
              <line x1="0" y1="50" x2="310" y2="50" stroke="rgba(255,255,255,0.08)" stroke-dasharray="4 4"/>
              <path d="M10,152 C65,142 95,118 145,96 C195,74 240,38 302,22 L302,160 L10,160 Z" fill="url(#areaGrad)" opacity="${{lineProg}}"/>
              <path d="M10,152 C65,142 95,118 145,96 C195,74 240,38 302,22" fill="none" stroke="#fb923c" stroke-width="4" stroke-linecap="round" stroke-dasharray="520" stroke-dashoffset="${{dashOff}}"/>
              <circle cx="145" cy="96" r="${{6 * clamp01((beatInStage - 1.5) * 2.0)}}" fill="#fff" stroke="#fb923c" stroke-width="3"/>
              <circle cx="302" cy="22" r="${{7 * clamp01((beatInStage - 2.6) * 2.4)}}" fill="#fb923c"/>
              <g opacity="${{clamp01((beatInStage - calloutTrig + 0.05) * 4)}}" transform="translate(228, 26) scale(${{calloutPop}}) translate(-228, -26)">
                <rect x="162" y="10" width="132" height="32" rx="6" fill="#fb923c"/>
                <text x="228" y="31" text-anchor="middle" fill="#090d16" font-size="13" font-weight="800">${{st.callout || '智能叙事自动批注'}}</text>
              </g>
            </svg>
          </div>
        </div>
      </div>`;
    return;
  }}

  if (kind === "editorial-spread") {{
    const cards = st.cards || [];
    const cardsHtml = cards.map((c, i) => {{
      const trigBeat = i * 1.0;
      const cp = easeOutBack((beatInStage - trigBeat) / 1.1);
      const vis = clamp01((beatInStage - trigBeat + 0.08) * 4.5);
      const ty = (1 - cp) * 38;
      return `
        <div style="background:#ffffff;border:1px solid #d6d3cb;border-radius:10px;padding:24px;box-shadow:0 14px 34px rgba(24,24,27,0.06);transform:translateY(${{ty.toFixed(1)}}px);opacity:${{vis}};display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
              <span class="mono" style="font-size:11px;font-weight:700;padding:3px 9px;border-radius:4px;background:${{c.accent || '#18181b'}};color:#fff;">${{c.tag}}</span>
              <span class="mono" style="font-size:12px;color:#71717a;">0${{i + 1}}</span>
            </div>
            <h3 class="serif" style="font-size:25px;font-weight:700;color:#18181b;line-height:1.25;margin-bottom:10px;">${{c.title}}</h3>
            <p style="font-size:13.5px;color:#52525b;line-height:1.6;">${{c.summary}}</p>
          </div>
          <div style="margin-top:18px;padding-top:14px;border-top:1px dashed #d4d4d8;display:flex;justify-content:space-between;align-items:baseline;">
            <span class="mono" style="font-size:26px;font-weight:900;color:${{c.accent || '#18181b'}};">${{c.metric}}</span>
            <span style="font-size:12px;color:#71717a;font-weight:600;">${{c.foot || ''}}</span>
          </div>
        </div>`;
    }}).join("");

    elStage.innerHTML = `
      <div style="position:absolute;inset:0;background:${{st.paperBg || '#f4f1ea'}};color:#18181b;padding:${{IS_PORTRAIT ? '100px 56px 76px' : '44px 68px'}};display:flex;flex-direction:column;">
        <div style="border-bottom:2px solid #18181b;padding-bottom:18px;margin-bottom:28px;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;">
          <div>
            <div class="mono" style="font-size:${{IS_PORTRAIT ? 15 : 11}}px;letter-spacing:0.18em;color:#71717a;margin-bottom:6px;">${{st.kicker || 'SWISS EDITORIAL GRID · VINFO & MAGAZINE HTML'}}</div>
            <div class="serif" style="font-size:${{IS_PORTRAIT ? 48 : 40}}px;font-weight:900;letter-spacing:-0.02em;line-height:1.1;">${{st.title || 'VInfo 杂志风信息图与专题深稿排版'}}</div>
          </div>
          <div class="mono" style="font-size:14px;color:#3f3f46;font-weight:700;">${{st.issue || '3:4 / 9:16 PRINT-GRADE EXPORT'}}</div>
        </div>
        <div style="display:grid;grid-template-columns:${{IS_PORTRAIT ? '1fr' : 'repeat(3, 1fr)'}};gap:24px;flex:1;max-height:${{IS_PORTRAIT ? '1060px' : '470px'}};">
          ${{cardsHtml}}
        </div>
      </div>`;
    return;
  }}

  if (kind === "deck-stage") {{
    const slides = st.slides || [];
    const heroP = easeOutBack(beatInStage / 0.9);
    const leftP = easeOutBack((beatInStage - 1.0) / 1.1);
    const rightP = easeOutBack((beatInStage - 2.0) / 1.1);
    const pillsP = easeOutBack((beatInStage - 3.0) / 0.9);
    const leftSlide = slides[0] || {{}};
    const heroSlide = slides[1] || {{}};
    const rightSlide = slides[2] || {{}};

    elStage.innerHTML = `
      <div style="position:absolute;inset:0;background:radial-gradient(circle at 50% 25%, #271a1c 0%, #0d0b0e 75%);color:#fafafa;padding:44px 64px;perspective:1300px;">
        <div style="text-align:center;margin-bottom:26px;">
          <span class="stg-badge" style="background:rgba(244,63,94,0.18);border:1px solid rgba(244,63,94,0.45);color:#fda4af;">${{st.badge || 'VSLIDE · VPPTX HTML'}}</span>
          <h2 style="font-size:32px;font-weight:800;margin-top:10px;">${{st.title || '一句话生成可播放、可导出的发布会级演示文稿'}}</h2>
        </div>
        <div style="position:relative;height:470px;display:flex;align-items:center;justify-content:center;">
          <div style="position:absolute;width:470px;height:285px;background:linear-gradient(145deg,#1e293b,#0f172a);border:1px solid rgba(148,163,184,0.25);border-radius:14px;padding:24px;transform:translateX(${{-315 * leftP}}px) translateZ(-90px) rotateY(18deg) scale(0.9);opacity:${{0.88 * clamp01((beatInStage - 0.9) * 4.0)}};box-shadow:0 24px 50px rgba(0,0,0,0.45);">
            <div class="mono" style="font-size:11px;color:#38bdf8;margin-bottom:8px;">SLIDE 01 · ${{leftSlide.kicker || 'DATA MATRIX'}}</div>
            <div style="font-size:22px;font-weight:800;margin-bottom:14px;">${{leftSlide.title || '结构化指标看板页'}}</div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:18px;">
              <div style="background:rgba(255,255,255,0.05);padding:12px;border-radius:8px;"><div class="mono" style="font-size:22px;font-weight:800;color:#38bdf8;">16:9</div><div style="font-size:12px;color:#94a3b8;">原生高清画幅</div></div>
              <div style="background:rgba(255,255,255,0.05);padding:12px;border-radius:8px;"><div class="mono" style="font-size:22px;font-weight:800;color:#a78bfa;">PPTX</div><div style="font-size:12px;color:#94a3b8;">HTML 双模交付</div></div>
            </div>
          </div>
          <div style="position:absolute;width:470px;height:285px;background:linear-gradient(145deg,#1f1b2e,#110e1b);border:1px solid rgba(167,139,250,0.28);border-radius:14px;padding:24px;transform:translateX(${{315 * rightP}}px) translateZ(-90px) rotateY(-18deg) scale(0.9);opacity:${{0.88 * clamp01((beatInStage - 1.9) * 4.0)}};box-shadow:0 24px 50px rgba(0,0,0,0.45);">
            <div class="mono" style="font-size:11px;color:#c084fc;margin-bottom:8px;">SLIDE 03 · ${{rightSlide.kicker || 'ROADMAP'}}</div>
            <div style="font-size:22px;font-weight:800;margin-bottom:14px;">${{rightSlide.title || '架构演进与里程碑页'}}</div>
            <div style="margin-top:20px;display:flex;flex-direction:column;gap:10px;">
              <div style="height:10px;width:88%;border-radius:5px;background:linear-gradient(90deg,#a855f7,#ec4899);"></div>
              <div style="height:10px;width:68%;border-radius:5px;background:rgba(255,255,255,0.16);"></div>
              <div style="height:10px;width:78%;border-radius:5px;background:rgba(255,255,255,0.10);"></div>
            </div>
          </div>
          <div style="position:relative;z-index:5;width:590px;height:345px;background:linear-gradient(135deg,#18181b 0%,#27272a 100%);border:1.5px solid rgba(251,146,60,${{0.48 + beatPulse * 0.25}});border-radius:18px;padding:32px;box-shadow:0 30px 80px rgba(0,0,0,0.72),0 0 ${{32 + beatPulse * 18}}px rgba(234,88,12,0.22);transform:scale(${{0.86 + 0.14 * heroP}});">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
              <span class="mono" style="font-size:12px;color:#fb923c;font-weight:700;">KEYNOTE MASTER · ${{heroSlide.kicker || 'VSLIDE STUDIO'}}</span>
              <span class="mono" style="font-size:12px;color:#a1a1aa;">AUTO-LAYOUT ✓</span>
            </div>
            <div style="font-size:30px;font-weight:900;line-height:1.22;margin-bottom:16px;">${{heroSlide.title || '从大纲、配图到逐页动效，零手工对齐'}}</div>
            <p style="font-size:14.5px;color:#d4d4d8;line-height:1.65;margin-bottom:24px;">${{heroSlide.sub || '内置版式转换器、封面视觉审阅与组件级布局守卫，告别传统模板套壳。'}}</p>
            <div style="display:flex;gap:12px;opacity:${{clamp01((beatInStage - 2.9) * 4)}};transform:translateY(${{(1 - pillsP) * 14}}px);">
              ${{(heroSlide.pills || ['智能版式路由', 'VChart 原生内嵌', '高保真导出']).map(pl => `<span style="padding:7px 14px;border-radius:8px;background:rgba(251,146,60,0.14);color:#fdba74;font-size:13px;font-weight:700;">${{pl}}</span>`).join("")}}
            </div>
          </div>
        </div>
      </div>`;
    return;
  }}

  if (kind === "card-fan") {{
    const items = st.items || [];
    const stepC = Math.min(0.85, (totalStageBeats * 0.5) / Math.max(1, items.length));
    const cardsHtml = items.map((it, i) => {{
      const ip = easeOutBack((beatInStage - i * stepC) / 0.95);
      const vis = clamp01((beatInStage - i * stepC + 0.08) * 5.0);
      const rot = (items.length === 3 ? (-6.0 + i * 6.0) : (-7.5 + i * 5.0)) * ip;
      const cardW = IS_PORTRAIT ? 440 : (items.length === 3 ? 286 : 242);
      const cardH = IS_PORTRAIT ? 470 : 344;
      const bgStyle = it.image
        ? `background:url('${{it.image}}') ${{it.bgPos || 'center'}}/cover no-repeat;`
        : `background:${{it.bg || 'linear-gradient(160deg,#fff7ed,#ffedd5)'}};`;
      return `
        <div style="width:${{cardW}}px;height:${{cardH}}px;border-radius:18px;background:${{st.dark ? '#18181f' : '#ffffff'}};padding:12px;box-shadow:0 20px 44px rgba(0,0,0,${{st.dark ? '0.45' : '0.12'}});border:1px solid ${{st.dark ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.08)'}};transform:translateY(${{(1 - ip) * 52}}px) rotate(${{rot.toFixed(2)}}deg);opacity:${{vis}};display:flex;flex-direction:column;">
          <div style="flex:1;border-radius:12px;${{bgStyle}}position:relative;overflow:hidden;display:flex;flex-direction:column;justify-content:flex-end;padding:14px;">
            <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0.05) 32%,rgba(0,0,0,0.74) 100%);"></div>
            <span style="position:relative;z-index:2;align-self:flex-start;padding:4px 10px;border-radius:999px;background:${{it.accent || '#ea580c'}};color:#fff;font-size:11px;font-weight:800;margin-bottom:auto;">${{it.badge}}</span>
            <div style="position:relative;z-index:2;color:#fff;">
              <div style="font-size:18px;font-weight:900;line-height:1.25;margin-bottom:4px;">${{it.title}}</div>
              <div style="font-size:12px;color:rgba(255,255,255,0.86);">${{it.subtitle}}</div>
            </div>
          </div>
        </div>`;
    }}).join("");

    const stageBg = st.dark
      ? "radial-gradient(circle at 50% 20%, #1e1b4b 0%, #09090f 75%)"
      : "linear-gradient(180deg,#f6f7f3 0%,#e9ece4 100%)";
    const stageInk = st.dark ? "#f8fafc" : "#18181b";

    elStage.innerHTML = `
      <div style="position:absolute;inset:0;background:${{stageBg}};color:${{stageInk}};padding:${{IS_PORTRAIT ? '100px 52px 72px' : '44px 60px'}};display:flex;flex-direction:column;">
        <div style="text-align:center;margin-bottom:${{IS_PORTRAIT ? 44 : 32}}px;">
          <span class="stg-badge" style="background:${{st.badgeColor || '#166534'}};color:#fff;">${{st.badge || 'SELF-MEDIA NOTE MAKER'}}</span>
          <h2 style="font-size:${{IS_PORTRAIT ? 44 : 34}}px;font-weight:900;margin-top:14px;letter-spacing:-0.02em;line-height:1.2;">${{st.title || '四大高互动自媒体赛道 · 文案、分镜与组图一次成稿'}}</h2>
        </div>
        <div style="display:${{IS_PORTRAIT ? 'grid' : 'flex'}};${{IS_PORTRAIT ? 'grid-template-columns:repeat(2,1fr);justify-items:center;align-content:center;' : 'justify-content:center;align-items:center;'}}gap:24px;flex:1;">
          ${{cardsHtml}}
        </div>
      </div>`;
    return;
  }}

  if (kind === "phone-reel") {{
    const posters = st.posters || [];
    // Switch poster strictly on every beat (1.0 beat = 0.50s @ 120 BPM!)
    const slot = Math.floor(Math.max(0, beatInStage) / 1.0);
    const idx = posters.length ? Math.min(posters.length - 1, slot) : 0;
    const slotFrac = Math.max(0, beatInStage) % 1.0;
    const cardPop = 1.0 + (1 - easeOutCubic(slotFrac / 0.45)) * 0.045;
    const curPoster = posters[idx] || {{}};

    const bubbles = st.bubbles || [];
    const bubblesHtml = bubbles.map((b, bi) => {{
      const trigBeat = 0.5 + bi * 1.5;
      const bp = easeOutBack((beatInStage - trigBeat) / 0.85);
      const vis = clamp01((beatInStage - trigBeat + 0.08) * 5.0);
      return `
        <div style="background:#ffffff;color:#18181b;border-radius:16px 16px 16px 4px;padding:14px 18px;box-shadow:0 16px 36px rgba(0,0,0,0.28);margin-bottom:16px;transform:scale(${{bp.toFixed(3)}}) translateX(${{((1 - bp) * 24).toFixed(1)}}px);opacity:${{vis}};max-width:300px;">
          <div style="font-size:11.5px;color:#71717a;font-weight:700;margin-bottom:4px;">${{b.user}}</div>
          <div style="font-size:15px;font-weight:800;line-height:1.4;">${{b.text}}</div>
        </div>`;
    }}).join("");

    elStage.innerHTML = `
      <div style="position:absolute;inset:0;background:radial-gradient(circle at 48% 50%, #4c1d95 0%, #170f2e 58%, #090714 100%);color:#fff;display:grid;grid-template-columns:${{IS_PORTRAIT ? '1fr' : '1fr 320px 1fr'}};align-items:center;justify-items:center;padding:${{IS_PORTRAIT ? '92px 56px 68px' : '0 72px'}};gap:${{IS_PORTRAIT ? 28 : 0}}px;">
        <div style="padding-right:${{IS_PORTRAIT ? 0 : 24}}px;text-align:${{IS_PORTRAIT ? 'center' : 'left'}};">
          <div class="mono" style="font-size:${{IS_PORTRAIT ? 68 : 82}}px;font-weight:900;color:transparent;-webkit-text-stroke:2px rgba(255,255,255,0.65);line-height:1;margin-bottom:10px;">3:4</div>
          <div style="font-size:${{IS_PORTRAIT ? 34 : 24}}px;font-weight:900;margin-bottom:10px;">${{st.leftTitle || '多场景纯代码短视频模版'}}</div>
          <div style="font-size:${{IS_PORTRAIT ? 18 : 14}}px;color:#ddd6fe;line-height:1.6;margin-bottom:16px;">${{st.leftSub || '0 文生视频抽卡，帧帧确定可控。'}}</div>
          <div class="mono" style="display:inline-block;padding:7px 14px;border-radius:8px;background:rgba(255,255,255,0.1);font-size:13px;color:#fde68a;">TEMPLATE ${{idx + 1}} / ${{posters.length || 1}} · ${{curPoster.tag || 'PURE HTML'}}</div>
        </div>

        <div style="width:${{IS_PORTRAIT ? 330 : 292}}px;height:${{IS_PORTRAIT ? 620 : 584}}px;border-radius:42px;background:#18181b;padding:11px;box-shadow:0 30px 80px rgba(0,0,0,0.65),0 0 ${{24 + beatPulse * 18}}px rgba(167,139,250,0.32),0 0 0 2px rgba(255,255,255,0.22);position:relative;margin:0 auto;">
          <div style="width:88px;height:22px;background:#09090b;border-radius:999px;position:absolute;top:20px;left:50%;transform:translateX(-50%);z-index:6;"></div>
          <div style="width:100%;height:100%;border-radius:32px;overflow:hidden;position:relative;background:#111;">
            <div style="position:absolute;inset:0;${{curPoster.image ? `background:url('${{curPoster.image}}') center/cover no-repeat;` : ''}}transform:scale(${{cardPop.toFixed(4)}});"></div>
            <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0.14) 0%,transparent 38%,rgba(0,0,0,0.76) 100%);"></div>
            <div style="position:absolute;right:12px;bottom:86px;display:flex;flex-direction:column;gap:14px;align-items:center;color:#fff;font-size:11px;font-weight:700;">
              <div style="width:36px;height:36px;border-radius:50%;background:rgba(239,68,68,0.9);display:flex;align-items:center;justify-content:center;transform:scale(${{(1 + beatPulse * 0.12).toFixed(3)}});">♥</div>
              <div style="width:36px;height:36px;border-radius:50%;background:rgba(255,255,255,0.2);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;">★</div>
            </div>
            <div style="position:absolute;left:14px;right:52px;bottom:18px;color:#fff;">
              <div style="display:inline-block;background:#facc15;color:#18181b;font-size:10.5px;font-weight:900;padding:2px 8px;border-radius:4px;margin-bottom:6px;">${{curPoster.tag || 'Skill 成片'}}</div>
              <div style="font-size:14px;font-weight:800;line-height:1.3;">${{curPoster.title || ''}}</div>
            </div>
          </div>
        </div>

        <div style="padding-left:34px;">
          ${{bubblesHtml}}
        </div>
      </div>`;
    return;
  }}

  // Stage 6: code-architecture
  const codeLines = st.codeLines || [];
  const visibleLines = Math.max(1, Math.min(codeLines.length, Math.floor(beatInStage * 2.2) + 1));
  const codeHtml = codeLines.slice(0, visibleLines).map((ln, idx) => `
    <div style="display:flex;gap:14px;line-height:1.75;">
      <span style="color:#52525b;width:22px;text-align:right;">${{idx + 1}}</span>
      <span style="color:${{ln.color || '#e4e4e7'}};">${{ln.text}}</span>
    </div>`).join("");

  const nodes = st.nodes || [];
  const nodesHtml = nodes.map((nd, ni) => {{
    const trigBeat = ni * 1.0;
    const np = easeOutBack((beatInStage - trigBeat) / 0.9);
    const vis = clamp01((beatInStage - trigBeat + 0.1) * 4.5);
    return `
      <div style="background:rgba(24,24,27,0.9);border:1px solid ${{nd.color || '#3b82f6'}};border-radius:12px;padding:14px 18px;transform:translateX(${{((1 - np) * 28).toFixed(1)}}px);opacity:${{vis}};display:flex;justify-content:space-between;align-items:center;">
        <div>
          <div class="mono" style="font-size:13.5px;font-weight:800;color:#fafafa;">${{nd.title}}</div>
          <div style="font-size:12px;color:#a1a1aa;margin-top:2px;">${{nd.sub}}</div>
        </div>
        <span class="mono" style="font-size:11px;padding:4px 8px;border-radius:6px;background:rgba(255,255,255,0.06);color:${{nd.color || '#60a5fa'}};">${{nd.tag || 'ACTIVE'}}</span>
      </div>`;
  }}).join("");

  const hostsVis = clamp01((beatInStage - 3.2) * 3.0);
  const hosts = (st.hosts || []).map(h => `<span class="mono" style="padding:6px 12px;border-radius:999px;background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.14);font-size:12px;color:#e4e4e7;">${{h}}</span>`).join("");

  elStage.innerHTML = `
    <div style="position:absolute;inset:0;background:#09090d;color:#f4f4f5;padding:${{IS_PORTRAIT ? '100px 56px 76px' : '46px 64px'}};display:grid;grid-template-columns:${{IS_PORTRAIT ? '1fr' : '1.12fr 0.98fr'}};gap:36px;align-items:center;align-content:center;">
      <div style="background:#111116;border:1px solid #27272a;border-radius:16px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,0.6);">
        <div style="padding:12px 16px;background:#18181f;border-bottom:1px solid #27272a;display:flex;align-items:center;justify-content:space-between;">
          <div style="display:flex;gap:7px;">
            <span style="width:11px;height:11px;border-radius:50%;background:#ef4444;"></span>
            <span style="width:11px;height:11px;border-radius:50%;background:#f59e0b;"></span>
            <span style="width:11px;height:11px;border-radius:50%;background:#22c55e;"></span>
          </div>
          <span class="mono" style="font-size:12px;color:#a1a1aa;">${{st.ideTitle || 'workspace / README.md'}}</span>
          <span class="mono" style="font-size:11px;color:#22c55e;">BOUNDARY PASS ✓</span>
        </div>
        <div class="mono" style="padding:22px;font-size:13px;min-height:390px;">
          ${{codeHtml}}
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        <div style="margin-bottom:4px;">
          <span class="stg-badge" style="background:rgba(34,197,94,0.16);color:#4ade80;border:1px solid rgba(34,197,94,0.4);">${{st.badge || 'MODULAR GOVERNANCE SYSTEM'}}</span>
          <h3 style="font-size:28px;font-weight:900;margin-top:10px;">${{st.title || '模块化双层架构设计'}}</h3>
        </div>
        ${{nodesHtml}}
        <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;opacity:${{hostsVis}};">
          <span style="font-size:12px;color:#71717a;margin-right:4px;">无缝接入宿主：</span>
          ${{hosts}}
        </div>
      </div>
    </div>`;
}}

function drawBokeh(t) {{
  bctx.clearRect(0, 0, W, H);
  const grad = bctx.createRadialGradient(W * 0.5, H * 0.5, 40, W * 0.5, H * 0.5, W * 0.72);
  grad.addColorStop(0, "#241710");
  grad.addColorStop(1, "#0b0806");
  bctx.fillStyle = grad;
  bctx.fillRect(0, 0, W, H);

  for (const p of BOKEH) {{
    const x = ((p.x + p.vx * t) % W + W) % W;
    const y = ((p.y + p.vy * t) % H + H) % H;
    const g = bctx.createRadialGradient(x, y, 0, x, y, p.r);
    g.addColorStop(0, `rgba(${{p.hue}}, ${{p.alpha * 1.45}})`);
    g.addColorStop(0.55, `rgba(${{p.hue}}, ${{p.alpha * 0.55}})`);
    g.addColorStop(1, `rgba(${{p.hue}}, 0)`);
    bctx.fillStyle = g;
    bctx.beginPath();
    bctx.arc(x, y, p.r, 0, Math.PI * 2);
    bctx.fill();
  }}
}}

window.__seek = function(t) {{
  hideAll();
  const intro = SPEC.intro;
  const curBeat = t / BEAT_SEC;
  const blinkOn = (Math.floor(curBeat) % 2) === 0;

  // ACT I — Shot 1 & Shot 2
  if (t < TL.s2End) {{
    elAct1.style.display = "block";
    elA1Cursor.style.opacity = blinkOn ? "1" : "0.2";
    if (t < TL.s1End) {{
      const beatInShot = curBeat - TL.s1StartBeat;
      const totalB = TL.s1EndBeat - TL.s1StartBeat;
      applyTransitionCamera(elAct1, beatInShot, totalB, 1.5);
      elCodeBg.style.opacity = "0";
      elA1Top.textContent = intro.greeting || "";
      elA1Top.style.opacity = String(clamp01(beatInShot / 0.8));
      const full1 = intro.line1 || "";
      const acc1 = intro.line1Accent || "";
      const totalChars = full1.length + acc1.length;
      const qBeat = Math.floor(Math.max(0, beatInShot - 0.25) * 4) / 4;
      const typedCount = Math.floor(clamp01(qBeat / Math.max(1, totalB - 2.1)) * totalChars);
      elA1Typed.textContent = full1.slice(0, Math.min(full1.length, typedCount));
      elA1Accent.textContent = typedCount > full1.length ? acc1.slice(0, typedCount - full1.length) : "";
    }} else {{
      const beatInShot = curBeat - TL.s1EndBeat;
      const totalB = TL.s2EndBeat - TL.s1EndBeat;
      applyTransitionCamera(elAct1, beatInShot, totalB, 1.5);
      elCodeBg.style.opacity = String(clamp01(beatInShot / 1.0) * 0.95);
      elCodeBg.style.transform = `translateY(${{-beatInShot * 12}}px)`;
      elA1Top.textContent = intro.line2Top || "";
      elA1Top.style.opacity = String(clamp01(beatInShot / 0.7));
      const full2 = intro.line2Main || "";
      const acc2 = intro.line2Highlight || "";
      const totalChars = full2.length + acc2.length;
      const qBeat = Math.floor(Math.max(0, beatInShot - 0.25) * 4) / 4;
      const typedCount = Math.floor(clamp01(qBeat / Math.max(1, totalB - 2.1)) * totalChars);
      elA1Typed.textContent = full2.slice(0, Math.min(full2.length, typedCount));
      elA1Accent.textContent = typedCount > full2.length ? acc2.slice(0, typedCount - full2.length) : "";
    }}
    return;
  }}

  // ACT I — Shot 3 Bridge
  if (t < TL.introEnd) {{
    elBridge.style.display = "block";
    const beatInShot = curBeat - TL.s2EndBeat;
    const totalB = TL.introEndBeat - TL.s2EndBeat;
    applyTransitionCamera(elBridge, beatInShot, totalB, totalB);
    const p = clamp01(beatInShot / totalB);
    const expand = 0.72 + 0.42 * easeOutCubic(p);
    glyphNodes.forEach((node, idx) => {{
      const x = W / 2 + parseFloat(node.dataset.ax) * expand - 36;
      const y = H / 2 + parseFloat(node.dataset.ay) * expand - 12;
      const rot = (idx % 2 === 0 ? 1 : -1) * (8 + p * 22);
      node.style.transform = `translate(${{x.toFixed(1)}}px, ${{y.toFixed(1)}}px) rotate(${{rot.toFixed(1)}}deg)`;
    }});
    elBridgeText.innerHTML = `<div>${{(intro.bridgePrefix || '').trim()}}</div><div style="margin-top:10px;"><span style="color:#d95338;white-space:nowrap;">${{intro.bridgeHighlight || ''}}</span>${{intro.bridgeSuffix || ''}}</div>`;
    elBridgeText.style.opacity = String(clamp01(beatInShot / 0.6));
    return;
  }}

  // ACT II — Modules
  const mods = SPEC.modules || [];
  for (let i = 0; i < TL.modules.length; i++) {{
    const mSpan = TL.modules[i];
    const mod = mods[i];
    if (t >= mSpan.itStart && t < mSpan.itEnd) {{
      const beatInIt = curBeat - mSpan.itStartBeat;
      const totalItBeats = mSpan.itEndBeat - mSpan.itStartBeat;
      const numStr = String(i + 1).padStart(2, "0");
      const totStr = String(mods.length).padStart(2, "0");
      renderIntertitleCard(mod.intertitle || {{}}, `SKILL ${{numStr}} / ${{totStr}}`, beatInIt, totalItBeats);
      return;
    }}
    if (t >= mSpan.stStart && t < mSpan.stEnd) {{
      elStage.style.display = "block";
      const beatInStage = curBeat - mSpan.stStartBeat;
      const totalStBeats = mSpan.stEndBeat - mSpan.stStartBeat;
      applyTransitionCamera(elStage, beatInStage, totalStBeats, 1.5);
      renderStage(mod, i, beatInStage, totalStBeats);
      return;
    }}
  }}

  // Optional Climax Rapid-Fire Montage (52.0s - 55.0s in Reference BGM!)
  if (TL.rapidMontage && SPEC.rapidMontage && t >= TL.rapidMontage.itStart && t < TL.rapidMontage.end) {{
    const rm = TL.rapidMontage;
    const rmSpec = SPEC.rapidMontage;
    if (t < rm.itEnd) {{
      const beatInIt = curBeat - rm.itStartBeat;
      renderIntertitleCard(rmSpec.intertitle || {{ theme: "obsidian", kicker: "还有", headline: "更多？", highlight: "更多", watermark: "更多可能", accentColor: "#e07a5f" }}, "MORE ++", beatInIt, rm.itEndBeat - rm.itStartBeat);
      return;
    }}
    const cards = rmSpec.cards || [];
    const beatInCards = Math.max(0, curBeat - rm.cardsStartBeat);
    const cIdx = Math.min(cards.length - 1, Math.floor(beatInCards / rm.cardBeats));
    const cFrac = (beatInCards % rm.cardBeats) / rm.cardBeats;
    renderRapidFlashCard(cards[cIdx] || {{}}, cIdx, cards.length, cFrac);
    return;
  }}

  // ACT III — Golden Bokeh Finale
  elOutro.style.display = "block";
  drawBokeh(t - TL.outroStart);
  const outro = SPEC.outro || {{}};
  if (t < TL.outroMid) {{
    elOutroS1.style.display = "flex";
    elOutroS2.style.display = "none";
    const beatInS1 = curBeat - TL.outroStartBeat;
    const totalS1B = TL.outroMidBeat - TL.outroStartBeat;
    applyTransitionCamera(elOutro, beatInS1, totalS1B, 1.5);
    document.getElementById("out-sum-top").textContent = outro.summaryTop || "";
    document.getElementById("out-sum-bot").innerHTML =
      `${{outro.summaryPrefix || ''}}<span style="color:#e69a64;">${{outro.summaryHighlight || ''}}</span>${{outro.summarySuffix || ''}}`;
    elOutroS1.style.opacity = String(clamp01(beatInS1 / 1.0) * clamp01((TL.outroMidBeat - curBeat) / 0.8));
  }} else {{
    elOutroS1.style.display = "none";
    elOutroS2.style.display = "flex";
    const beatInS2 = curBeat - TL.outroMidBeat;
    applyTransitionCamera(elOutro, beatInS2, TL.totalBeats - TL.outroMidBeat, 999);
    document.getElementById("out-brand").textContent = outro.brandTitle || "Product Studio";
    document.getElementById("out-spec").textContent = outro.specLine || "";
    document.getElementById("out-cta").textContent = outro.ctaQuestion || "";
    document.getElementById("out-badge").textContent = outro.repoBadge || "";
    elOutroS2.style.opacity = String(clamp01(beatInS2 / 0.9));
    {render_cta_seek_js("t", "TL.outroMid + 0.25")}
  }}
}};

const preloadWrap = document.createElement("div");
preloadWrap.style.cssText = "position:fixed;left:0;top:0;width:32px;height:32px;opacity:0.003;pointer-events:none;z-index:1;";
const allMediaUrls = Array.from(new Set((() => {{
  const arr = [];
  for (const m of (SPEC.modules || [])) {{
    const st = m.stage || {{}};
    if (st.image) arr.push(st.image);
    for (const u of (st._gallery || [])) arr.push(u);
    for (const u of (st.images || [])) arr.push(u);
    for (const it of (st.items || [])) {{
      if (it.image) arr.push(it.image);
      for (const u of (it._gallery || [])) arr.push(u);
      for (const u of (it.images || [])) arr.push(u);
    }}
    for (const po of (st.posters || [])) if (po.image) arr.push(po.image);
  }}
  return arr;
}})()));
document.body.appendChild(preloadWrap);
window.__mediaReady = Promise.all(allMediaUrls.map((u) => new Promise((resolve) => {{
  const box = document.createElement("div");
  box.style.cssText = `position:absolute;left:0;top:0;width:24px;height:24px;background:url('${{u}}') center/cover no-repeat;`;
  const im = document.createElement("img");
  im.decoding = "sync";
  im.loading = "eager";
  im.style.cssText = "position:absolute;left:0;top:0;width:24px;height:24px;object-fit:cover;";
  const done = () => {{
    if (im.decode) im.decode().catch(() => {{}}).finally(resolve);
    else resolve();
  }};
  im.onload = done;
  im.onerror = () => resolve();
  im.src = u;
  box.appendChild(im);
  preloadWrap.appendChild(box);
}}))).then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

window.__seekAsync = async function(sec) {{
  _needsImgDecode = false;
  window.__seek(sec);
  if (_needsImgDecode) {{
    const imgs = Array.from(document.querySelectorAll('#act2-stage img'));
    await Promise.all(imgs.map(im => im.decode ? im.decode().catch(() => {{}}) : Promise.resolve()));
  }}
}};

window.__seek(0);
const audioEl = document.getElementById("master-audio");
let rafId = null;
function tick() {{
  if (!audioEl.paused) {{
    window.__seek(audioEl.currentTime);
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
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile a reference-BGM beat-locked product / repo promo project.")
    parser.add_argument("--spec", required=True, help="Path to input promo JSON spec.")
    parser.add_argument("--out", required=True, help="Output HTML project directory.")
    parser.add_argument("--bgm", default="auto", help="BGM mode: 'auto' (bundled reference BGM), custom audio file path, or 'procedural'.")
    parser.add_argument("--sfx-gain", type=float, default=0.16, help="Subtle transition Whoosh/Riser overlay gain when using reference BGM (0.0 for raw BGM).")
    parser.add_argument("--tts", default="none", choices=["none", "auto", "edge", "remote"], help="Optional voice mode.")
    parser.add_argument("--click-track", action="store_true", help="Emit assets/metronome.wav click track.")
    parser.add_argument("--render", default="", help="Optional output MP4 path to render immediately.")
    args = parser.parse_args()

    spec_path = Path(args.spec).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "assets/lib").mkdir(parents=True, exist_ok=True)
    shutil.copy2(GSAP_SRC, out_dir / "assets/lib/gsap.min.js")
    fonts_src = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    if fonts_src.exists():
        fonts_dst = out_dir / "assets/fonts"
        fonts_dst.mkdir(parents=True, exist_ok=True)
        for fp in fonts_src.glob("*.woff2"):
            shutil.copy2(fp, fonts_dst / fp.name)

    raw_spec = json.loads(spec_path.read_text(encoding="utf-8"))

    # Dispatch modern 3:4 cinema & beat-flash templates (eclipse-cinema / hardware-3d-reel / art-style-flash / kinetic-drop-launch)
    from cinema_templates import CINEMA_MECHANISMS, compile_cinema_project

    if str(raw_spec.get("mechanism", "")).strip() in CINEMA_MECHANISMS:
        tl = compile_cinema_project(
            raw_spec,
            spec_path.parent,
            out_dir,
            bgm_arg=args.bgm,
            tts_mode=args.tts,
        )
        print(
            f"Compiled cinema promo -> {out_dir / 'index.html'} "
            f"(mechanism={tl['mechanism']}, {tl['width']}x{tl['height']}, duration={tl['duration']}s, bgm={tl['bgmSource']})"
        )
        if args.render:
            from playwright_render import render_with_playwright

            out_mp4 = Path(args.render).resolve()
            render_with_playwright(out_dir, out_mp4, fps=int(tl["fps"]))
            print(f"Rendered MP4 -> {out_mp4}")
        return

    spec = _copy_all_media(raw_spec, spec_path.parent, out_dir)
    bgm_file = _resolve_bgm_path(args.bgm, raw_spec, spec_path.parent)

    # STEP 1: Analyze Reference BGM & Generate Frame-Locked Beat Grid FIRST
    grid = generate_beat_grid(spec, bgm_path=bgm_file)
    (out_dir / "beat_grid.json").write_text(json.dumps(grid, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.click_track:
        synthesize_click_track(grid, out_dir / "assets/metronome.wav")

    # STEP 2: Derive Visual Timeline Strictly from Beat Grid
    tl = _timeline_from_beat_grid(grid)
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")

    # STEP 3: Mix Reference BGM (or Procedural Track) Aligned to Beat Grid
    audio_wav = out_dir / "assets/audio.wav"
    if bgm_file:
        mix_reference_bgm_with_sfx(bgm_file, audio_wav, grid, sfx_gain=float(args.sfx_gain))
    else:
        synthesize_promo_track_from_grid(audio_wav, grid)

    # STEP 4: Compile HTML Project
    html_out = build_html(spec, tl)
    (out_dir / "index.html").write_text(html_out, encoding="utf-8")
    print(
        f"Compiled promo -> {out_dir / 'index.html'} "
        f"(bgm={grid['bgmSource']}, bpm={grid['bpm']}, beats={grid['totalBeats']}, duration={tl['duration']}s)"
    )

    if args.render:
        from playwright_render import render_with_playwright

        out_mp4 = Path(args.render).resolve()
        render_with_playwright(out_dir, out_mp4, fps=int(tl["fps"]))
        print(f"Rendered MP4 -> {out_mp4}")


if __name__ == "__main__":
    main()
