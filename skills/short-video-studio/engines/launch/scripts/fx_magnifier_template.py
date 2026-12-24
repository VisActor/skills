#!/usr/bin/env python3
"""General-purpose Dark Kinetic 花字 + True-Optics Magnifier Loupe Cinema Compiler (`fx-magnifier-cinema`).

Distills the full-frame uncropped video + optical magnifier + borderless kinetic 花字 grammar into
a 100% domain-agnostic narrated template for any product, software, data visualization, or motion tool:
- **100% Uncropped Native-Aspect Video/Still Showcase**: Displays 9:16 vertical or 16:9 horizontal
  real product footage (`video` MP4/MOV/GIF auto-extracted to frames, `framesDir`, or static `image`)
  in exact native aspect ratio so headers, KPIs, and edges are NEVER chopped inside a 3:4 canvas.
- **2D-Canvas Deterministic Sequence Playback**: Uses `ctx.drawImage()` on dedicated `<canvas>`
  elements so headless Metal Chromium never freezes or drops frame updates on static-transform layers.
- **True-Optics 430px Circular Magnifier Loupe**: Pinpoint target reticle (`r = R / zoom`) locked onto
  configurable normalized coordinates `(fx, fy)` on the full video, projecting exact circle-to-circle
  external tangent zoom-cone beams into a 430px optical magnifying glass (metallic handle, dual neon
  bezel, rotating ticks, convex specular sheen) magnifying the live playing frame at `1.6x–2.8x`.
- **Zero Plain Thin-Border Cards (Designed Kinetic 花字)**: Metallic gold/cyan/pink/emerald display
  gradients, giant hollow stroke watermark numerals (`01`–`04`, specs), skewed neon ribbons, and
  glowing brush underlines, plus a 36-bar dual-tone bottom equalizer.
- **Chinese Polyphone TTS Safety**: Every act supports optional `ttsSpoken` (phonetic text sent to TTS)
  while keeping `spoken` exact on screen subtitles.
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

import studio_voice  # noqa: E402
from studio_fonts import build_studio_font_assets  # noqa: E402

FX_MAGNIFIER_MECHANISMS = ("fx-magnifier-cinema",)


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
    if p.is_absolute():
        return p if p.exists() else None
    for base in (spec_dir, Path.cwd(), STUDIO_ROOT):
        cand = (base / p).resolve()
        if cand.exists():
            return cand
    return None


def _split_subtitle_beats(spoken: str, v_start: float, vdur: float) -> list[dict[str, Any]]:
    raw = [p.strip() for p in re.split(r"(?<=[。！？；!?，,])", spoken.strip()) if p.strip()]
    merged: list[str] = []
    for seg in raw:
        clean = seg.rstrip("，,。！？；!?")
        if not clean:
            continue
        if merged and len(merged[-1]) + len(clean) <= 14:
            merged[-1] = merged[-1] + "，" + clean
        else:
            merged.append(clean)
    if not merged:
        return []
    weights = [max(2, len(x)) for x in merged]
    tot = sum(weights)
    beats: list[dict[str, Any]] = []
    cur = v_start
    for txt, w in zip(merged, weights):
        dur = vdur * (w / tot)
        beats.append({"start": round(cur, 3), "end": round(cur + dur, 3), "text": txt})
        cur += dur
    return beats


def _stage_media_source(
    item: dict[str, Any],
    key: str,
    spec_dir: Path,
    media_dir: Path,
) -> dict[str, Any]:
    """Stage `framesDir`, `video` (auto-extracted to 10fps JPEGs), or static `image` cleanly."""
    frames_raw = item.get("framesDir")
    video_raw = item.get("video")
    image_raw = item.get("image")

    if frames_raw:
        src_dir = _resolve_path(frames_raw, spec_dir)
        if src_dir and src_dir.is_dir():
            dst_dir = media_dir / f"seq_{key}"
            dst_dir.mkdir(parents=True, exist_ok=True)
            frames = sorted(
                [p for p in src_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
            )
            rel_list: list[str] = []
            for idx, f in enumerate(frames):
                dst_f = dst_dir / f"f_{idx:03d}{f.suffix.lower()}"
                shutil.copy2(f, dst_f)
                rel_list.append(f"assets/media/seq_{key}/{dst_f.name}")
            if rel_list:
                return {"kind": "seq", "frames": rel_list, "src": rel_list[0]}

    if video_raw:
        src_vid = _resolve_path(video_raw, spec_dir)
        if src_vid and src_vid.is_file():
            dst_dir = media_dir / f"seq_{key}"
            dst_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    _bin("ffmpeg"), "-y", "-loglevel", "error",
                    "-i", str(src_vid),
                    "-vf", "fps=10,scale='min(960,iw)':-2",
                    "-q:v", "3",
                    str(dst_dir / "f_%03d.jpg"),
                ],
                check=True,
            )
            frames = sorted(dst_dir.glob("f_*.jpg"))
            if frames:
                rel_list = [f"assets/media/seq_{key}/{f.name}" for f in frames]
                return {"kind": "seq", "frames": rel_list, "src": rel_list[0]}

    if image_raw:
        src_img = _resolve_path(image_raw, spec_dir)
        if src_img and src_img.is_file():
            dst = media_dir / f"img_{key}{src_img.suffix.lower()}"
            shutil.copy2(src_img, dst)
            return {"kind": "img", "frames": [f"assets/media/{dst.name}"], "src": f"assets/media/{dst.name}"}

    return {"kind": "none", "frames": [], "src": ""}


def _mix_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path | None,
    bgm_vol: float,
    bgm_offset: float,
    voice_cues: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> str:
    cmd = [_bin("ffmpeg"), "-y", "-loglevel", "error"]
    idx = 0
    parts: list[str] = []
    labels: list[str] = []

    if bgm_path and bgm_path.is_file():
        cmd += ["-stream_loop", "-1", "-ss", f"{bgm_offset:.2f}", "-i", str(bgm_path)]
        parts.append(
            f"[0:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"equalizer=f=2400:t=q:w=1.4:g=-4,"
            f"afade=t=in:st=0:d=0.25,afade=t=out:st={max(0.0, duration - 1.5):.3f}:d=1.5,volume={bgm_vol:.3f}[bgm]"
        )
        labels.append("[bgm]")
        idx = 1
        bgm_name = bgm_path.name
    else:
        cmd += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        parts.append("[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[bgm]")
        labels.append("[bgm]")
        idx = 1
        bgm_name = "none"

    for vc in voice_cues:
        if vc.get("wav") and Path(vc["wav"]).is_file():
            cmd += ["-i", vc["wav"]]
            ms = int(round(vc["voiceStart"] * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume=1.32[v{idx}]"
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


def _render_html(payload: dict[str, Any], font_css: str, font_loader_html: str) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False)
    w, h, fps, dur = payload["width"], payload["height"], payload["fps"], payload["duration"]
    brand = payload["brand"]
    logo_html = (
        f'<img src="{html_lib.escape(brand["logo"])}" style="width:34px;height:34px;border-radius:9px;object-fit:cover;box-shadow:0 0 18px rgba(245,158,11,0.45);" />'
        if brand.get("logo") else ""
    )
    finale_logo_html = (
        f'<div id="fin-icon-ring" style="width:154px;height:154px;border-radius:34px;padding:10px;background:radial-gradient(circle,#2a200d,#0b0d14);box-shadow:0 0 80px rgba(245,158,11,0.55),0 0 0 2px rgba(251,191,36,0.55);"><img src="{html_lib.escape(brand["logo"])}" style="width:100%;height:100%;border-radius:24px;object-fit:cover;display:block;" /></div>'
        if brand.get("logo") else '<div id="fin-icon-ring" style="height:10px;"></div>'
    )
    opener_stamps = payload["opener"].get("stamps", [])[:4]
    stamp_pos = [
        ("left:24px;top:375px;", "hz-gold", "rgba(251,191,36,0.28)", "linear-gradient(90deg,#f59e0b,transparent)", "left"),
        ("left:24px;top:735px;", "hz-cyan", "rgba(34,211,238,0.28)", "linear-gradient(90deg,#22d3ee,transparent)", "left"),
        ("right:22px;top:435px;text-align:right;", "hz-pink", "rgba(244,114,182,0.28)", "linear-gradient(270deg,#ec4899,transparent)", "right"),
        ("right:22px;top:795px;text-align:right;", "hz-emerald", "rgba(52,211,153,0.28)", "linear-gradient(270deg,#10b981,transparent)", "right"),
    ]
    stamps_html = ""
    for i, st in enumerate(opener_stamps):
        pos_css, cls, gcol, bgrad, align = stamp_pos[i]
        ml = "margin-left:auto;" if align == "right" else ""
        stamps_html += f"""
        <div class="hz-stamp" id="op-st-{i}" style="{pos_css}">
          <div class="hz-ghost" style="font-size:82px;margin-bottom:-34px;-webkit-text-stroke-color:{gcol};">0{i+1}</div>
          <div class="display {cls}" style="font-size:44px;font-style:italic;line-height:1.08;">{html_lib.escape(st.get("title", ""))}</div>
          <div class="hz-brush" style="width:128px;{ml}background:{bgrad};"></div>
          <div style="margin-top:8px;font-size:15px;font-weight:800;color:#cbd5e1;">{html_lib.escape(st.get("sub", ""))}</div>
        </div>"""

    specs_html = ""
    spec_styles = [
        ("top:330px;", "hz-gold", "rgba(251,191,36,0.14)", "#fef08a", "linear-gradient(90deg,#f59e0b,#fbbf24)"),
        ("top:725px;", "hz-cyan", "rgba(34,211,238,0.14)", "#a5f3fc", "linear-gradient(90deg,#06b6d4,#38bdf8)"),
    ]
    for i, sp in enumerate(payload.get("specMetrics", [])[:2]):
        top_css, cls, gcol, unit_c, rbg = spec_styles[i]
        specs_html += f"""
        <div class="hz-giant-block" id="sp-blk-{i}" style="{top_css}">
          <div class="hz-ghost" style="position:absolute;right:0;top:-16px;font-size:108px;-webkit-text-stroke-color:{gcol};">{html_lib.escape(sp.get("ghost", ""))}</div>
          <div style="display:flex;align-items:baseline;gap:10px;">
            <span class="mono {cls}" style="font-size:148px;font-weight:900;font-style:italic;line-height:0.9;">{html_lib.escape(str(sp.get("num", "")))}</span>
            <span class="display" style="font-size:50px;font-style:italic;color:{unit_c};">{html_lib.escape(sp.get("unit", ""))}</span>
          </div>
          <div class="hz-ribbon" style="margin-top:8px;background:{rbg};color:#05060b;font-size:27px;"><span>{html_lib.escape(sp.get("label", ""))}</span></div>
          <div style="margin-top:14px;font-size:19px;font-weight:800;color:#e2e8f0;">{html_lib.escape(sp.get("sub", ""))}</div>
        </div>"""

    cmds_html = ""
    cmd_styles = [
        ("top:295px;", "hz-gold", "rgba(251,191,36,0.18)", "linear-gradient(90deg,#f59e0b,#fbbf24)", "linear-gradient(90deg,#f59e0b,transparent)"),
        ("top:580px;", "hz-cyan", "rgba(34,211,238,0.18)", "linear-gradient(90deg,#06b6d4,#38bdf8)", "linear-gradient(90deg,#22d3ee,transparent)"),
        ("top:865px;", "hz-emerald", "rgba(52,211,153,0.18)", "linear-gradient(90deg,#10b981,#34d399)", "linear-gradient(90deg,#10b981,transparent)"),
    ]
    for i, cm in enumerate(payload["studio"].get("commands", [])[:3]):
        top_css, cls, gcol, rbg, bgrad = cmd_styles[i]
        cmds_html += f"""
        <div class="hz-cmd-row" id="fcmd-{i}" style="{top_css}">
          <div class="hz-ghost" style="position:absolute;right:8px;top:-14px;font-size:112px;-webkit-text-stroke-color:{gcol};">0{i+1}</div>
          <div class="hz-ribbon" style="background:{rbg};color:#05060b;font-size:15px;"><span>{html_lib.escape(cm.get("tag", ""))}</span></div>
          <div class="display {cls}" style="margin-top:10px;font-size:44px;font-style:italic;line-height:1.12;">{html_lib.escape(cm.get("title", ""))}</div>
          <div style="margin-top:8px;font-size:18px;font-weight:700;color:#cbd5e1;">{html_lib.escape(cm.get("sub", ""))}</div>
          <div class="hz-brush" style="width:280px;background:{bgrad};"></div>
        </div>"""

    fin = payload["finale"]
    fin_chips = "".join(
        f'<div class="hz-ribbon" style="background:rgba(245,158,11,0.20);color:#fde68a;font-size:19px;"><span>{html_lib.escape(c)}</span></div>'
        for c in fin.get("chips", [])[:3]
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{html_lib.escape(brand["name"])} — FX Magnifier Cinema</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden; background: #05060b;
    font-family: var(--font-sans, "Noto Sans SC", "PingFang SC", sans-serif);
    color: #ffffff; -webkit-font-smoothing: antialiased; user-select: none;
  }}
  .display {{ font-family: var(--font-display, "Smiley Sans", "Noto Sans SC", sans-serif); }}
  .mono    {{ font-family: var(--font-mono, "Space Grotesk", "Barlow Condensed", monospace); font-variant-numeric: tabular-nums; }}
  #stage {{
    position: relative; width: {w}px; height: {h}px; overflow: hidden;
    background:
      radial-gradient(ellipse 90% 55% at 50% 42%, rgba(28, 38, 68, 0.52) 0%, transparent 72%),
      radial-gradient(ellipse 65% 45% at 80% 72%, rgba(245, 158, 11, 0.12) 0%, transparent 70%),
      #05060b;
    perspective: 1450px;
  }}
  #bg-grid {{
    position: absolute; inset: 0; z-index: 1; pointer-events: none;
    background-image:
      linear-gradient(rgba(148, 163, 184, 0.045) 1px, transparent 1px),
      linear-gradient(90deg, rgba(148, 163, 184, 0.045) 1px, transparent 1px);
    background-size: 54px 54px;
  }}
  .scene {{ position: absolute; inset: 0; z-index: 10; opacity: 0; pointer-events: none; overflow: hidden; }}
  .hz-gold {{ background: linear-gradient(180deg,#fff 10%,#fef08a 54%,#f59e0b 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter: drop-shadow(0 6px 0 rgba(120,53,15,0.65)) drop-shadow(0 0 26px rgba(245,158,11,0.42)); }}
  .hz-cyan {{ background: linear-gradient(180deg,#fff 10%,#a5f3fc 52%,#06b6d4 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter: drop-shadow(0 6px 0 rgba(14,116,144,0.65)) drop-shadow(0 0 26px rgba(34,211,238,0.45)); }}
  .hz-pink {{ background: linear-gradient(180deg,#fff 10%,#fbcfe8 52%,#ec4899 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter: drop-shadow(0 6px 0 rgba(157,23,77,0.65)) drop-shadow(0 0 26px rgba(244,114,182,0.45)); }}
  .hz-emerald {{ background: linear-gradient(180deg,#fff 10%,#a7f3d0 52%,#10b981 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; filter: drop-shadow(0 6px 0 rgba(6,95,70,0.65)) drop-shadow(0 0 26px rgba(52,211,153,0.45)); }}
  .hz-ghost {{ font-family: var(--font-mono, "Space Grotesk", sans-serif); font-weight:900; font-style:italic; line-height:0.9; color:transparent; -webkit-text-stroke:2px rgba(255,255,255,0.20); pointer-events:none; }}
  .hz-ribbon {{ display:inline-block; padding:6px 18px; transform:skewX(-14deg); font-weight:900; letter-spacing:0.08em; box-shadow:6px 6px 0 rgba(0,0,0,0.65); }}
  .hz-ribbon > span {{ display:inline-block; transform:skewX(14deg); }}
  .hz-brush {{ height:7px; border-radius:4px; transform:skewX(-24deg); margin-top:8px; }}
  .full-video-card {{
    position: absolute; z-index: 12; overflow: hidden; border-radius: 20px; background: #070910;
    box-shadow: 0 32px 96px rgba(0,0,0,0.92), 0 0 0 1.5px rgba(255,255,255,0.14), 0 0 54px rgba(34,211,238,0.14);
  }}
  .full-video-card canvas {{ width:100%; height:100%; display:block; }}
  .full-video-card::after {{
    content:""; position:absolute; left:0; right:0; bottom:0; height:50px; z-index:4; pointer-events:none;
    background: linear-gradient(0deg, #070910 56%, rgba(7,9,16,0.72) 78%, transparent 100%);
  }}
  .fv-tag {{ position:absolute; left:16px; bottom:14px; z-index:6; display:inline-flex; align-items:center; gap:8px; font-size:14px; font-weight:900; color:#f8fafc; text-shadow:0 2px 10px rgba(0,0,0,0.95); }}
  .hz-stamp {{ position:absolute; z-index:24; width:215px; }}
  .hz-giant-block {{ position:absolute; right:34px; width:438px; z-index:30; }}
  .hz-cmd-row {{ position:absolute; right:34px; width:452px; z-index:32; padding-left:20px; }}
  #mag-wrap {{ position:absolute; left:0; top:0; z-index:62; opacity:0; pointer-events:none; transform-origin:0 0; }}
  #mag-handle {{
    position:absolute; left:156px; top:156px; width:30px; height:142px; border-radius:15px;
    transform-origin:15px 0; transform:rotate(-42deg) translateY(15px);
    background: linear-gradient(90deg,#1e293b 0%,#64748b 34%,#e2e8f0 52%,#475569 78%,#0f172a 100%);
    box-shadow:0 18px 40px rgba(0,0,0,0.88); z-index:1;
  }}
  #mag-lens {{
    position:absolute; left:-215px; top:-215px; width:430px; height:430px; border-radius:50%; overflow:hidden;
    background:#04060c; z-index:3; border:7px solid #22d3ee;
    box-shadow:0 0 0 3px rgba(10,14,24,0.96), 0 0 0 6px rgba(255,255,255,0.22), 0 32px 96px rgba(0,0,0,0.94);
  }}
  #mag-cv {{ width:430px; height:430px; display:block; filter:contrast(1.08) saturate(1.14) brightness(1.08); }}
  #mag-glass {{
    position:absolute; inset:0; border-radius:50%; pointer-events:none; z-index:6;
    background:
      radial-gradient(circle at 50% 50%, transparent 66%, rgba(5,8,16,0.46) 100%),
      radial-gradient(ellipse 64% 34% at 32% 18%, rgba(255,255,255,0.26) 0%, rgba(255,255,255,0.04) 58%, transparent 72%);
  }}
  #mag-cross {{ position:absolute; inset:14px; border-radius:50%; pointer-events:none; z-index:7; border:1.5px dashed rgba(255,255,255,0.34); }}
  #mag-caption {{ position:absolute; left:0; top:230px; transform:translateX(-50%); z-index:8; display:flex; align-items:center; gap:12px; white-space:nowrap; }}
  #mag-zoom-ribbon {{ padding:6px 14px; transform:skewX(-14deg); background:#22d3ee; color:#04060c; font-size:19px; font-weight:900; box-shadow:5px 5px 0 rgba(0,0,0,0.72); }}
  #mag-zoom-ribbon > span {{ display:inline-block; transform:skewX(14deg); }}
  #mag-label {{ font-size:32px; font-weight:900; font-style:italic; color:#fff; -webkit-text-stroke:5px rgba(5,6,11,0.94); paint-order:stroke fill; }}
  #top-bar {{ position:absolute; left:38px; right:38px; top:30px; z-index:70; display:flex; align-items:center; justify-content:space-between; }}
  .brand-sig {{ display:flex; align-items:center; gap:12px; }}
  .bpm-sig {{ display:flex; align-items:center; gap:10px; font-size:15px; font-weight:900; color:#fde68a; letter-spacing:0.14em; }}
  .rec-dot {{ width:10px; height:10px; border-radius:50%; background:#f59e0b; box-shadow:0 0 16px #f59e0b; }}
  #act-head {{ position:absolute; left:40px; right:40px; top:92px; z-index:68; text-align:center; pointer-events:none; }}
  #act-kicker-rib {{ display:inline-block; padding:4px 16px; transform:skewX(-14deg); background:linear-gradient(90deg,#f59e0b,#fbbf24); color:#05060b; font-size:14px; font-weight:900; letter-spacing:0.16em; box-shadow:5px 5px 0 rgba(0,0,0,0.72); }}
  #act-kicker-rib > span {{ display:inline-block; transform:skewX(14deg); }}
  #act-title {{ margin-top:8px; font-size:64px; font-style:italic; line-height:1.08; }}
  #fx-canvas {{ position:absolute; inset:0; width:{w}px; height:{h}px; z-index:58; pointer-events:none; }}
  #finale-box {{ position:absolute; left:60px; right:60px; top:50%; transform:translateY(-50%) scale(0.92); z-index:68; opacity:0; text-align:center; display:flex; flex-direction:column; align-items:center; }}
  #sub-wrap {{ position:absolute; left:48px; right:48px; bottom:76px; z-index:90; text-align:center; pointer-events:none; }}
  #sub-text {{ display:inline-block; max-width:960px; color:#fff; font-size:40px; font-weight:900; line-height:1.36; -webkit-text-stroke:8px rgba(5,6,10,0.94); paint-order:stroke fill; text-shadow:0 8px 28px rgba(0,0,0,0.92); }}
</style>
</head>
<body>
<div id="stage-root" data-width="{w}" data-height="{h}" data-fps="{fps}" data-duration="{dur:.3f}">
<div id="stage">
  <div id="bg-grid"></div>

  <!-- ACT 1: 100% UNCROPPED CENTER VIDEO + FLOATING 花字 STAMPS -->
  <div id="sc-0" class="scene">
    <div class="full-video-card" id="op-box" style="left:261px;top:242px;width:558px;height:992px;">
      <canvas id="cv-op" width="558" height="992"></canvas>
      <div class="fv-tag"><span style="width:9px;height:9px;border-radius:50%;background:#fb7185;"></span><span>{html_lib.escape(payload["opener"].get("badge", "实机完整画面"))}</span></div>
    </div>
    {stamps_html}
  </div>

  <!-- ACT 2: COMPLETE VIDEO + MONUMENTAL 花字 SPECS -> PINPOINT OPTICAL MAGNIFIER SHOWCASE -->
  <div id="sc-1" class="scene">
    <div class="full-video-card" id="mag-v-box" style="left:44px;top:248px;width:540px;height:960px;">
      <canvas id="cv-mag-v" width="540" height="960"></canvas>
      <div class="fv-tag"><span style="width:9px;height:9px;border-radius:50%;background:#22d3ee;"></span><span id="mag-v-badge">完整实机视频</span></div>
    </div>
    <div class="full-video-card" id="mag-h-box" style="left:36px;top:256px;width:1008px;height:510px;opacity:0;">
      <canvas id="cv-mag-h" width="1008" height="510"></canvas>
      <div class="fv-tag"><span style="width:9px;height:9px;border-radius:50%;background:#f472b6;"></span><span id="mag-h-badge">完整 16:9 画面</span></div>
    </div>
    {specs_html}
    <div id="mag-h-info" style="position:absolute;left:40px;top:830px;width:460px;z-index:30;opacity:0;">
      <div class="hz-ghost" style="font-size:108px;margin-bottom:-44px;-webkit-text-stroke-color:rgba(244,114,182,0.22);">LIVE</div>
      <div class="display hz-pink" id="mag-h-title" style="font-size:60px;font-style:italic;line-height:1.08;">局部特写<br/>细节无死角</div>
      <div class="hz-brush" style="width:260px;background:linear-gradient(90deg,#ec4899,#fbbf24,transparent);"></div>
    </div>
  </div>

  <!-- ACT 3: SPLIT NON-OVERLAPPING STUDIO SHOWCASE + OPEN KINETIC 花字 COMMANDS -->
  <div id="sc-2" class="scene">
    <div class="full-video-card" id="st-v-box" style="left:40px;top:252px;width:526px;height:935px;">
      <canvas id="cv-st-v" width="526" height="935"></canvas>
      <div class="fv-tag"><span style="width:9px;height:9px;border-radius:50%;background:#22d3ee;"></span><span>{html_lib.escape(payload["studio"].get("badge", "完整实机预览"))}</span></div>
    </div>
    {cmds_html}
  </div>

  <!-- ACT 4: GOLDEN KINETIC FINALE -->
  <div id="sc-3" class="scene">
    <div id="finale-box">
      {finale_logo_html}
      <div class="hz-ribbon" style="margin-top:28px;background:linear-gradient(90deg,#f59e0b,#fbbf24);color:#05060b;font-size:16px;"><span>{html_lib.escape(brand.get("kicker", "VISACTOR STUDIO"))}</span></div>
      <div class="display hz-gold" style="margin-top:16px;font-size:84px;font-style:italic;line-height:1.06;">{html_lib.escape(brand["name"])}</div>
      <div style="margin-top:16px;font-size:28px;font-weight:800;color:#e2e8f0;">{html_lib.escape(fin.get("tagline", ""))}</div>
      <div style="margin-top:30px;display:flex;gap:18px;flex-wrap:wrap;justify-content:center;">{fin_chips}</div>
      <div class="hz-ribbon" style="margin-top:44px;padding:20px 52px;background:linear-gradient(135deg,#fbbf24,#f59e0b 52%,#ea580c);color:#05060b;font-size:32px;"><span>{html_lib.escape(fin.get("cta", ""))}</span></div>
    </div>
  </div>

  <!-- GLOBAL TRUE-OPTICS 430px MAGNIFIER LOUPE (2D Canvas rendered!) -->
  <div id="mag-wrap">
    <div id="mag-handle"></div>
    <div id="mag-lens">
      <canvas id="mag-cv" width="430" height="430"></canvas>
      <div id="mag-glass"></div>
      <div id="mag-cross"></div>
    </div>
    <div id="mag-caption">
      <div id="mag-zoom-ribbon" class="mono"><span id="mag-zoom-txt">2.0×</span></div>
      <span id="mag-label" class="display">局部特效放大</span>
    </div>
  </div>

  <canvas id="fx-canvas" width="{w}" height="{h}"></canvas>

  <div id="top-bar">
    <div class="brand-sig">
      {logo_html}
      <span class="display" style="font-size:24px;font-style:italic;color:#fff;">{html_lib.escape(brand["name"])}</span>
    </div>
    <div class="bpm-sig mono"><span class="rec-dot" id="rec-dot"></span><span>{int(payload["bpm"])} BPM · FX STUDIO</span></div>
  </div>

  <div id="act-head">
    <div id="act-kicker-rib" class="mono"><span id="act-kicker">FULL-FRAME SHOWCASE</span></div>
    <div id="act-title" class="display hz-gold">{html_lib.escape(payload["opener"].get("title", brand["name"]))}</div>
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
const easeInOut = (x) => {{ const t = clamp(x, 0, 1); return t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2; }};
const backOut = (x) => {{ const t = clamp(x, 0, 1); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); }};

const imgMap = {{}};
async function loadIm(src) {{
  if (!src) return null;
  if (imgMap[src]) return imgMap[src];
  const im = await new Promise((res) => {{
    const el = new Image();
    el.onload = () => res(el);
    el.onerror = () => res(null);
    el.src = src;
  }});
  if (im) imgMap[src] = im;
  return im;
}}

async function drawMedia(cvId, media, normP) {{
  if (!media || !media.frames || !media.frames.length) return null;
  const idx = clamp(Math.floor(normP * (media.frames.length - 1)), 0, media.frames.length - 1);
  const im = await loadIm(media.frames[idx]);
  const cv = $(cvId);
  if (im && cv) {{
    const c2 = cv.getContext("2d");
    c2.drawImage(im, 0, 0, cv.width, cv.height);
  }}
  return im;
}}

const LENS_R = 215;
const magWrap = $("mag-wrap");
const magLens = $("mag-lens");
const magCv   = $("mag-cv");
const magCtx  = magCv.getContext("2d");
const magZoomRib = $("mag-zoom-ribbon");
const magZoomTxt = $("mag-zoom-txt");
const magLabel = $("mag-label");
const magCross = $("mag-cross");

function renderMagnifier(cfg, t) {{
  if (!cfg || !cfg.im || cfg.opacity <= 0.01) {{
    magWrap.style.opacity = "0";
    return null;
  }}
  const {{ im, box, fx, fy, lx, ly, zoom, color, label, opacity, scale }} = cfg;
  const imgW = box.w * zoom, imgH = box.h * zoom;
  const ox = LENS_R - fx * imgW, oy = LENS_R - fy * imgH;
  magCtx.clearRect(0, 0, 430, 430);
  magCtx.drawImage(im, ox, oy, imgW, imgH);

  magWrap.style.opacity = clamp(opacity, 0, 1).toFixed(3);
  magWrap.style.transform = `translate(${{lx.toFixed(1)}}px, ${{ly.toFixed(1)}}px) scale(${{(scale || 1).toFixed(4)}})`;
  magLens.style.borderColor = color;
  magZoomRib.style.background = color;
  magZoomTxt.textContent = `${{zoom.toFixed(1)}}×`;
  magLabel.textContent = label;
  magCross.style.transform = `rotate(${{(t * 16).toFixed(1)}}deg)`;
  return {{ tx: box.x + fx * box.w, ty: box.y + fy * box.h, tr: LENS_R / zoom, lx, ly, lr: LENS_R * (scale || 1), color, opacity }};
}}

const fxCanvas = $("fx-canvas");
const ctx = fxCanvas.getContext("2d");
const SPARKS = Array.from({{ length: 40 }}, (_, i) => ({{
  x: (i * 197.3) % D.width, y0: (i * 311.7) % D.height,
  spd: 55 + (i % 7) * 26, sz: 1.8 + (i % 4),
  col: i % 3 === 0 ? "#fbbf24" : (i % 3 === 1 ? "#22d3ee" : "#f472b6"), ph: i * 1.3,
}}));

function drawFX(t, beatHit, magInfo) {{
  ctx.clearRect(0, 0, D.width, D.height);
  for (const s of SPARKS) {{
    const y = (s.y0 - t * s.spd) % (D.height + 40);
    const yy = y < -20 ? y + D.height + 40 : y;
    ctx.globalAlpha = clamp(0.24 + 0.45 * (0.5 + 0.5 * Math.sin(t * 5 + s.ph)), 0, 0.85);
    ctx.fillStyle = s.col;
    ctx.beginPath(); ctx.arc(s.x + Math.sin(t * 2 + s.ph) * 20, yy, s.sz, 0, Math.PI * 2); ctx.fill();
  }}
  ctx.globalAlpha = 1;

  if (magInfo && magInfo.opacity > 0.02) {{
    const {{ tx, ty, tr, lx, ly, lr, color, opacity }} = magInfo;
    ctx.save();
    ctx.globalAlpha = opacity;
    const dx = lx - tx, dy = ly - ty, dist = Math.hypot(dx, dy);
    if (dist > Math.abs(lr - tr) + 8) {{
      const base = Math.atan2(dy, dx), phi = Math.acos(clamp((tr - lr) / dist, -0.99, 0.99));
      const a1 = base + phi, a2 = base - phi;
      const p1x = tx + Math.cos(a1) * tr, p1y = ty + Math.sin(a1) * tr;
      const p2x = tx + Math.cos(a2) * tr, p2y = ty + Math.sin(a2) * tr;
      const q1x = lx + Math.cos(a1) * lr, q1y = ly + Math.sin(a1) * lr;
      const q2x = lx + Math.cos(a2) * lr, q2y = ly + Math.sin(a2) * lr;
      const cg = ctx.createLinearGradient(tx, ty, lx, ly);
      cg.addColorStop(0, "rgba(255,255,255,0.20)"); cg.addColorStop(1, "rgba(34,211,238,0.04)");
      ctx.fillStyle = cg;
      ctx.beginPath(); ctx.moveTo(p1x,p1y); ctx.lineTo(q1x,q1y); ctx.lineTo(q2x,q2y); ctx.lineTo(p2x,p2y); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = color; ctx.lineWidth = 2.5; ctx.setLineDash([10, 6]);
      ctx.beginPath(); ctx.moveTo(p1x,p1y); ctx.lineTo(q1x,q1y); ctx.moveTo(p2x,p2y); ctx.lineTo(q2x,q2y); ctx.stroke();
      ctx.setLineDash([]);
    }}
    ctx.strokeStyle = color; ctx.lineWidth = 3.6; ctx.shadowColor = color; ctx.shadowBlur = 18;
    ctx.beginPath(); ctx.arc(tx, ty, tr, 0, Math.PI * 2); ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.save(); ctx.translate(tx, ty); ctx.rotate(-t * 1.4);
    ctx.strokeStyle = "rgba(255,255,255,0.8)"; ctx.lineWidth = 2; ctx.setLineDash([16, 12]);
    ctx.beginPath(); ctx.arc(0, 0, tr + 9 + beatHit * 4, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
    ctx.restore();
  }}

  const nBars = 36, padX = 40, gap = 6;
  const barW = (D.width - padX * 2 - gap * (nBars - 1)) / nBars;
  for (let i = 0; i < nBars; i++) {{
    const dist = Math.abs(i - (nBars - 1) / 2) / (nBars / 2);
    const wave = 0.5 + 0.5 * Math.sin(t * 11.5 + i * 0.65);
    const bh = 8 + (beatHit * 32 + wave * 16) * (1.0 - dist * 0.5);
    const x = padX + i * (barW + gap), y = D.height - 14 - bh;
    ctx.fillStyle = i % 2 === 0 ? "#fbbf24" : "#22d3ee";
    ctx.fillRect(x, y, barW, bh);
  }}
}}

const scenes = [0,1,2,3].map((i) => $(`sc-${{i}}`));
const BOX_V = {{ x: 44, y: 248, w: 540, h: 960 }};
const BOX_H = {{ x: 36, y: 256, w: 1008, h: 510 }};

window.__mediaReady = Promise.all([
  D.brand.logo,
  D.opener.media && D.opener.media.src,
  D.studio.media && D.studio.media.src,
  ...(D.magnifierShowcases || []).map((m) => m.media && m.media.src),
].filter(Boolean).map(loadIm));

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);
  const beatHit = Math.exp(-((t % (60 / D.bpm)) / (60 / D.bpm)) * 5.8);
  $("rec-dot").style.transform = `scale(${{(0.85 + beatHit * 0.45).toFixed(3)}})`;

  let actIdx = 0;
  for (let i = 0; i < D.acts.length; i++) if (t >= D.acts[i].start) actIdx = i;
  const act = D.acts[actIdx];
  const localT = clamp(t - act.start, 0, act.duration);
  const localP = clamp(localT / Math.max(0.1, act.duration), 0, 1);

  $("act-head").style.opacity = actIdx === 3 ? "0" : "1";
  $("act-kicker").textContent = act.kicker || "";
  $("act-title").textContent = act.title || "";
  $("act-title").className = `display ${{act.titleClass || "hz-gold"}}`;

  for (let i = 0; i < 4; i++) {{
    const a = D.acts[i];
    let op = 0;
    if (i === actIdx) {{
      op = Math.min(easeOut(clamp((t - a.start) / 0.24, 0, 1)), i < 3 ? clamp((a.end - t) / 0.18, 0, 1) : 1);
    }}
    scenes[i].style.opacity = op.toFixed(3);
  }}

  let magCfg = null;
  if (actIdx === 0) {{
    await drawMedia("cv-op", D.opener.media, localP);
    $("op-box").style.transform = `scale(${{(0.96 + 0.04 * easeOut(localP * 3) + beatHit * 0.01).toFixed(4)}})`;
    for (let i = 0; i < 4; i++) {{
      const el = $(`op-st-${{i}}`);
      if (!el) continue;
      const p = clamp((localP - (0.08 + i * 0.15)) / 0.18, 0, 1);
      el.style.opacity = clamp(p * 3, 0, 1).toFixed(3);
      el.style.transform = `translateX(${{((1 - backOut(p)) * (i < 2 ? -80 : 80)).toFixed(1)}}px)`;
    }}
  }} else if (actIdx === 1) {{
    const items = D.magnifierShowcases || [];
    const hasSpecs = (D.specMetrics || []).length > 0;
    const specEnd = hasSpecs ? 0.34 : 0.0;
    if (localP < specEnd && items.length) {{
      const p0 = localP / specEnd;
      $("mag-v-box").style.opacity = "1"; $("mag-h-box").style.opacity = "0"; $("mag-h-info").style.opacity = "0";
      await drawMedia("cv-mag-v", items[0].media, p0 * 0.5);
      for (let i = 0; i < 2; i++) {{
        const el = $(`sp-blk-${{i}}`);
        if (el) el.style.opacity = clamp(p0 * 4, 0, 1).toFixed(3);
      }}
    }} else if (items.length) {{
      for (let i = 0; i < 2; i++) {{ const el = $(`sp-blk-${{i}}`); if (el) el.style.opacity = "0"; }}
      const mp = (localP - specEnd) / Math.max(0.01, 1 - specEnd);
      const idx = clamp(Math.floor(mp * items.length), 0, items.length - 1);
      const subP = clamp(mp * items.length - idx, 0, 1);
      const it = items[idx];
      const isH = (it.aspect || "9:16") === "16:9";
      $("mag-v-box").style.opacity = isH ? "0" : "1";
      $("mag-h-box").style.opacity = isH ? "1" : "0";
      $("mag-h-info").style.opacity = isH ? "1" : "0";
      const im = await drawMedia(isH ? "cv-mag-h" : "cv-mag-v", it.media, subP);
      if (isH) {{ $("mag-h-badge").textContent = it.badge || "完整 16:9 画面"; $("mag-h-title").textContent = it.sideTitle || it.label || ""; }}
      else {{ $("mag-v-badge").textContent = it.badge || "完整实机视频"; }}
      magCfg = {{
        im, box: isH ? BOX_H : BOX_V,
        fx: lerp(it.fxStart ?? it.fx ?? 0.55, it.fxEnd ?? it.fx ?? 0.55, easeInOut(subP)),
        fy: lerp(it.fyStart ?? it.fy ?? 0.45, it.fyEnd ?? it.fy ?? 0.45, easeInOut(subP)),
        lx: isH ? 785 : 816, ly: isH ? 1005 : 665,
        zoom: (it.zoom || 2.0) + beatHit * 0.04,
        color: it.color || "#22d3ee", label: it.label || "局部放大",
        opacity: clamp(subP * 6, 0, 1), scale: 0.82 + 0.18 * backOut(clamp(subP / 0.28, 0, 1)),
      }};
    }}
  }} else if (actIdx === 2) {{
    await drawMedia("cv-st-v", D.studio.media, localP);
    for (let i = 0; i < 3; i++) {{
      const el = $(`fcmd-${{i}}`);
      if (!el) continue;
      const p = clamp((localP - (0.08 + i * 0.26)) / 0.20, 0, 1);
      el.style.opacity = clamp(p * 3, 0, 1).toFixed(3);
      el.style.transform = `translateX(${{((1 - backOut(p)) * 130).toFixed(1)}}px)`;
    }}
  }} else if (actIdx === 3) {{
    const fp = backOut(clamp(localP / 0.28, 0, 1));
    $("finale-box").style.opacity = clamp(localP * 4, 0, 1).toFixed(3);
    $("finale-box").style.transform = `translateY(-50%) scale(${{(0.84 + 0.16 * fp).toFixed(4)}})`;
  }}

  const magInfo = renderMagnifier(magCfg, t);
  drawFX(t, beatHit, magInfo);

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


def compile_fx_magnifier_cinema(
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
    bpm = float(spec.get("bpm", 128.0))

    brand_in = spec.get("brand") or {}
    logo_rel = ""
    logo_src = _resolve_path(brand_in.get("logoImage"), spec_dir)
    if logo_src and logo_src.is_file():
        dst = media_dir / f"brand_logo{logo_src.suffix.lower()}"
        shutil.copy2(logo_src, dst)
        logo_rel = f"assets/media/{dst.name}"
    brand = {
        "name": str(brand_in.get("name") or "Product Studio"),
        "kicker": str(brand_in.get("kicker") or "FX MAGNIFIER CINEMA"),
        "logo": logo_rel,
    }

    opener_in = spec.get("opener") or {}
    opener = {
        "title": str(opener_in.get("title") or brand["name"]),
        "kicker": str(opener_in.get("kicker") or "FULL-FRAME SHOWCASE"),
        "badge": str(opener_in.get("badge") or "实机完整画面"),
        "stamps": opener_in.get("stamps") or [],
        "media": _stage_media_source(opener_in, "opener", spec_dir, media_dir),
    }

    mag_out: list[dict[str, Any]] = []
    for i, item in enumerate(spec.get("magnifierShowcases") or []):
        mag_out.append({
            "aspect": str(item.get("aspect") or "9:16"),
            "badge": str(item.get("badge") or "完整实机视频"),
            "sideTitle": str(item.get("sideTitle") or item.get("label") or ""),
            "fx": item.get("fx", 0.55),
            "fy": item.get("fy", 0.45),
            "fxStart": item.get("fxStart"),
            "fxEnd": item.get("fxEnd"),
            "fyStart": item.get("fyStart"),
            "fyEnd": item.get("fyEnd"),
            "zoom": float(item.get("zoom", 2.0)),
            "color": str(item.get("color") or "#22d3ee"),
            "label": str(item.get("label") or f"特写 {i + 1}"),
            "media": _stage_media_source(item, f"mag_{i}", spec_dir, media_dir),
        })

    studio_in = spec.get("studio") or {}
    studio = {
        "title": str(studio_in.get("title") or "灵活微调，一键导出"),
        "kicker": str(studio_in.get("kicker") or "STUDIO CONTROLS"),
        "badge": str(studio_in.get("badge") or "实机完整预览"),
        "commands": studio_in.get("commands") or [],
        "media": _stage_media_source(studio_in, "studio", spec_dir, media_dir),
    }
    finale = spec.get("finale") or {"tagline": "", "chips": [], "cta": brand["name"]}

    acts_spec = spec.get("acts") or [
        {"id": "act1", "title": opener["title"], "kicker": opener["kicker"], "titleClass": "hz-gold", "spoken": opener_in.get("spoken", "")},
        {"id": "act2", "title": str(spec.get("magnifierTitle") or "局部放大，细节直击"), "kicker": "OPTICAL MAGNIFIER", "titleClass": "hz-cyan", "spoken": str(spec.get("magnifierSpoken") or "")},
        {"id": "act3", "title": studio["title"], "kicker": studio["kicker"], "titleClass": "hz-emerald", "spoken": str(studio_in.get("spoken") or "")},
        {"id": "act4", "title": "", "kicker": "TRY IT NOW", "titleClass": "hz-gold", "spoken": str(finale.get("spoken") or "")},
    ]

    tts_texts = [str(a.get("ttsSpoken") or a.get("spoken") or "") for a in acts_spec]
    disp_texts = [str(a.get("spoken") or "") for a in acts_spec]
    voice_gender = str(spec.get("voiceGender") or "male")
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
        post = float(a.get("postPad", 0.35))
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
            "titleClass": str(a.get("titleClass") or "hz-gold"),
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
    elif (tracks_dir / "cutting-edge.mp3").is_file():
        bgm_path = tracks_dir / "cutting-edge.mp3"

    sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_whoosh = sfx_dir / "sfx-whoosh.wav"
    sfx_ding = sfx_dir / "sfx-ding.wav"
    sfx_cues = [(a["start"], sfx_whoosh, 0.30) for a in acts_tl] + [(acts_tl[-1]["start"] + 0.2, sfx_ding, 0.32)]
    bgm_name = _mix_audio(
        out_dir / "assets/audio.wav", total_dur, bgm_path,
        float(spec.get("bgmVolume", 0.22)), float(spec.get("bgmOffset", 0.0)), voice_cues, sfx_cues,
    )

    font_spec = {
        "fontPreset": str(spec.get("fontPreset") or "tech-cinema"),
        "title": brand["name"],
        "texts": disp_texts + [a["title"] for a in acts_tl] + [finale.get("cta", ""), finale.get("tagline", "")],
    }
    font_css, font_loader_html = build_studio_font_assets(font_spec, out_dir, default_preset="tech-cinema")

    payload = {
        "duration": total_dur,
        "width": width,
        "height": height,
        "fps": fps,
        "bpm": bpm,
        "brand": brand,
        "opener": opener,
        "specMetrics": spec.get("specMetrics") or [],
        "magnifierShowcases": mag_out,
        "studio": studio,
        "finale": finale,
        "acts": acts_tl,
        "subs": sub_beats,
    }
    (out_dir / "index.html").write_text(_render_html(payload, font_css, font_loader_html), encoding="utf-8")
    tl = {
        "mechanism": "fx-magnifier-cinema",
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
