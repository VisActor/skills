#!/usr/bin/env python3
"""General-purpose Bright Editorial Creator Atelier + 2D-Canvas Multi-Device Preview Compiler (`creator-atelier`).

Distills the warm creamy-ivory notebook-paper creator showcase grammar into a 100% domain-agnostic
narrated template for lifestyle, self-media, design, publishing, and multi-device web tools:
- **Bright Editorial Atelier Canvas**: Warm creamy-ivory dot-grid paper (`warm-coral` / `matcha-cream` /
  `apricot-ink`), soft watercolor glows, and borderless editorial **花字** (slanted coral/teal/amber
  display gradients, giant hollow watermark numerals, skewed washi-tape ribbons, zero plain boxes).
- **100% Uncropped 3:4 Multi-Track Card Spreads**: Act 1 fans 4 real `3:4` hero covers cleanly;
  Act 2 steps through up to 4 multi-page real spreads (3 consecutive uncropped `3:4` cards per track)
  with a bottom kinetic formula signature.
- **2D-Canvas Deterministic Interactive UI & Multi-Device Preview**: Act 3 showcases simultaneous
  content + layout generation (`workspaceDemo`), and Act 4 showcases live multi-device/theme switching
  (`devicePreviewDemo` — e.g. `PC -> Pad -> Mobile -> Themes`) via `ctx.drawImage()` on exact-aspect
  `<canvas>` layers with a live-synced bottom kinetic step tally (zero Metal GPU texture freeze!).
- **Chinese Polyphone TTS Safety**: Supports optional `ttsSpoken` per act while displaying `spoken`
  verbatim in subtitles.
"""
from __future__ import annotations

import html as html_lib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

import studio_voice  # noqa: E402
from fx_magnifier_template import (  # noqa: E402
    _mix_audio,
    _probe_dur,
    _resolve_path,
    _split_subtitle_beats,
    _stage_media_source,
)
from studio_fonts import build_studio_font_assets  # noqa: E402

CREATOR_ATELIER_MECHANISMS = ("creator-atelier",)

PALETTES: dict[str, dict[str, str]] = {
    "warm-coral": {
        "bg": "#fbf7f1",
        "accent": "#ff3252",
        "accent2": "#0d9488",
        "accent3": "#d97706",
        "ink": "#18181b",
    },
    "matcha-cream": {
        "bg": "#f7f9f4",
        "accent": "#10b981",
        "accent2": "#0284c7",
        "accent3": "#f59e0b",
        "ink": "#14261c",
    },
    "apricot-ink": {
        "bg": "#fdf6ee",
        "accent": "#ea580c",
        "accent2": "#2563eb",
        "accent3": "#059669",
        "ink": "#1c1917",
    },
}


def _render_html(payload: dict[str, Any], pal: dict[str, str], font_css: str, font_loader_html: str) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False)
    w, h, fps, dur = payload["width"], payload["height"], payload["fps"], payload["duration"]
    brand = payload["brand"]
    logo_html = (
        f'<img src="{html_lib.escape(brand["logo"])}" style="width:36px;height:36px;border-radius:10px;object-fit:cover;box-shadow:0 6px 16px rgba(255,50,82,0.28);" />'
        if brand.get("logo") else ""
    )
    fin_logo_html = (
        f'<div id="fin-icon" style="width:164px;height:164px;border-radius:38px;overflow:hidden;box-shadow:0 26px 70px rgba(255,50,82,0.34),0 0 0 6px #fff;"><img src="{html_lib.escape(brand["logo"])}" style="width:100%;height:100%;object-fit:cover;display:block;" /></div>'
        if brand.get("logo") else '<div id="fin-icon" style="height:10px;"></div>'
    )

    op_cards = payload["opener"].get("cards", [])[:4]
    op_pos = [
        "left:66px;top:330px;width:330px;height:440px;z-index:16;",
        "left:375px;top:292px;width:330px;height:440px;z-index:20;",
        "right:66px;top:340px;width:330px;height:440px;z-index:18;",
        "left:375px;top:545px;width:330px;height:440px;z-index:24;box-shadow:0 34px 86px rgba(24,24,27,0.28);",
    ]
    op_cards_html = "".join(
        f'<div class="note-sheet" id="a1-c{i}" style="{op_pos[i]}"><img src="{html_lib.escape(src)}" /></div>'
        for i, src in enumerate(op_cards) if src
    )
    op_callouts = payload["opener"].get("callouts", [])[:3]
    op_colors = [("#ff3252", "#ffffff", "hz-ink", "left"), ("#10b981", "#ffffff", "hz-teal", "center"), ("#f59e0b", "#18181b", "hz-amber", "right")]
    op_callouts_html = "".join(
        f'<div id="a1-d{i}" style="text-align:{op_colors[i][3]};"><div class="tape" style="background:{op_colors[i][0]};color:{op_colors[i][1]};font-size:15px;"><span>{html_lib.escape(c.get("tag",""))}</span></div><div class="display {op_colors[i][2]}" style="margin-top:8px;font-size:40px;font-style:italic;">{html_lib.escape(c.get("title",""))}</div></div>'
        for i, c in enumerate(op_callouts)
    )

    w_tags = payload["workspaceDemo"].get("callouts", [])[:3]
    w_tags_html = "".join(
        f'<div id="a3-tag{i}" style="text-align:{op_colors[i][3]};"><div class="tape" style="background:{op_colors[i][0]};color:{op_colors[i][1]};font-size:15px;"><span>{html_lib.escape(c.get("tag",""))}</span></div><div class="display {op_colors[i][2]}" style="margin-top:8px;font-size:36px;font-style:italic;">{html_lib.escape(c.get("title",""))}</div></div>'
        for i, c in enumerate(w_tags)
    )

    dev_steps = payload["devicePreviewDemo"].get("steps", [])[:4]
    dev_steps_html = ""
    for i, st in enumerate(dev_steps):
        if i > 0:
            dev_steps_html += '<div class="display" style="font-size:34px;color:#d4d4d8;">→</div>'
        dev_steps_html += (
            f'<div class="dev-step" id="dev-s{i}">'
            f'<div class="tape" id="dev-s{i}-t" style="background:#ece6dc;color:#71717a;font-size:16px;"><span>{html_lib.escape(st.get("kicker",""))}</span></div>'
            f'<div class="display" id="dev-s{i}-l" style="font-size:38px;font-style:italic;color:#a1a1aa;">{html_lib.escape(st.get("label",""))}</div>'
            f'</div>'
        )

    fin = payload["finale"]
    fin_chips = "".join(
        f'<div class="tape" style="background:{["#ffe4e6","#d1fae5","#fef3c7"][i%3]};color:{["#be123c","#065f46","#92400e"][i%3]};font-size:20px;"><span>{html_lib.escape(c)}</span></div>'
        for i, c in enumerate(fin.get("chips", [])[:3])
    )
    formula = payload.get("formula") or {"leftNum": "6", "leftTitle": "种模块化结构", "leftSub": "按内容自动匹配", "rightNum": "HTML", "rightTitle": "原生直出高清图", "rightSub": "字迹锐利不糊字"}

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{html_lib.escape(brand["name"])} — Creator Atelier</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden; background: {pal["bg"]};
    font-family: var(--font-sans, "Noto Sans SC", "PingFang SC", sans-serif);
    color: {pal["ink"]}; -webkit-font-smoothing: antialiased; user-select: none;
  }}
  .display {{ font-family: var(--font-display, "Smiley Sans", "Noto Sans SC", sans-serif); }}
  .mono    {{ font-family: var(--font-mono, "Space Grotesk", "Barlow Condensed", monospace); font-variant-numeric: tabular-nums; }}
  #stage {{
    position: relative; width: {w}px; height: {h}px; overflow: hidden;
    background:
      radial-gradient(ellipse 68% 42% at 14% 16%, rgba(255,50,82,0.10) 0%, transparent 70%),
      radial-gradient(ellipse 65% 44% at 88% 24%, rgba(110,214,180,0.16) 0%, transparent 72%),
      radial-gradient(ellipse 70% 44% at 52% 88%, rgba(255,209,102,0.16) 0%, transparent 72%),
      {pal["bg"]};
    perspective: 1500px;
  }}
  #dot-grid {{ position:absolute; inset:0; z-index:1; pointer-events:none; background-image:radial-gradient(rgba(24,24,27,0.11) 1.4px, transparent 1.4px); background-size:32px 32px; }}
  .scene {{ position:absolute; inset:0; z-index:10; opacity:0; pointer-events:none; overflow:hidden; }}
  .hz-coral {{ background:linear-gradient(180deg,#ff4d6d 0%,#e11d48 68%,#be123c 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter:drop-shadow(0 5px 0 rgba(255,214,165,0.92)); }}
  .hz-ink {{ color:{pal["ink"]}; text-shadow:4px 5px 0 rgba(255,209,102,0.72); }}
  .hz-teal {{ background:linear-gradient(180deg,#0d9488 0%,#0f766e 72%,#115e59 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter:drop-shadow(0 5px 0 rgba(167,243,208,0.92)); }}
  .hz-amber {{ background:linear-gradient(180deg,#f59e0b 0%,#d97706 72%,#b45309 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter:drop-shadow(0 5px 0 rgba(254,240,138,0.95)); }}
  .hz-ghost {{ font-family:var(--font-mono,"Space Grotesk",sans-serif); font-weight:900; font-style:italic; line-height:0.88; color:transparent; -webkit-text-stroke:2.5px rgba(24,24,27,0.11); pointer-events:none; }}
  .tape {{ display:inline-block; padding:6px 20px; transform:skewX(-12deg); font-weight:900; letter-spacing:0.06em; box-shadow:5px 5px 0 rgba(24,24,27,0.16); }}
  .tape > span {{ display:inline-block; transform:skewX(12deg); }}
  .brush {{ height:8px; border-radius:5px; transform:skewX(-22deg); margin-top:8px; }}
  .note-sheet {{ position:absolute; border-radius:18px; overflow:hidden; background:#fff; box-shadow:0 26px 64px rgba(24,24,27,0.18), 0 0 0 1px rgba(24,24,27,0.07); }}
  .note-sheet img {{ width:100%; height:100%; object-fit:fill; display:block; }}
  .live-stage-box {{ position:absolute; left:48px; top:274px; width:984px; height:728px; border-radius:24px; overflow:hidden; background:#fff; box-shadow:0 34px 90px rgba(24,24,27,0.22), 0 0 0 1.5px rgba(24,24,27,0.09); }}
  .live-stage-box canvas {{ width:100%; height:100%; display:block; }}
  #top-bar {{ position:absolute; left:44px; right:44px; top:34px; z-index:70; display:flex; align-items:center; justify-content:space-between; }}
  .brand-sig {{ display:flex; align-items:center; gap:12px; }}
  .issue-tag {{ font-size:15px; font-weight:900; color:{pal["accent"]}; letter-spacing:0.14em; display:flex; align-items:center; gap:8px; }}
  .live-dot {{ width:10px; height:10px; border-radius:50%; background:{pal["accent"]}; }}
  #act-head {{ position:absolute; left:40px; right:40px; top:96px; z-index:68; text-align:center; pointer-events:none; }}
  #act-title {{ margin-top:8px; font-size:64px; font-style:italic; line-height:1.08; }}
  .dev-step {{ display:flex; flex-direction:column; align-items:center; gap:6px; }}
  #fx-canvas {{ position:absolute; inset:0; width:{w}px; height:{h}px; z-index:56; pointer-events:none; }}
  #sub-wrap {{ position:absolute; left:44px; right:44px; bottom:72px; z-index:90; text-align:center; pointer-events:none; }}
  #sub-text {{ display:inline-block; max-width:960px; color:#fff; font-size:39px; font-weight:900; line-height:1.36; -webkit-text-stroke:8px rgba(24,24,27,0.94); paint-order:stroke fill; text-shadow:0 8px 24px rgba(24,24,27,0.34); }}
</style>
</head>
<body>
<div id="stage-root" data-width="{w}" data-height="{h}" data-fps="{fps}" data-duration="{dur:.3f}">
<div id="stage">
  <div id="dot-grid"></div>

  <!-- ACT 1: FANNED 3:4 CARD DECK -->
  <div id="sc-0" class="scene">
    <div class="hz-ghost" style="position:absolute;left:36px;top:248px;font-size:172px;-webkit-text-stroke-color:rgba(255,50,82,0.10);">STUDIO</div>
    {op_cards_html}
    <div style="position:absolute;left:48px;right:48px;top:1032px;z-index:30;display:flex;justify-content:space-between;align-items:flex-end;">{op_callouts_html}</div>
  </div>

  <!-- ACT 2: MULTI-TRACK REAL SPREAD SHOWCASE -->
  <div id="sc-1" class="scene">
    <div id="a2-track-head" style="position:absolute;left:54px;top:268px;right:54px;z-index:26;display:flex;align-items:flex-end;justify-content:space-between;">
      <div>
        <div class="hz-ghost" id="a2-ghost-num" style="position:absolute;left:-14px;top:-38px;font-size:132px;-webkit-text-stroke-color:rgba(255,50,82,0.14);">01</div>
        <div class="tape" id="a2-tape" style="background:#ff3252;color:#fff;font-size:17px;"><span id="a2-tape-txt">TRACK 01</span></div>
        <div class="display hz-coral" id="a2-track-name" style="margin-top:8px;font-size:56px;font-style:italic;line-height:1.05;"></div>
      </div>
      <div style="text-align:right;padding-bottom:6px;">
        <div id="a2-track-sub" style="font-size:21px;font-weight:900;color:#27272a;"></div>
        <div class="brush" id="a2-brush" style="width:240px;margin-left:auto;background:linear-gradient(270deg,#ff3252,#fbbf24);"></div>
      </div>
    </div>
    <div class="note-sheet" id="a2-p-left" style="left:42px;top:492px;width:336px;height:448px;z-index:16;"><img id="img-a2-l" /></div>
    <div class="note-sheet" id="a2-p-right" style="right:42px;top:492px;width:336px;height:448px;z-index:16;"><img id="img-a2-r" /></div>
    <div class="note-sheet" id="a2-p-center" style="left:330px;top:432px;width:420px;height:560px;z-index:24;box-shadow:0 36px 92px rgba(24,24,27,0.26);"><img id="img-a2-c" /></div>
    <div style="position:absolute;left:54px;right:54px;top:1032px;z-index:28;display:flex;align-items:center;justify-content:space-between;">
      <div style="display:flex;align-items:baseline;gap:12px;">
        <span class="mono hz-coral" style="font-size:72px;font-weight:900;font-style:italic;line-height:0.9;">{html_lib.escape(str(formula["leftNum"]))}</span>
        <div><div class="display" style="font-size:30px;color:#18181b;">{html_lib.escape(formula["leftTitle"])}</div><div style="font-size:16px;font-weight:700;color:#52525b;">{html_lib.escape(formula["leftSub"])}</div></div>
      </div>
      <div class="display" style="font-size:44px;color:#d4d4d8;font-style:italic;">×</div>
      <div style="display:flex;align-items:baseline;gap:12px;">
        <span class="mono hz-teal" style="font-size:72px;font-weight:900;font-style:italic;line-height:0.9;">{html_lib.escape(str(formula["rightNum"]))}</span>
        <div><div class="display" style="font-size:30px;color:#18181b;">{html_lib.escape(formula["rightTitle"])}</div><div style="font-size:16px;font-weight:700;color:#52525b;">{html_lib.escape(formula["rightSub"])}</div></div>
      </div>
    </div>
  </div>

  <!-- ACT 3: 2D-CANVAS LIVE WORKSPACE DEMO -->
  <div id="sc-2" class="scene">
    <div class="live-stage-box" id="a3-live-box"><canvas id="cv-a3-work" width="984" height="728"></canvas></div>
    <div style="position:absolute;left:52px;right:52px;top:1036px;z-index:28;display:flex;justify-content:space-between;align-items:flex-start;">{w_tags_html}</div>
  </div>

  <!-- ACT 4: 2D-CANVAS LIVE MULTI-DEVICE SWITCHING DEMO -->
  <div id="sc-3" class="scene">
    <div class="live-stage-box" id="a4-live-box"><canvas id="cv-a4-dev" width="984" height="728"></canvas></div>
    <div style="position:absolute;left:56px;right:56px;top:1036px;z-index:28;display:flex;justify-content:space-between;align-items:center;">{dev_steps_html}</div>
  </div>

  <!-- ACT 5: BRIGHT EDITORIAL FINALE -->
  <div id="sc-4" class="scene">
    <div id="finale-lockup" style="position:absolute;left:56px;right:56px;top:50%;transform:translateY(-52%) scale(0.92);z-index:35;text-align:center;display:flex;flex-direction:column;align-items:center;">
      {fin_logo_html}
      <div class="tape" style="margin-top:30px;background:#18181b;color:#fde68a;font-size:17px;"><span>{html_lib.escape(brand.get("kicker","CREATOR STUDIO"))}</span></div>
      <div class="display hz-coral" style="margin-top:18px;font-size:82px;font-style:italic;line-height:1.06;">{html_lib.escape(brand["name"])}</div>
      <div style="margin-top:16px;font-size:28px;font-weight:900;color:#27272a;">{html_lib.escape(fin.get("tagline",""))}</div>
      <div style="margin-top:34px;display:flex;gap:18px;flex-wrap:wrap;justify-content:center;">{fin_chips}</div>
      <div class="tape" style="margin-top:44px;padding:22px 54px;background:linear-gradient(135deg,#ff3252,#e11d48);color:#fff;font-size:32px;box-shadow:8px 8px 0 #18181b;"><span>{html_lib.escape(fin.get("cta",""))}</span></div>
    </div>
  </div>

  <canvas id="fx-canvas" width="{w}" height="{h}"></canvas>
  <div id="top-bar">
    <div class="brand-sig">{logo_html}<span class="display" style="font-size:25px;font-style:italic;color:{pal["ink"]};">{html_lib.escape(brand["name"])}</span></div>
    <div class="issue-tag mono"><span class="live-dot" id="live-dot"></span><span>CREATOR ATELIER · 3:4</span></div>
  </div>
  <div id="act-head">
    <div class="tape" id="act-kicker-tape" style="background:#18181b;color:#fde68a;font-size:14px;padding:5px 16px;"><span id="act-kicker" class="mono"></span></div>
    <div id="act-title" class="display hz-coral"></div>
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
const easeOut = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const backOut = (x) => {{ const t = clamp(x, 0, 1); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); }};

const seqImgCache = {{}};
const cvLastSrc = {{}};
async function loadIm(src) {{
  if (!src) return null;
  if (seqImgCache[src]) return seqImgCache[src];
  const im = await new Promise((res) => {{
    const el = new Image();
    el.onload = () => res(el);
    el.onerror = () => res(null);
    el.src = src;
  }});
  if (im) seqImgCache[src] = im;
  return im;
}}
async function drawSeq(cvId, media, normP) {{
  if (!media || !media.frames || !media.frames.length) return;
  const src = media.frames[clamp(Math.floor(normP * (media.frames.length - 1)), 0, media.frames.length - 1)];
  if (cvLastSrc[cvId] === src) return;
  const cv = $(cvId);
  const im = await loadIm(src);
  if (cv && im && im.naturalWidth > 0) {{
    cv.getContext("2d").drawImage(im, 0, 0, cv.width, cv.height);
    cvLastSrc[cvId] = src;
  }}
}}
const domImgCache = {{}};
async function setDomImg(id, src) {{
  if (!src || domImgCache[id] === src) return;
  const el = $(id);
  if (!el) return;
  await loadIm(src);
  el.src = src;
  domImgCache[id] = src;
}}

window.__mediaReady = Promise.all([
  D.brand.logo,
  ...(D.opener.cards || []),
  ...(D.tracks || []).flatMap((tr) => [tr.centerImage, tr.leftImage, tr.rightImage]),
  D.workspaceDemo.media && D.workspaceDemo.media.src,
  D.devicePreviewDemo.media && D.devicePreviewDemo.media.src,
].filter(Boolean).map(loadIm));

const fxCanvas = $("fx-canvas");
const ctx = fxCanvas.getContext("2d");
const DOTS = Array.from({{ length: 24 }}, (_, i) => ({{
  x: ((i * 213.7) % 1040) + 20, y0: ((i * 297.1) % 1380) + 30,
  spd: 24 + (i % 5) * 12, sz: 4 + (i % 3) * 2.5,
  col: i % 3 === 0 ? "rgba(255,50,82,0.28)" : (i % 3 === 1 ? "rgba(16,185,129,0.28)" : "rgba(245,158,11,0.32)"),
  ph: i * 1.1, star: i % 4 === 0,
}}));

function drawFX(t, beatHit) {{
  ctx.clearRect(0, 0, D.width, D.height);
  for (const d of DOTS) {{
    const y = (d.y0 - t * d.spd) % D.height;
    const yy = y < -20 ? y + D.height : y;
    const xx = d.x + Math.sin(t * 1.4 + d.ph) * 18;
    ctx.fillStyle = d.col;
    if (d.star) {{
      const r = d.sz * (1.2 + beatHit * 0.25);
      ctx.save(); ctx.translate(xx, yy); ctx.rotate(t * 0.6 + d.ph);
      ctx.fillRect(-r, -2, r * 2, 4); ctx.fillRect(-2, -r, 4, r * 2);
      ctx.restore();
    }} else {{
      ctx.beginPath(); ctx.arc(xx, yy, d.sz, 0, Math.PI * 2); ctx.fill();
    }}
  }}
  const prog = clamp(t / D.duration, 0, 1);
  ctx.fillStyle = "rgba(24,24,27,0.08)";
  ctx.fillRect(44, D.height - 20, D.width - 88, 6);
  const g = ctx.createLinearGradient(44, 0, D.width - 44, 0);
  g.addColorStop(0, "#ff3252"); g.addColorStop(0.5, "#f59e0b"); g.addColorStop(1, "#10b981");
  ctx.fillStyle = g;
  ctx.fillRect(44, D.height - 20, (D.width - 88) * prog, 6);
}}

const scenes = [0,1,2,3,4].map((i) => $(`sc-${{i}}`));
window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);
  const beatHit = Math.exp(-((t % (60 / D.bpm)) / (60 / D.bpm)) * 5.0);
  $("live-dot").style.transform = `scale(${{(0.88 + beatHit * 0.36).toFixed(3)}})`;

  let actIdx = 0;
  for (let i = 0; i < D.acts.length; i++) if (t >= D.acts[i].start) actIdx = i;
  const act = D.acts[actIdx];
  const localP = clamp((t - act.start) / Math.max(0.1, act.duration), 0, 1);

  $("act-head").style.opacity = actIdx === 4 ? "0" : "1";
  $("act-kicker").textContent = act.kicker || "";
  $("act-title").textContent = act.title || "";
  $("act-title").className = `display ${{act.titleClass || "hz-coral"}}`;

  for (let i = 0; i < 5; i++) {{
    const a = D.acts[i];
    let op = 0;
    if (i === actIdx) op = Math.min(easeOut(clamp((t - a.start) / 0.28, 0, 1)), i < 4 ? clamp((a.end - t) / 0.22, 0, 1) : 1);
    scenes[i].style.opacity = op.toFixed(3);
  }}

  if (actIdx === 0) {{
    const cfgs = [[0,-14,-7,-18],[0.08,0,-1,-8],[0.16,14,7,-14],[0.26,0,0,0]];
    for (let i = 0; i < 4; i++) {{
      const el = $(`a1-c${{i}}`);
      if (!el) continue;
      const [st, dx, rot, dy] = cfgs[i];
      const sp = backOut(clamp((localP - st) / 0.22, 0, 1));
      el.style.opacity = clamp((localP - st) * 14, 0, 1).toFixed(3);
      el.style.transform = `translate(${{(dx*sp).toFixed(1)}}px,${{(dy+(1-sp)*110).toFixed(1)}}px) rotate(${{(rot*sp).toFixed(2)}}deg)`;
    }}
  }} else if (actIdx === 1 && (D.tracks || []).length) {{
    const trs = D.tracks;
    const tIdx = clamp(Math.floor(localP * trs.length), 0, trs.length - 1);
    const subP = clamp(localP * trs.length - tIdx, 0, 1);
    const tr = trs[tIdx];
    $("a2-ghost-num").textContent = tr.num || `0${{tIdx+1}}`;
    $("a2-tape").style.background = tr.color || "#ff3252";
    $("a2-tape-txt").textContent = tr.tape || "";
    $("a2-track-name").textContent = tr.name || "";
    $("a2-track-name").className = `display ${{tr.titleClass || "hz-coral"}}`;
    $("a2-track-sub").textContent = tr.sub || "";
    await Promise.all([setDomImg("img-a2-c", tr.centerImage), setDomImg("img-a2-l", tr.leftImage), setDomImg("img-a2-r", tr.rightImage)]);
    const enter = backOut(clamp(subP / 0.28, 0, 1));
    $("a2-p-center").style.transform = `translateY(${{((1-enter)*65).toFixed(1)}}px) scale(${{(0.90+0.10*enter).toFixed(4)}})`;
    $("a2-p-left").style.transform = `translateX(${{((1-enter)*85).toFixed(1)}}px) rotate(${{lerp(-2,-6.5,enter).toFixed(2)}}deg)`;
    $("a2-p-right").style.transform = `translateX(${{((1-enter)*-85).toFixed(1)}}px) rotate(${{lerp(2,6.5,enter).toFixed(2)}}deg)`;
  }} else if (actIdx === 2) {{
    await drawSeq("cv-a3-work", D.workspaceDemo.media, localP);
    const sp = backOut(clamp(localP / 0.14, 0, 1));
    $("a3-live-box").style.transform = `translateY(${{((1-sp)*40).toFixed(1)}}px) scale(${{(0.96+0.04*sp+beatHit*0.002).toFixed(5)}})`;
  }} else if (actIdx === 3) {{
    await drawSeq("cv-a4-dev", D.devicePreviewDemo.media, localP);
    const sp = backOut(clamp(localP / 0.12, 0, 1));
    $("a4-live-box").style.transform = `translateY(${{((1-sp)*40).toFixed(1)}}px) scale(${{(0.96+0.04*sp+beatHit*0.002).toFixed(5)}})`;
    const steps = D.devicePreviewDemo.steps || [];
    steps.forEach((st, i) => {{
      const active = localP >= (st.startP ?? 0) && localP < (st.endP ?? 1.01);
      const tEl = $(`dev-s${{i}}-t`), lEl = $(`dev-s${{i}}-l`), wEl = $(`dev-s${{i}}`);
      if (!tEl || !lEl || !wEl) return;
      const col = st.color || "#ff3252";
      tEl.style.background = active ? col : "#ece6dc";
      tEl.style.color = active ? "#fff" : "#71717a";
      lEl.style.color = active ? col : "#a1a1aa";
      wEl.style.transform = active ? "scale(1.10) translateY(-6px)" : "scale(0.96)";
    }});
  }} else if (actIdx === 4) {{
    const fp = backOut(clamp(localP / 0.24, 0, 1));
    $("finale-lockup").style.opacity = clamp(localP * 4, 0, 1).toFixed(3);
    $("finale-lockup").style.transform = `translateY(-52%) scale(${{(0.86+0.14*fp).toFixed(4)}})`;
  }}

  drawFX(t, beatHit);
  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{ activeSub = sb.text; break; }}
  }}
  $("sub-text").textContent = activeSub;
}};
window.__seek = (t) => window.__seekAsync(t);
window.__seekAsync(0);
</script>
</body>
</html>"""


def compile_creator_atelier(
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
    bpm = float(spec.get("bpm", 118.0))
    pal = PALETTES.get(str(spec.get("palette") or "warm-coral"), PALETTES["warm-coral"])

    def copy_img(raw: str | None, tag: str) -> str:
        p = _resolve_path(raw, spec_dir)
        if p and p.is_file():
            dst = media_dir / f"{tag}{p.suffix.lower()}"
            shutil.copy2(p, dst)
            return f"assets/media/{dst.name}"
        return ""

    brand_in = spec.get("brand") or {}
    brand = {
        "name": str(brand_in.get("name") or "Creator Studio"),
        "kicker": str(brand_in.get("kicker") or "CREATOR ATELIER"),
        "logo": copy_img(brand_in.get("logoImage"), "brand_logo"),
    }

    opener_in = spec.get("opener") or {}
    opener = {
        "cards": [copy_img(c, f"op_card_{i}") for i, c in enumerate((opener_in.get("cards") or [])[:4])],
        "callouts": opener_in.get("callouts") or [],
    }

    tracks_out: list[dict[str, Any]] = []
    for i, tr in enumerate((spec.get("tracks") or [])[:4]):
        tracks_out.append({
            "num": str(tr.get("num") or f"0{i+1}"),
            "tape": str(tr.get("tape") or f"TRACK 0{i+1}"),
            "name": str(tr.get("name") or ""),
            "sub": str(tr.get("sub") or ""),
            "color": str(tr.get("color") or pal["accent"]),
            "titleClass": str(tr.get("titleClass") or "hz-coral"),
            "centerImage": copy_img(tr.get("centerImage"), f"tr_{i}_c"),
            "leftImage": copy_img(tr.get("leftImage"), f"tr_{i}_l"),
            "rightImage": copy_img(tr.get("rightImage"), f"tr_{i}_r"),
        })

    w_in = spec.get("workspaceDemo") or {}
    workspace = {
        "media": _stage_media_source(w_in, "workspace", spec_dir, media_dir),
        "callouts": w_in.get("callouts") or [],
    }
    d_in = spec.get("devicePreviewDemo") or {}
    device_demo = {
        "media": _stage_media_source(d_in, "device", spec_dir, media_dir),
        "steps": d_in.get("steps") or [],
    }
    finale = spec.get("finale") or {"tagline": "", "chips": [], "cta": brand["name"]}
    acts_spec = spec.get("acts") or [
        {"id": "act1", "title": str(opener_in.get("title") or brand["name"]), "kicker": "IDEA TO NOTE", "titleClass": "hz-coral", "spoken": str(opener_in.get("spoken") or "")},
        {"id": "act2", "title": str(spec.get("tracksTitle") or "多赛道模块化排版"), "kicker": "MULTI-TRACK SPREADS", "titleClass": "hz-ink", "spoken": str(spec.get("tracksSpoken") or "")},
        {"id": "act3", "title": str(w_in.get("title") or "图文物料同步交付"), "kicker": "ALL-IN-ONE DELIVERY", "titleClass": "hz-teal", "spoken": str(w_in.get("spoken") or "")},
        {"id": "act4", "title": str(d_in.get("title") or "PC · Pad · 手机实时切换"), "kicker": "MULTI-DEVICE PREVIEW", "titleClass": "hz-coral", "spoken": str(d_in.get("spoken") or "")},
        {"id": "act5", "title": "", "kicker": "TRY IT NOW", "titleClass": "hz-coral", "spoken": str(finale.get("spoken") or "")},
    ]

    tts_texts = [str(a.get("ttsSpoken") or a.get("spoken") or "") for a in acts_spec]
    disp_texts = [str(a.get("spoken") or "") for a in acts_spec]
    voice_gender = str(spec.get("voiceGender") or "female")
    wav_paths: list[Path | None] = [None] * len(acts_spec)
    if tts_mode != "none" and any(t.strip() for t in tts_texts):
        gen = studio_voice.synthesize_studio_edge(tts_texts, voice_dir, voice_gender=voice_gender, rate="+8%")
        wav_paths = [Path(p) if p else None for p in gen]

    acts_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    cursor_t = 0.0
    for a, wp, disp in zip(acts_spec, wav_paths, disp_texts):
        vdur = round(_probe_dur(wp), 3) if wp and wp.is_file() else float(a.get("duration", 5.0))
        pre = float(a.get("prePad", 0.20))
        post = float(a.get("postPad", 0.32))
        dur = round(pre + vdur + post, 3)
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)
        v_start = round(start_t + pre, 3)
        if wp and wp.is_file():
            voice_cues.append({"actId": a.get("id", ""), "voiceStart": v_start, "voiceDur": vdur, "wav": str(wp)})
        if disp.strip():
            sub_beats.extend(_split_subtitle_beats(disp, v_start, vdur))
        acts_tl.append({
            "id": a.get("id", ""),
            "title": str(a.get("title") or ""),
            "kicker": str(a.get("kicker") or ""),
            "titleClass": str(a.get("titleClass") or "hz-coral"),
            "start": start_t,
            "end": end_t,
            "duration": dur,
        })
        cursor_t = end_t

    total_dur = max(4.0, round(cursor_t, 3))
    tracks_dir = STUDIO_ROOT / "assets/music/tracks"
    bgm_path: Path | None = None
    if bgm_arg == "none":
        bgm_path = None
    elif bgm_arg not in ("auto", "default"):
        bgm_path = _resolve_path(bgm_arg, spec_dir)
    elif (tracks_dir / "life-of-riley.mp3").is_file():
        bgm_path = tracks_dir / "life-of-riley.mp3"

    sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_whoosh = sfx_dir / "sfx-whoosh.wav"
    sfx_ding = sfx_dir / "sfx-ding.wav"
    sfx_cues = [(a["start"], sfx_whoosh, 0.26) for a in acts_tl] + [(acts_tl[-1]["start"] + 0.1, sfx_ding, 0.30)]
    bgm_name = _mix_audio(
        out_dir / "assets/audio.wav", total_dur, bgm_path,
        float(spec.get("bgmVolume", 0.18)), float(spec.get("bgmOffset", 2.0)), voice_cues, sfx_cues,
    )

    font_spec = {
        "fontPreset": str(spec.get("fontPreset") or "kinetic-pop"),
        "title": brand["name"],
        "texts": disp_texts + [a["title"] for a in acts_tl] + [tr["name"] for tr in tracks_out] + [finale.get("cta", ""), finale.get("tagline", "")],
    }
    font_css, font_loader_html = build_studio_font_assets(font_spec, out_dir, default_preset="kinetic-pop")

    payload = {
        "duration": total_dur,
        "width": width,
        "height": height,
        "fps": fps,
        "bpm": bpm,
        "brand": brand,
        "opener": opener,
        "tracks": tracks_out,
        "formula": spec.get("formula"),
        "workspaceDemo": workspace,
        "devicePreviewDemo": device_demo,
        "finale": finale,
        "acts": acts_tl,
        "subs": sub_beats,
    }
    (out_dir / "index.html").write_text(_render_html(payload, pal, font_css, font_loader_html), encoding="utf-8")
    tl = {
        "mechanism": "creator-atelier",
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
