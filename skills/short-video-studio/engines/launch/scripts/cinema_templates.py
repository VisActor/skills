#!/usr/bin/env python3
"""Generic 4-Template Cinema & Beat-Flash Product/Repo Promo Compiler for short-video-studio (`engines/launch`).

Supports four distinct, high-craft vertical (3:4 default) film templates:
  1. `eclipse-cinema`      - Obsidian star-warp -> planetary eclipse workspace macro ->
                             ASCII code-matrix laser slashes -> void showcase -> eclipse monolith.
  2. `hardware-3d-reel`    - Tilted agent prompt -> glowing dot pivot -> 3D coral squircle key press ->
                             molten amber NLE studio -> cobalt blue 3D inspector -> exploded 3D UI -> bloom.
  3. `art-style-flash`     - Zero-voiceover 128 BPM beat-synced art-style flash across contrasting chapter
                             worlds -> 0.5-beat hyper-strobe -> quiet obsidian black & white finale.
  4. `kinetic-drop-launch` - Zero-voiceover 120 BPM sneaker/hardware kinetic typography drop: filmstrip +
                             diagonal slash opener -> 4 chapter drops -> chalk-white crimson ring finale.

All templates accept 100% generic JSON specs (any product, GitHub repo, SaaS tool, or skill pack),
support both static images (`image`) and animated frame sequences (`framesDir`), and compile
self-contained HTML + WAV projects ready for deterministic 30fps Playwright rendering.
"""
from __future__ import annotations

import html as html_lib
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

from beat_flash_templates import (  # noqa: E402
    BEAT_FLASH_MECHANISMS,
    build_art_style_flash_html,
    build_kinetic_drop_html,
    mix_beat_flash_audio,
)
from creator_atelier_template import (  # noqa: E402
    CREATOR_ATELIER_MECHANISMS,
    compile_creator_atelier,
)
from data_physics_template import (  # noqa: E402
    DATA_PHYSICS_MECHANISMS,
    compile_data_physics_cinema,
)
from editorial_explainer_template import (  # noqa: E402
    EDITORIAL_EXPLAINER_MECHANISMS,
    compile_editorial_explainer,
)
from editorial_flipbook_template import (  # noqa: E402
    EDITORIAL_FLIPBOOK_MECHANISMS,
    compile_editorial_flipbook,
)
from fx_magnifier_template import (  # noqa: E402
    FX_MAGNIFIER_MECHANISMS,
    compile_fx_magnifier_cinema,
)
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_seek_js  # noqa: E402
from spatial_odyssey_template import (  # noqa: E402
    SPATIAL_ODYSSEY_MECHANISMS,
    compile_spatial_odyssey,
)
from story_demo_template import (  # noqa: E402
    STORY_DEMO_MECHANISMS,
    compile_product_story_demo,
)
from studio_fonts import build_studio_font_assets  # noqa: E402

CINEMA_MECHANISMS = (
    ("eclipse-cinema", "hardware-3d-reel")
    + BEAT_FLASH_MECHANISMS
    + STORY_DEMO_MECHANISMS
    + EDITORIAL_EXPLAINER_MECHANISMS
    + DATA_PHYSICS_MECHANISMS
    + EDITORIAL_FLIPBOOK_MECHANISMS
    + SPATIAL_ODYSSEY_MECHANISMS
    + FX_MAGNIFIER_MECHANISMS
    + CREATOR_ATELIER_MECHANISMS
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


def _write_mono_wav(path: Path, samples: list[float], sr: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        buf = bytearray()
        for s in samples:
            v = max(-1.0, min(1.0, s))
            buf += struct.pack("<h", int(v * 32767))
        wf.writeframes(bytes(buf))


def _gen_procedural_sfx(sfx_dir: Path, bed_dur: float = 48.0) -> dict[str, Path]:
    sfx_dir.mkdir(parents=True, exist_ok=True)
    sr = 48000

    # 1. Sub-bass thump (0.55s)
    thump = []
    for i in range(int(sr * 0.55)):
        t = i / sr
        f = 135.0 * math.exp(-t * 9.5) + 38.0
        env = math.exp(-t * 6.8) * min(1.0, t / 0.004)
        click = math.sin(2 * math.pi * 1200 * t) * math.exp(-t * 120) * 0.35
        thump.append(math.sin(2 * math.pi * f * t) * env * 0.85 + click)
    p_thump = sfx_dir / "sub_thump.wav"
    _write_mono_wav(p_thump, thump, sr)

    # 2. Optical laser slash / shimmer whoosh (0.65s)
    slash = []
    seed = 1234567
    for i in range(int(sr * 0.65)):
        t = i / sr
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        noise = (seed / 0x7FFFFFFF) * 2.0 - 1.0
        env = math.sin(min(1.0, t / 0.65) * math.pi) ** 1.4
        sweep = math.sin(2 * math.pi * (420 + 1800 * (t / 0.65)) * t) * 0.25
        sub = math.sin(2 * math.pi * (95 - 45 * t) * t) * 0.45 * math.exp(-t * 4.5)
        slash.append(noise * 0.22 * env + sweep * env + sub)
    p_slash = sfx_dir / "laser_slash.wav"
    _write_mono_wav(p_slash, slash, sr)

    # 3. Mechanical typewriter tick (0.045s)
    tick = []
    for i in range(int(sr * 0.045)):
        t = i / sr
        env = math.exp(-t * 140)
        tick.append((math.sin(2 * math.pi * 2400 * t) * 0.5 + math.sin(2 * math.pi * 4100 * t) * 0.3) * env * 0.55)
    p_tick = sfx_dir / "key_tick.wav"
    _write_mono_wav(p_tick, tick, sr)

    # 4. Crisp ding chime (0.5s)
    ding = []
    for i in range(int(sr * 0.5)):
        t = i / sr
        env = math.exp(-t * 8.5) * min(1.0, t / 0.003)
        ding.append((math.sin(2 * math.pi * 1046.5 * t) * 0.55 + math.sin(2 * math.pi * 1568.0 * t) * 0.28) * env * 0.6)
    p_ding = sfx_dir / "chime_ding.wav"
    _write_mono_wav(p_ding, ding, sr)

    # 5. Dark cinema pulse bed
    bed = []
    bpm = 112.0
    beat_sec = 60.0 / bpm
    for i in range(int(sr * bed_dur)):
        t = i / sr
        chord = 1.0 if (t % 16.0) < 8.0 else (0.8909 if (t % 16.0) < 12.0 else 1.1225)
        pad = (
            math.sin(2 * math.pi * 55.0 * chord * t) * 0.26
            + math.sin(2 * math.pi * 110.0 * chord * t) * 0.14
            + math.sin(2 * math.pi * 164.81 * chord * t + 0.5) * 0.08
            + math.sin(2 * math.pi * 220.0 * chord * t + math.sin(t * 0.6)) * 0.05
        )
        bt = t % beat_sec
        kick = math.sin(2 * math.pi * (95.0 * math.exp(-bt * 18.0) + 46.0) * bt) * math.exp(-bt * 11.0) * 0.24
        ht = (t + beat_sec * 0.5) % beat_sec
        hi = math.sin(2 * math.pi * 6200 * ht) * math.exp(-ht * 95.0) * 0.025
        fade = min(1.0, t / 1.2) * min(1.0, max(0.0, (bed_dur - t) / 1.8))
        bed.append((pad + kick + hi) * fade * 0.72)
    p_bed = sfx_dir / "dark_cinema_bed.wav"
    _write_mono_wav(p_bed, bed, sr)

    narr_sfx = STUDIO_ROOT / "engines/narrative/assets/audio"
    return {
        "thump": p_thump,
        "slash": p_slash,
        "tick": p_tick,
        "ding": p_ding,
        "dark_bed": p_bed,
        "whoosh": narr_sfx / "sfx-whoosh.wav" if (narr_sfx / "sfx-whoosh.wav").is_file() else p_slash,
        "pop": narr_sfx / "sfx-pop.wav" if (narr_sfx / "sfx-pop.wav").is_file() else p_tick,
    }


def _resolve_file(raw: str, spec_dir: Path) -> Path | None:
    if not raw or raw.startswith(("http://", "https://", "data:")):
        return None
    p = Path(raw)
    for cand in ([p] if p.is_absolute() else [spec_dir / p, ENGINE_ROOT / p, STUDIO_ROOT / p]):
        if cand.exists():
            return cand.resolve()
    return None


def _bundle_media(spec: dict[str, Any], spec_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Copy referenced images and frame-sequence directories into `assets/media/`."""
    media_dir = out_dir / "assets/media"
    if media_dir.exists():
        shutil.rmtree(media_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    cloned = json.loads(json.dumps(spec))
    file_cache: dict[str, str] = {}
    seq_cache: dict[str, dict[str, Any]] = {}
    idx = 0

    def copy_img(raw: str) -> str:
        nonlocal idx
        if not raw or raw.startswith(("http://", "https://", "data:")):
            return raw
        if raw in file_cache:
            return file_cache[raw]
        src = _resolve_file(raw, spec_dir)
        if not src or not src.is_file():
            return ""
        idx += 1
        dst_name = f"img-{idx:02d}-{src.stem[:20]}{src.suffix or '.png'}"
        shutil.copy2(src, media_dir / dst_name)
        rel = f"assets/media/{dst_name}"
        file_cache[raw] = rel
        return rel

    def copy_seq(raw: str) -> dict[str, Any] | None:
        nonlocal idx
        if not raw:
            return None
        if raw in seq_cache:
            return seq_cache[raw]
        src = _resolve_file(raw, spec_dir)
        if not src or not src.is_dir():
            return None
        frames = sorted(
            [f for f in src.iterdir() if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
        )
        if not frames:
            return None
        idx += 1
        seq_name = f"seq-{idx:02d}"
        dst_sub = media_dir / seq_name
        dst_sub.mkdir(parents=True, exist_ok=True)
        rels = []
        for fi, fp in enumerate(frames):
            out_name = f"f_{fi:03d}{fp.suffix.lower()}"
            shutil.copy2(fp, dst_sub / out_name)
            rels.append(f"assets/media/{seq_name}/{out_name}")
        info = {"count": len(rels), "frames": rels}
        seq_cache[raw] = info
        return info

    def walk(obj: Any) -> None:
        if isinstance(obj, list):
            for x in obj:
                walk(x)
        elif isinstance(obj, dict):
            if isinstance(obj.get("image"), str):
                obj["image"] = copy_img(obj["image"])
            if isinstance(obj.get("logoImage"), str):
                obj["logoImage"] = copy_img(obj["logoImage"])
            if isinstance(obj.get("iconImage"), str):
                obj["iconImage"] = copy_img(obj["iconImage"])
            if isinstance(obj.get("framesDir"), str):
                seq = copy_seq(obj["framesDir"])
                if seq:
                    obj["_frames"] = seq["frames"]
            if isinstance(obj.get("images"), list):
                obj["images"] = [copy_img(x) for x in obj["images"] if isinstance(x, str)]
            if isinstance(obj.get("thumbs"), list):
                obj["thumbs"] = [copy_img(x) for x in obj["thumbs"] if isinstance(x, str)]
            if isinstance(obj.get("columns"), list):
                obj["columns"] = [
                    [copy_img(x) if isinstance(x, str) else x for x in col] if isinstance(col, list) else col
                    for col in obj["columns"]
                ]
            if isinstance(obj.get("cards"), list):
                obj["cards"] = [copy_img(x) if isinstance(x, str) else x for x in obj["cards"]]
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    walk(v)

    walk(cloned)
    return cloned


def _synth_narration(spec: dict[str, Any], out_dir: Path, tts_mode: str) -> list[dict[str, Any]]:
    raw_lines = spec.get("narration") or []
    if not raw_lines:
        return []
    out: list[dict[str, Any]] = []
    if tts_mode == "none":
        for item in raw_lines:
            out.append({
                "spoken": item.get("spoken", ""),
                "start": float(item.get("start", 0.0)),
                "voiceDur": float(item.get("duration", max(2.2, len(item.get("spoken", "")) * 0.16))),
                "wav": "",
            })
        return out

    import studio_voice  # noqa: E402

    gender = str(spec.get("voiceGender", "male")).lower()
    if gender not in ("male", "female"):
        gender = "male"
    rate = str(spec.get("voiceRate", "+12%" if gender == "male" else "+10%"))
    texts = [str(item.get("spoken", "")) for item in raw_lines]
    vdir = out_dir / "assets/voice"
    vdir.mkdir(parents=True, exist_ok=True)
    paths = studio_voice.synthesize_studio_edge(texts, vdir, voice_gender=gender, rate=rate)
    for item, wav_p in zip(raw_lines, paths):
        d = _probe_dur(Path(wav_p))
        out.append({
            "spoken": str(item.get("spoken", "")),
            "start": float(item.get("start", 0.0)),
            "voiceDur": round(d, 3),
            "wav": str(wav_p),
        })
    return out


def _mix_cinema_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path,
    bgm_vol: float,
    voice_lines: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> None:
    cmd = [_bin("ffmpeg"), "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(bgm_path)]
    idx = 1
    parts = [
        f"[0:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0, duration - 1.4):.3f}:d=1.4,volume={bgm_vol:.3f}[bgm]"
    ]
    labels = ["[bgm]"]

    for ln in voice_lines:
        if ln.get("wav") and Path(ln["wav"]).is_file():
            cmd += ["-i", ln["wav"]]
            ms = int(round(ln["start"] * 1000))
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


def _canvas_dims(spec: dict[str, Any]) -> tuple[int, int]:
    aspect = str(spec.get("aspect", "3:4")).strip()
    dw, dh = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    return int(spec.get("width", dw)), int(spec.get("height", dh))


def _stage_wrapper_css(width: int, height: int, bg: str, font_css: str = "") -> str:
    # Internal logical canvas is 1080x1440 (3:4); smoothly letterbox/scale if user requests another aspect.
    scale = min(width / 1080.0, height / 1440.0)
    ox = (width - 1080.0 * scale) / 2.0
    oy = (height - 1440.0 * scale) / 2.0
    return f"""
  {font_css}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden; background: {bg};
    font-family: var(--font-sans, "Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif);
    -webkit-font-smoothing: antialiased; user-select: none;
  }}
  .display {{ font-family: var(--font-display, "Smiley Sans", "Syne", "Noto Sans SC", sans-serif); }}
  .serif {{ font-family: var(--font-serif, "Noto Serif SC", "Songti SC", Georgia, serif); }}
  #stage-root {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden; background: {bg};
  }}
  #canvas-1080 {{
    position: absolute; left: {ox:.2f}px; top: {oy:.2f}px; width: 1080px; height: 1440px;
    transform: scale({scale:.6f}); transform-origin: top left; overflow: hidden; background: {bg};
  }}
"""


# ============================================================================
# TEMPLATE 1: eclipse-cinema (Obsidian Star-Warp + Planetary Eclipse + Laser Slash)
# ============================================================================
def _build_eclipse_cinema(spec: dict[str, Any], voice_lines: list[dict[str, Any]], duration: float, width: int, height: int, fps: int, out_dir: Path) -> str:
    brand = spec.get("brand") or {}
    brand_name = brand.get("name", "Product Studio")
    brand_tag = brand.get("tagline", "All-in-One Visual & Data Workflow")
    brand_cmd = brand.get("command", "$ npx init product-studio")
    brand_plat = brand.get("platforms", "macOS · Web · CLI · Open Source")
    logo_img = str(brand.get("logoImage") or spec.get("logoImage") or "").strip()
    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="tech-cinema")

    hook = spec.get("hook") or {}
    ws = spec.get("workspace") or {}
    chapters = spec.get("chapters") or [
        {
            "title": "交互工作流演示",
            "subtitle": "Interactive Workflow",
            "items": [{"name": "core-workflow", "desc": "端到端实时交互演示"}],
        }
    ]

    payload = {
        "duration": duration,
        "brand": {"name": brand_name, "tagline": brand_tag, "command": brand_cmd, "platforms": brand_plat},
        "hook": {
            "line1": hook.get("line1", "还在手工拼接页面？"),
            "line2": hook.get("line2", "反复返工耗尽时间"),
            "prefix": hook.get("prefix", "直到装上"),
            "brand": hook.get("brand", brand_name),
        },
        "workspace": {
            "title": ws.get("title", f"{brand_name} Workspace"),
            "sidebarItems": ws.get("sidebarItems", ["+ 新建任务", "⌘ 模块库", "core-engine", "live-preview", "export-kit"]),
            "greeting": ws.get("greeting", "你好，今天要生成什么作品？"),
            "prompt": ws.get("prompt", f"用 {brand_name} 一键生成交互演示与高清成品"),
            "status": ws.get("status", f"{brand_name} · Ready"),
        },
        "chapters": chapters,
        "codeLines": spec.get("codeLines") or [
            f"export const runtime = await resolve('{brand_name}');",
            "pipeline.compile({ deterministic: true, fps: 30, aspect: '3:4' });",
            "stage.mount({ interactive: true, zeroHallucination: true });",
            "for (const mod of workspace.modules()) { yield mod.render(); }",
            f"{brand_cmd}",
        ],
        "subs": [{"spoken": x["spoken"], "start": x["start"], "voiceDur": x["voiceDur"]} for x in voice_lines],
    }

    cta_html = render_cta_bar_html(spec, floating=True, compact=True, bottom_px=34)
    cta_js = render_cta_seek_js("t", f"{max(0.0, duration - 5.2):.2f}")
    title_esc = html_lib.escape(spec.get("title", brand_name))

    ws_logo_html = (
        f'<img src="{html_lib.escape(logo_img)}" style="width:42px;height:42px;border-radius:11px;object-fit:contain;background:#fff;padding:4px;box-shadow:0 4px 16px rgba(0,0,0,0.4);" />'
        if logo_img else ""
    )
    end_logo_html = (
        f'<div style="width:128px;height:128px;border-radius:30px;background:#ffffff;padding:14px;margin-bottom:36px;display:flex;align-items:center;justify-content:center;box-shadow:0 18px 60px rgba(145,180,255,0.28);"><img src="{html_lib.escape(logo_img)}" style="width:100%;height:100%;object-fit:contain;" /></div>'
        if logo_img else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{title_esc}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {_stage_wrapper_css(width, height, "#000000", font_css)}
  {SHORTVIDEO_FX_CSS}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace); }}
  canvas#fx {{ position: absolute; inset: 0; z-index: 2; }}
  .shot {{ position: absolute; inset: 0; z-index: 10; opacity: 0; pointer-events: none; }}
  .eclipse-wrap {{
    position: absolute; left: -340px; right: -340px; bottom: -840px; height: 1040px; border-radius: 50%;
    background: radial-gradient(circle at 50% 48%, #000 62%, #070b14 68%, rgba(180,205,255,0.45) 70.6%, rgba(255,255,255,0.92) 71.1%, transparent 72.2%);
    box-shadow: 0 -26px 110px rgba(145,180,255,0.34), 0 -4px 28px rgba(255,255,255,0.38);
  }}
  .app-win {{
    width: 960px; height: 640px; border-radius: 22px; background: #0b0b0c;
    border: 1px solid rgba(255,255,255,0.13); box-shadow: 0 50px 140px rgba(0,0,0,0.95); overflow: hidden;
  }}
  .app-top {{
    height: 44px; padding: 0 18px; display: flex; align-items: center; gap: 8px;
    border-bottom: 1px solid rgba(255,255,255,0.06); background: #101012;
  }}
  .app-top i {{ width: 10px; height: 10px; border-radius: 50%; background: rgba(255,255,255,0.18); display: inline-block; }}
  .app-body {{ display: flex; height: 596px; }}
  .app-side {{
    width: 220px; background: #111113; border-right: 1px solid rgba(255,255,255,0.06);
    padding: 20px 16px; display: flex; flex-direction: column; gap: 14px; font-size: 14px; color: rgba(255,255,255,0.55);
  }}
  .app-main {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 36px; }}
  .prompt-bar {{
    width: 640px; border-radius: 22px; background: #151517; border: 1px solid rgba(255,255,255,0.16);
    padding: 20px 22px 16px 24px; box-shadow: 0 24px 70px rgba(0,0,0,0.75);
  }}
  .dot-mark {{
    display: inline-grid; grid-template-columns: repeat(4, 1fr); gap: 5px;
    padding: 12px; border-radius: 16px; background: linear-gradient(155deg, #ffffff, #cbd5e1);
    box-shadow: 0 0 50px rgba(255,255,255,0.28);
  }}
  .dot-mark span {{ width: 9px; height: 9px; border-radius: 50%; background: #0a0a0c; display: block; }}
  .laser-slash {{
    position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); width: 920px; height: 3px;
    background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.25) 18%, #ffffff 50%, rgba(255,255,255,0.25) 82%, transparent 100%);
    box-shadow: 0 0 28px 6px rgba(255,255,255,0.55), 0 0 80px 14px rgba(180,210,255,0.35);
  }}
  .void-screen {{
    width: 960px; height: 665px; border-radius: 20px; overflow: hidden; background: #08090c;
    border: 1px solid rgba(255,255,255,0.15); box-shadow: 0 46px 130px rgba(0,0,0,0.92); position: relative;
  }}
  .void-screen img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .fallback-card {{
    width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center;
    background: radial-gradient(circle at 50% 40%, #151c2e 0%, #07090f 85%); padding: 54px; text-align: center;
  }}
  #sub {{
    position: absolute; left: 64px; right: 64px; bottom: 52px; z-index: 80; text-align: center;
    font-size: 31px; font-weight: 600; line-height: 1.38; color: rgba(255,255,255,0.94);
    text-shadow: 0 4px 20px rgba(0,0,0,0.95); pointer-events: none;
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <canvas id="fx" width="1080" height="1440"></canvas>

  <div id="s-hook" class="shot" style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#fff;">
    <div id="hk-1" style="font-size:66px;font-weight:800;letter-spacing:-0.02em;"></div>
    <div id="hk-2" style="margin-top:26px;font-size:40px;font-weight:600;color:rgba(255,255,255,0.68);"></div>
    <div id="hk-rev" style="position:absolute;display:flex;align-items:center;gap:20px;font-size:64px;font-weight:900;opacity:0;">
      <span id="hk-pre" style="color:rgba(255,255,255,0.72);font-weight:600;font-size:46px;"></span>
      <span class="dot-mark" style="padding:9px;border-radius:12px;gap:4px;">
        <span style="width:7px;height:7px;"></span><span style="width:7px;height:7px;"></span><span style="width:7px;height:7px;"></span><span style="width:7px;height:7px;opacity:.25"></span>
        <span style="width:7px;height:7px;"></span><span style="width:7px;height:7px;"></span><span style="width:7px;height:7px;opacity:.55"></span><span style="width:7px;height:7px;opacity:.15"></span>
      </span>
      <span id="hk-brand" class="mono"></span>
    </div>
  </div>

  <div id="s-ws" class="shot" style="color:#fff;">
    <div class="eclipse-wrap"></div>
    <div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;">
      <div id="ws-win" class="app-win">
        <div class="app-top"><i></i><i></i><i></i><span id="ws-title" class="mono" style="margin-left:10px;font-size:13px;color:rgba(255,255,255,0.35);"></span></div>
        <div class="app-body">
          <div id="ws-side" class="app-side"></div>
          <div class="app-main">
            <div style="display:flex;align-items:center;gap:14px;font-size:30px;font-weight:700;margin-bottom:30px;">
              {ws_logo_html}
              <span id="ws-greet" class="display"></span>
            </div>
            <div class="prompt-bar">
              <div id="ws-typed" style="font-size:21px;color:#f8fafc;min-height:34px;font-weight:500;"></div>
              <div style="display:flex;align-items:center;justify-content:space-between;margin-top:18px;padding-top:12px;border-top:1px solid rgba(255,255,255,0.06);">
                <div id="ws-stat" class="mono" style="font-size:13px;color:rgba(255,255,255,0.48);"></div>
                <div id="ws-send" style="width:34px;height:34px;border-radius:50%;background:#e2e8f0;color:#000;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:18px;">↑</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div id="s-laser" class="shot" style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#fff;">
    <div id="ls-bar" class="laser-slash"></div>
    <div style="position:relative;z-index:5;">
      <div id="ls-cn" style="font-size:80px;font-weight:900;letter-spacing:0.04em;text-shadow:0 0 40px rgba(255,255,255,0.45);"></div>
      <div id="ls-en" class="mono" style="margin-top:18px;font-size:24px;letter-spacing:0.12em;color:rgba(255,255,255,0.55);"></div>
    </div>
    <div id="ls-idx" class="mono" style="position:absolute;left:56px;bottom:140px;font-size:18px;color:rgba(255,255,255,0.45);letter-spacing:0.12em;"></div>
  </div>

  <div id="s-show" class="shot" style="color:#fff;">
    <div style="position:absolute;top:148px;left:68px;right:68px;">
      <div id="sh-idx" class="mono" style="font-size:15px;letter-spacing:0.18em;color:rgba(255,255,255,0.42);"></div>
      <div id="sh-title" class="mono" style="font-size:50px;font-weight:800;letter-spacing:-0.03em;margin-top:10px;"></div>
      <div id="sh-sub" style="font-size:24px;color:rgba(255,255,255,0.58);margin-top:8px;"></div>
    </div>
    <div style="position:absolute;left:0;right:0;top:360px;display:flex;justify-content:center;">
      <div id="sh-frame" class="void-screen">
        <img id="sh-img" style="display:none;" />
        <div id="sh-fb" class="fallback-card" style="display:none;">
          <div id="fb-name" class="mono" style="font-size:44px;font-weight:900;color:#fff;"></div>
          <div id="fb-desc" style="font-size:26px;color:#94a3b8;margin-top:18px;max-width:740px;line-height:1.5;"></div>
        </div>
      </div>
    </div>
  </div>

  <div id="s-end" class="shot" style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#fff;">
    <div class="eclipse-wrap" style="bottom:-810px;"></div>
    <div id="end-card" style="position:relative;z-index:5;margin-top:-120px;display:flex;flex-direction:column;align-items:center;">
      {end_logo_html}
      <div id="end-brand" class="display" style="font-size:84px;font-weight:900;letter-spacing:-0.02em;line-height:1;"></div>
      <div id="end-tag" style="font-size:30px;font-weight:600;color:rgba(255,255,255,0.82);margin-top:22px;"></div>
      <div id="end-cmd" class="mono" style="margin-top:34px;padding:14px 28px;border-radius:999px;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.16);font-size:21px;color:#cbd5e1;"></div>
      <div id="end-plat" class="mono" style="margin-top:22px;font-size:17px;color:rgba(255,255,255,0.42);letter-spacing:0.08em;"></div>
    </div>
  </div>

  {cta_html}
  <div id="sub"></div>
</div>
</div>
<script>
const DATA = {json.dumps(payload, ensure_ascii=False)};
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const easeOut = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const easeInOut = x => {{ x = clamp(x, 0, 1); return x < 0.5 ? 4*x*x*x : 1 - Math.pow(-2*x+2, 3)/2; }};
const el = id => document.getElementById(id);

el("hk-1").textContent = DATA.hook.line1;
el("hk-2").textContent = DATA.hook.line2;
el("hk-pre").textContent = DATA.hook.prefix;
el("hk-brand").textContent = DATA.hook.brand;
el("ws-title").textContent = DATA.workspace.title;
el("ws-greet").textContent = DATA.workspace.greeting;
el("ws-stat").textContent = DATA.workspace.status;
el("ws-side").innerHTML = DATA.workspace.sidebarItems.map((s, i) => `<div style="${{i===0?'color:#fff;font-weight:700;':'opacity:.6;'}}">${{s}}</div>`).join("");
el("end-brand").textContent = DATA.brand.name;
el("end-tag").textContent = DATA.brand.tagline;
el("end-cmd").textContent = DATA.brand.command;
el("end-plat").textContent = DATA.brand.platforms;

// Build timeline blocks cleanly from chapters
const HOOK_END = 4.6, WS_END = 10.0, END_START = DATA.duration - 5.4;
const MID_SPAN = Math.max(6.0, END_START - WS_END);
const CH_SPAN = MID_SPAN / Math.max(1, DATA.chapters.length);

const canvas = el("fx"), ctx = canvas.getContext("2d");
const STARS = Array.from({{length: 240}}, (_, i) => ({{
  ang: ((i * 137.508) % 360) * Math.PI / 180, spd: 0.35 + ((i * 73) % 100) / 95, r0: 30 + ((i * 97) % 340), w: 0.7 + (i % 3) * 0.55
}}));

function drawFx(t, inLaser, laserIdx, laserLt) {{
  ctx.clearRect(0, 0, 1080, 1440);
  if (t < HOOK_END + 0.2) {{
    const fade = t < HOOK_END - 0.5 ? 1 : clamp((HOOK_END + 0.2 - t) / 0.7, 0, 1);
    ctx.save(); ctx.translate(540, 720);
    for (const st of STARS) {{
      const dist = (st.r0 + t * 520 * st.spd) % 920;
      const tail = dist * 0.24 * st.spd;
      ctx.strokeStyle = `rgba(255,255,255,${{(clamp(dist/360,0.08,0.78)*fade).toFixed(3)}})`;
      ctx.lineWidth = st.w;
      ctx.beginPath();
      ctx.moveTo(Math.cos(st.ang)*Math.max(8,dist-tail), Math.sin(st.ang)*Math.max(8,dist-tail));
      ctx.lineTo(Math.cos(st.ang)*dist, Math.sin(st.ang)*dist);
      ctx.stroke();
    }}
    ctx.restore();
  }} else if (inLaser) {{
    const alpha = Math.min(clamp(laserLt / 0.2, 0, 1), clamp((2.1 - laserLt) / 0.25, 0, 1));
    ctx.save(); ctx.font = '600 13px "SF Mono", Menlo, monospace';
    const scroll = Math.floor(laserLt * 20);
    const lines = DATA.codeLines;
    for (let row = 0; row < 68; row++) {{
      const y = row * 22;
      const ln = lines[(row + scroll) % lines.length] + "   " + lines[(row * 3 + 1) % lines.length];
      const ra = (0.08 + (1 - Math.abs(y - 720) / 720) * 0.14) * alpha;
      ctx.fillStyle = `rgba(215,228,255,${{ra.toFixed(3)}})`;
      ctx.fillText(ln.slice(0, 118), -10 - ((row * 17) % 90), y);
    }}
    ctx.font = '900 540px "SF Mono", Menlo, monospace'; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.strokeStyle = `rgba(255,255,255,${{(0.06 * alpha).toFixed(3)}})`; ctx.lineWidth = 2;
    ctx.strokeText(String(laserIdx + 1).padStart(2, "0"), 540, 720);
    ctx.restore();
  }}
}}

const SHOTS = ["s-hook","s-ws","s-laser","s-show","s-end"].map(el);
function showShot(i, op = 1) {{ SHOTS.forEach((s, idx) => s.style.opacity = idx === i ? op : 0); }}
let lastImg = "";

window.__seekAsync = async function(t) {{
  let subTxt = "";
  for (const s of DATA.subs) {{ if (t >= s.start && t <= s.start + s.voiceDur + 0.35) {{ subTxt = s.spoken; break; }} }}
  el("sub").textContent = subTxt;
  {cta_js}

  if (t < HOOK_END) {{
    drawFx(t, false, 0, 0);
    showShot(0, 1);
    const swap = clamp((t - 2.35) / 0.55, 0, 1);
    el("hk-1").style.opacity = 1 - swap; el("hk-1").style.filter = `blur(${{(swap*14).toFixed(1)}}px)`;
    el("hk-2").style.opacity = clamp((t - 0.55)/0.5, 0, 1) * (1 - swap);
    const r = easeOut(clamp((t - 2.6) / 0.65, 0, 1));
    el("hk-rev").style.opacity = r; el("hk-rev").style.filter = `blur(${{((1-r)*14).toFixed(1)}}px)`;
  }} else if (t < WS_END) {{
    const lt = t - HOOK_END;
    drawFx(t, false, 0, 0);
    showShot(1, clamp(lt / 0.35, 0, 1));
    const rise = easeOut(clamp(lt / 1.3, 0, 1));
    const zoom = easeInOut(clamp((lt - 1.5) / 1.7, 0, 1));
    const sc = 0.86 + 0.14 * rise + 0.36 * zoom;
    const ty = (1 - rise) * 240 - 45 * zoom;
    const tx = -105 * zoom;
    el("ws-win").style.transform = `translate(${{tx.toFixed(1)}}px, ${{ty.toFixed(1)}}px) scale(${{sc.toFixed(3)}})`;
    const pr = DATA.workspace.prompt;
    const n = Math.floor(clamp((lt - 1.9) / 2.2, 0, 1) * pr.length);
    el("ws-typed").textContent = pr.slice(0, n) + (n < pr.length ? "▍" : "");
    el("ws-send").style.background = lt > 4.4 ? "#38bdf8" : "#e2e8f0";
  }} else if (t < END_START) {{
    const rel = t - WS_END;
    const ci = Math.min(DATA.chapters.length - 1, Math.floor(rel / CH_SPAN));
    const ct = rel - ci * CH_SPAN;
    const ch = DATA.chapters[ci];
    const laserDur = ci === 0 ? 0.0 : Math.min(2.1, CH_SPAN * 0.25);
    if (ct < laserDur) {{
      drawFx(t, true, ci, ct);
      showShot(2, Math.min(clamp(ct / 0.2, 0, 1), clamp((laserDur - ct) / 0.25, 0, 1)));
      el("ls-cn").textContent = ch.title || "";
      el("ls-en").textContent = ch.subtitle || "";
      el("ls-idx").textContent = `0${{ci + 1}} / 0${{DATA.chapters.length}}`;
      el("ls-bar").style.width = `${{(180 + 760 * easeOut(clamp(ct / 0.45, 0, 1))).toFixed(0)}}px`;
    }} else {{
      drawFx(t, false, 0, 0);
      const showT = ct - laserDur;
      const showSpan = Math.max(0.5, CH_SPAN - laserDur);
      showShot(3, Math.min(clamp(showT / 0.3, 0, 1), clamp((showSpan - showT) / 0.3, 0, 1)));
      const items = ch.items && ch.items.length ? ch.items : [{{name: ch.title, desc: ch.subtitle}}];
      const ii = Math.min(items.length - 1, Math.floor((showT / showSpan) * items.length));
      const itSpan = showSpan / items.length;
      const itP = clamp((showT - ii * itSpan) / Math.max(0.1, itSpan), 0, 1);
      const item = items[ii];
      el("sh-idx").textContent = `0${{ci + 1}} / 0${{DATA.chapters.length}} · ${{(ch.subtitle || "SHOWCASE").toUpperCase()}}`;
      el("sh-title").textContent = item.name || "";
      el("sh-sub").textContent = item.desc || "";
      let src = "";
      if (item._frames && item._frames.length) {{
        src = item._frames[Math.min(item._frames.length - 1, Math.floor(itP * (item._frames.length - 1)))];
      }} else if (item.image) {{
        src = item.image;
      }}
      if (src) {{
        el("sh-img").style.display = "block"; el("sh-fb").style.display = "none";
        el("sh-img").style.objectFit = item.fit || "cover";
        if (src !== lastImg) {{ lastImg = src; el("sh-img").src = src; try {{ await el("sh-img").decode(); }} catch (_) {{}} }}
      }} else {{
        el("sh-img").style.display = "none"; el("sh-fb").style.display = "flex";
        el("fb-name").textContent = item.name || ""; el("fb-desc").textContent = item.desc || "";
      }}
      el("sh-frame").style.transform = `scale(${{(0.97 + 0.04 * itP).toFixed(4)}})`;
    }}
  }} else {{
    const lt = t - END_START;
    drawFx(t, false, 0, 0);
    showShot(4, clamp(lt / 0.45, 0, 1));
    const e = easeOut(clamp(lt / 0.85, 0, 1));
    el("end-card").style.transform = `translateY(${{((1 - e) * 36).toFixed(1)}}px) scale(${{(0.94 + 0.06 * e).toFixed(3)}})`;
  }}
}};
window.__seek = t => window.__seekAsync(t);
window.__seekAsync(0);
</script>
</body>
</html>"""


# TEMPLATE 3: hardware-3d-reel (Tactile 3D Coral Key + Silk Ribbons + NLE + Exploded UI)
# ============================================================================
def _build_hardware_3d_reel(spec: dict[str, Any], voice_lines: list[dict[str, Any]], duration: float, width: int, height: int, fps: int, out_dir: Path) -> str:
    brand = spec.get("brand") or {}
    brand_name = brand.get("name", "Product Studio")
    brand_tag = brand.get("tagline", "开源免费 · 全套视觉与交互能力")
    brand_cmd = brand.get("command", "$ npx init product-studio")
    brand_plat = brand.get("platforms", "macOS · Web · CLI · Open Source")
    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="tech-cinema")

    opener = spec.get("opener") or {}
    pivot = spec.get("pivot") or {}
    studio = spec.get("studio") or {}
    focus3d = spec.get("focus3d") or {}
    exploded = spec.get("exploded") or {}
    finale = spec.get("finale") or {}

    payload = {
        "duration": duration,
        "opener": {
            "windowTitle": opener.get("windowTitle", f"{brand_name} 片头"),
            "badge": opener.get("badge", "LIVE REEL"),
            "audioTag": opener.get("audioTag", f"{brand_name}.repo"),
            "question": opener.get("question", f"能让 {brand_name} 跟着鼓点跳起来吗？"),
        },
        "pivot": {"text": pivot.get("text", "那就从这一行命令开始")},
        "studio": {
            "title": studio.get("title", f"{brand_name} Studio"),
            "exportLabel": studio.get("exportLabel", "↑ 导出"),
            "items": studio.get("items") or [{"label": "01 · core-demo"}],
            "thumbs": studio.get("thumbs") or [],
        },
        "focus3d": {
            "inspectorTitle": focus3d.get("inspectorTitle", "屏幕 3D · 实时引擎"),
            "metricLabel": focus3d.get("metricLabel", "MODULES"),
            "metricValue": focus3d.get("metricValue", "12"),
            "items": focus3d.get("items") or [{"url": f"{brand_name} · 3D Live View"}],
        },
        "exploded": {
            "sidebarTitle": exploded.get("sidebarTitle", "多模态素材库"),
            "thumbs": exploded.get("thumbs") or [],
            "items": exploded.get("items") or [{"name": "01 · poster-output", "bg": "#111318"}],
        },
        "finale": {
            "ctaLabel": finale.get("ctaLabel", "↑ 一键安装 · 立即体验"),
            "brand": finale.get("brand", brand_name),
            "tagline": finale.get("tagline", brand_tag),
            "command": finale.get("command", brand_cmd),
            "footer": finale.get("footer", brand_plat),
        },
        "subs": [{"spoken": x["spoken"], "start": x["start"], "voiceDur": x["voiceDur"]} for x in voice_lines],
    }

    cta_html = render_cta_bar_html(spec, floating=True, compact=True, bottom_px=34)
    cta_js = render_cta_seek_js("t", f"{max(0.0, duration - 3.3):.2f}")
    title_esc = html_lib.escape(spec.get("title", brand_name))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{title_esc}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {_stage_wrapper_css(width, height, "#121214", font_css)}
  {SHORTVIDEO_FX_CSS}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace); }}
  canvas#silk {{ position: absolute; inset: 0; z-index: 1; }}
  .scene {{ position: absolute; inset: 0; z-index: 10; opacity: 0; pointer-events: none; perspective: 1650px; transform-style: preserve-3d; }}
  .chat-win {{
    width: 940px; height: 740px; border-radius: 26px; background: #1e1e21;
    border: 1px solid rgba(255,255,255,0.12); box-shadow: 0 50px 130px rgba(0,0,0,0.85);
    overflow: hidden; display: flex; flex-direction: column;
  }}
  .mac-hdr {{
    height: 48px; padding: 0 20px; display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1px solid rgba(255,255,255,0.08); font-size: 16px; color: #d4d4d8; font-weight: 700;
  }}
  .mac-dots {{ display: flex; gap: 8px; }}
  .mac-dots span {{ width: 12px; height: 12px; border-radius: 50%; }}
  .hw-deck {{
    width: 680px; height: 680px; border-radius: 120px; background: linear-gradient(145deg, #2d292a, #171516);
    border: 2px solid rgba(255,255,255,0.14); box-shadow: 0 60px 140px rgba(0,0,0,0.9), inset 0 2px 16px rgba(255,255,255,0.12);
    display: flex; align-items: center; justify-content: center; gap: 42px; transform-style: preserve-3d;
  }}
  .hw-key {{
    width: 440px; height: 440px; border-radius: 96px;
    background: linear-gradient(145deg, #ff7a59 0%, #e85535 55%, #b8321b 100%);
    border: 6px solid rgba(255,215,195,0.82);
    box-shadow: 0 26px 0 #7a1f12, 0 42px 95px rgba(235,85,50,0.72), inset 0 10px 26px rgba(255,255,255,0.52);
    display: flex; align-items: center; justify-content: center;
  }}
  .hw-dot-core {{ width: 146px; height: 146px; border-radius: 50%; background: #fff; box-shadow: 0 0 46px rgba(255,255,255,0.92); }}
  .speaker-dots {{ display: grid; grid-template-columns: repeat(2, 16px); gap: 22px 18px; }}
  .speaker-dots i {{ width: 16px; height: 16px; border-radius: 50%; background: rgba(255,255,255,0.28); display: block; }}
  .nle-shell {{
    width: 990px; height: 920px; border-radius: 26px; overflow: hidden; background: rgba(20,19,22,0.96);
    border: 1.5px solid rgba(255,255,255,0.16); box-shadow: 0 55px 140px rgba(0,0,0,0.88); display: flex; flex-direction: column;
  }}
  .nle-mid {{ flex: 1; display: grid; grid-template-columns: 205px 1fr; overflow: hidden; }}
  .nle-bin {{
    border-right: 1px solid rgba(255,255,255,0.08); padding: 14px;
    display: grid; grid-template-columns: 1fr 1fr; gap: 8px; align-content: start; background: rgba(14,14,17,0.85);
  }}
  .bin-card {{ height: 76px; border-radius: 10px; overflow: hidden; border: 1px solid rgba(255,255,255,0.12); background: #22232b; }}
  .bin-card img {{ width: 100%; height: 100%; object-fit: cover; }}
  .nle-tl {{ height: 210px; border-top: 1px solid rgba(255,255,255,0.08); background: #141417; padding: 16px 20px; position: relative; }}
  .insp-card {{ width: 520px; border-radius: 28px; background: rgba(255,255,255,0.97); color: #18181b; padding: 24px 26px; box-shadow: 0 40px 100px rgba(0,0,0,0.65); }}
  #sub {{
    position: absolute; left: 54px; right: 54px; bottom: 52px; z-index: 90; text-align: center;
    font-size: 34px; font-weight: 900; line-height: 1.35; color: #fff;
    paint-order: stroke fill; -webkit-text-stroke: 7.5px rgba(14,14,18,0.95); pointer-events: none;
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <canvas id="silk" width="1080" height="1440"></canvas>

  <div id="c0" class="scene" style="display:flex;align-items:center;justify-content:center;color:#fff;">
    <div id="c0-win" class="chat-win">
      <div class="mac-hdr">
        <div class="mac-dots"><span style="background:#ef4444;"></span><span style="background:#f59e0b;"></span><span style="background:#22c55e;"></span></div>
        <span id="op-title"></span>
        <span id="op-badge" class="mono" style="font-size:13px;opacity:0.55;"></span>
      </div>
      <div style="flex:1;padding:64px 56px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:28px;">
        <div style="display:inline-flex;align-items:center;gap:16px;padding:14px 24px;border-radius:18px;background:#29292e;border:1px solid rgba(255,255,255,0.1);">
          <div style="width:48px;height:48px;border-radius:12px;background:linear-gradient(135deg,#fb7185,#ea580c);display:flex;align-items:center;justify-content:center;font-size:24px;">≋</div>
          <div>
            <div id="op-tag" class="mono" style="font-size:17px;font-weight:700;color:#f4f4f5;"></div>
            <div style="display:flex;gap:3px;align-items:end;height:18px;margin-top:6px;">
              <span style="width:4px;height:8px;background:#fb923c;border-radius:2px;"></span>
              <span style="width:4px;height:16px;background:#f97316;border-radius:2px;"></span>
              <span style="width:4px;height:11px;background:#fb923c;border-radius:2px;"></span>
              <span style="width:4px;height:18px;background:#f97316;border-radius:2px;"></span>
              <span style="width:4px;height:13px;background:#fb923c;border-radius:2px;"></span>
            </div>
          </div>
        </div>
        <div id="op-q" style="padding:20px 30px;border-radius:22px;background:#2b2b30;font-size:30px;font-weight:700;color:#fff;text-align:center;"></div>
        <div style="width:100%;height:140px;margin-top:24px;border-radius:28px;background:#27272c;border:1px solid rgba(255,255,255,0.1);padding:22px 28px;display:flex;align-items:flex-end;justify-content:space-between;">
          <span style="font-size:28px;color:#71717a;">+</span>
          <span style="width:48px;height:48px;border-radius:50%;background:#e4e4e7;color:#111;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:22px;">↑</span>
        </div>
      </div>
    </div>
  </div>

  <div id="c1" class="scene" style="display:flex;align-items:center;justify-content:center;color:#fff;">
    <div style="display:flex;align-items:center;gap:22px;font-size:64px;font-weight:800;">
      <span id="c1-txt"></span>
      <span id="c1-dot" style="display:inline-block;width:28px;height:28px;border-radius:50%;background:#fff;box-shadow:0 0 28px 10px rgba(249,115,22,0.85),0 0 70px 24px rgba(234,88,12,0.5);"></span>
    </div>
  </div>

  <div id="c2" class="scene" style="display:flex;align-items:center;justify-content:center;">
    <div id="c2-deck" class="hw-deck">
      <div id="c2-key" class="hw-key"><div class="hw-dot-core"></div></div>
      <div class="speaker-dots"><i></i><i></i><i></i><i></i><i></i><i></i></div>
    </div>
    <div id="c2-ring" style="position:absolute;width:360px;height:360px;border-radius:50%;border:6px solid rgba(255,140,95,0.85);opacity:0;"></div>
  </div>

  <div id="c3" class="scene" style="display:flex;align-items:center;justify-content:center;color:#fff;">
    <div id="c3-nle" class="nle-shell">
      <div class="mac-hdr" style="background:#18181b;">
        <div class="mac-dots"><span style="background:#ef4444;"></span><span style="background:#f59e0b;"></span><span style="background:#22c55e;"></span></div>
        <span id="st-title" class="mono"></span>
        <span id="st-exp" style="padding:5px 14px;border-radius:8px;background:#ea580c;color:#fff;font-size:13px;font-weight:800;"></span>
      </div>
      <div class="nle-mid">
        <div id="st-bin" class="nle-bin"></div>
        <div style="padding:20px;display:flex;flex-direction:column;justify-content:center;align-items:center;background:radial-gradient(circle at 50% 45%, rgba(234,88,12,0.22), #111114 78%);">
          <div style="width:100%;height:505px;border-radius:16px;overflow:hidden;border:1.5px solid rgba(255,255,255,0.18);background:#090b10;">
            <img id="c3-img" style="width:100%;height:100%;object-fit:cover;display:none;" />
            <div id="c3-fb" style="width:100%;height:100%;display:none;align-items:center;justify-content:center;font-size:36px;font-weight:900;color:#fed7aa;" class="mono"></div>
          </div>
          <div id="c3-label" class="mono" style="margin-top:14px;font-size:17px;color:#fdba74;font-weight:800;"></div>
        </div>
      </div>
      <div class="nle-tl">
        <div class="mono" style="display:flex;justify-content:space-between;font-size:12px;color:#71717a;margin-bottom:10px;">
          <span>00:00</span><span>00:04</span><span>00:08</span><span>00:12</span><span>00:16</span><span>00:24</span>
        </div>
        <div id="st-clips" style="display:flex;gap:8px;height:52px;"></div>
        <div style="display:flex;gap:8px;height:36px;margin-top:10px;">
          <div style="flex:2;border-radius:8px;background:rgba(52,211,153,0.16);border:1px solid rgba(52,211,153,0.4);padding:7px 10px;font-size:11px;color:#6ee7b7;" class="mono">AUDIO · BPM SYNC</div>
          <div style="flex:1;border-radius:8px;background:rgba(56,189,248,0.16);border:1px solid rgba(56,189,248,0.4);padding:7px 10px;font-size:11px;color:#7dd3fc;" class="mono">3D CAMERA AUTO</div>
        </div>
        <div id="c3-head" style="position:absolute;top:10px;bottom:14px;left:40px;width:3px;background:#fb923c;box-shadow:0 0 14px #f97316;"></div>
      </div>
    </div>
  </div>

  <div id="c4" class="scene" style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px;">
    <div id="c4-win" style="width:940px;border-radius:24px;overflow:hidden;background:#fff;box-shadow:0 50px 130px rgba(0,0,0,0.72);">
      <div class="mac-hdr" style="background:#f8fafc;color:#1e293b;border-bottom:1px solid #e2e8f0;">
        <div class="mac-dots"><span style="background:#ef4444;"></span><span style="background:#f59e0b;"></span><span style="background:#22c55e;"></span></div>
        <span id="c4-url" class="mono"></span>
        <span class="mono" style="font-size:13px;color:#2563eb;">LIVE 3D</span>
      </div>
      <div style="width:940px;height:620px;position:relative;overflow:hidden;background:#0a1628;">
        <img id="c4-img" style="width:100%;height:100%;object-fit:cover;display:none;" />
        <div id="c4-fb" style="width:100%;height:100%;display:none;align-items:center;justify-content:center;color:#93c5fd;font-size:40px;font-weight:900;" class="mono"></div>
      </div>
    </div>
    <div id="c4-insp" class="insp-card">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;">
        <div id="f3-title" style="font-size:24px;font-weight:900;"></div>
        <div style="display:flex;background:#f4f4f5;padding:4px;border-radius:10px;font-size:14px;font-weight:800;">
          <span style="padding:5px 12px;color:#71717a;">自动跟随</span>
          <span style="padding:5px 12px;background:#fff;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,0.08);">实时渲染</span>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;" class="mono">
        <div style="background:#f4f4f5;border-radius:12px;padding:12px 14px;font-size:18px;font-weight:800;"><span style="color:#71717a;">X</span> <span id="c4-rx">6°</span></div>
        <div style="background:#fff7ed;border:2px solid #ea580c;border-radius:12px;padding:12px 14px;font-size:18px;font-weight:900;color:#c2410c;"><span style="color:#ea580c;">Y</span> <span id="c4-ry">-14°</span></div>
        <div style="background:#f4f4f5;border-radius:12px;padding:12px 14px;font-size:18px;font-weight:800;"><span id="f3-ml" style="color:#71717a;"></span> <span id="f3-mv"></span></div>
      </div>
    </div>
  </div>

  <div id="c5" class="scene" style="display:flex;align-items:center;justify-content:center;">
    <div id="c5-left" style="position:absolute;left:54px;top:210px;width:270px;height:860px;border-radius:24px;background:rgba(255,255,255,0.95);color:#18181b;padding:22px;box-shadow:0 45px 110px rgba(0,0,0,0.65);z-index:8;">
      <div id="ex-side-t" style="font-size:20px;font-weight:900;margin-bottom:14px;"></div>
      <div id="ex-thumbs" style="display:grid;grid-template-columns:1fr 1fr;gap:10px;"></div>
    </div>
    <div id="c5-hero" style="position:absolute;right:48px;top:250px;width:700px;height:760px;border-radius:26px;background:#fff;padding:16px;box-shadow:0 55px 140px rgba(0,0,0,0.75);z-index:20;display:flex;flex-direction:column;">
      <div style="display:flex;align-items:center;justify-content:space-between;padding:6px 10px 14px 10px;color:#18181b;">
        <div class="mac-dots"><span style="background:#ef4444;"></span><span style="background:#f59e0b;"></span><span style="background:#22c55e;"></span></div>
        <span id="c5-name" class="mono" style="font-size:16px;font-weight:800;"></span>
      </div>
      <div id="c5-box" style="flex:1;border-radius:18px;overflow:hidden;background:#111;">
        <img id="c5-img" style="width:100%;height:100%;object-fit:contain;display:none;" />
        <div id="c5-fb" style="width:100%;height:100%;display:none;align-items:center;justify-content:center;color:#fff;font-size:38px;font-weight:900;" class="mono"></div>
      </div>
    </div>
  </div>

  <div id="c6" class="scene" style="display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;background:radial-gradient(circle at 50% 45%, #fff7ed 0%, #f1f5f9 65%, #e2e8f0 100%);color:#0f172a;">
    <div id="c6-box" style="display:flex;flex-direction:column;align-items:center;">
      <div id="fn-cta" style="padding:18px 44px;border-radius:24px;background:linear-gradient(135deg,#f97316,#ea580c);color:#fff;font-size:36px;font-weight:900;box-shadow:0 24px 65px rgba(234,88,12,0.45);margin-bottom:44px;"></div>
      <div id="fn-brand" class="mono" style="font-size:82px;font-weight:900;letter-spacing:-0.04em;color:#0f172a;"></div>
      <div id="fn-tag" style="font-size:30px;font-weight:700;color:#475569;margin-top:16px;"></div>
      <div id="fn-cmd" class="mono" style="margin-top:34px;padding:16px 32px;border-radius:18px;background:#0f172a;color:#f8fafc;font-size:23px;font-weight:800;"></div>
      <div id="fn-ft" class="mono" style="margin-top:20px;font-size:16px;color:#64748b;"></div>
    </div>
  </div>

  {cta_html}
  <div id="sub"></div>
</div>
</div>
<script>
const DATA = {json.dumps(payload, ensure_ascii=False)};
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const easeOut = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const el = id => document.getElementById(id);

el("op-title").textContent = DATA.opener.windowTitle;
el("op-badge").textContent = DATA.opener.badge;
el("op-tag").textContent = DATA.opener.audioTag;
el("op-q").textContent = DATA.opener.question;
el("c1-txt").textContent = DATA.pivot.text;
el("st-title").textContent = DATA.studio.title;
el("st-exp").textContent = DATA.studio.exportLabel;
el("f3-title").textContent = "⬡ " + DATA.focus3d.inspectorTitle;
el("f3-ml").textContent = DATA.focus3d.metricLabel;
el("f3-mv").textContent = DATA.focus3d.metricValue;
el("ex-side-t").textContent = DATA.exploded.sidebarTitle;
el("fn-cta").textContent = DATA.finale.ctaLabel;
el("fn-brand").textContent = DATA.finale.brand;
el("fn-tag").textContent = DATA.finale.tagline;
el("fn-cmd").textContent = DATA.finale.command;
el("fn-ft").textContent = DATA.finale.footer;

// Populate studio bin & timeline chips
const binSrcs = DATA.studio.thumbs.length ? DATA.studio.thumbs : DATA.studio.items.map(x => (x._frames && x._frames[0]) || x.image || "").filter(Boolean);
el("st-bin").innerHTML = (binSrcs.length ? binSrcs.slice(0, 10) : ["","","","","",""]).map((s, i) =>
  `<div class="bin-card">${{s ? `<img src="${{s}}"/>` : `<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;font-size:11px;color:#71717a;">0${{i+1}}</div>`}}</div>`
).join("");
el("st-clips").innerHTML = DATA.studio.items.slice(0, 4).map((x, i) =>
  `<div style="flex:1;border-radius:8px;background:${{i===0?'rgba(249,115,22,0.25)':'rgba(255,255,255,0.07)'}};border:1px solid ${{i===0?'#f97316':'rgba(255,255,255,0.15)'}};padding:6px 10px;font-size:12px;font-weight:800;color:${{i===0?'#fed7aa':'#e4e4e7'}};overflow:hidden;white-space:nowrap;">${{x.label || ('Clip ' + (i+1))}}</div>`
).join("");
const exThumbs = DATA.exploded.thumbs.length ? DATA.exploded.thumbs : DATA.exploded.items.map(x => x.image || "").filter(Boolean);
el("ex-thumbs").innerHTML = (exThumbs.length ? exThumbs.slice(0, 6) : ["","","",""]).map((s, i) =>
  s ? `<img src="${{s}}" style="width:100%;height:145px;object-fit:cover;border-radius:12px;" />`
    : `<div style="width:100%;height:145px;border-radius:12px;background:#f4f4f5;display:flex;align-items:center;justify-content:center;font-weight:800;color:#71717a;">0${{i+1}}</div>`
).join("");

const canvas = el("silk"), ctx = canvas.getContext("2d");
function drawSilk(t, palette) {{
  ctx.fillStyle = palette === "blue" ? "#050b1c" : (palette === "dark" ? "#121214" : "#120705");
  ctx.fillRect(0, 0, 1080, 1440);
  if (palette === "dark") return;
  const cols = palette === "blue"
    ? ["rgba(56,189,248,0.48)", "rgba(37,99,235,0.42)", "rgba(147,197,253,0.34)"]
    : ["rgba(249,115,22,0.52)", "rgba(220,38,38,0.40)", "rgba(251,191,36,0.32)"];
  ctx.save();
  for (let i = 0; i < 3; i++) {{
    const grad = ctx.createLinearGradient(0, 0, 1080, 1440);
    grad.addColorStop(0, "transparent"); grad.addColorStop(0.48, cols[i]); grad.addColorStop(1, "transparent");
    ctx.strokeStyle = grad; ctx.lineWidth = 140 + i * 55; ctx.lineCap = "round";
    ctx.beginPath();
    const yb = 320 + i * 360 + Math.sin(t * 1.4 + i) * 70;
    ctx.moveTo(-180, yb + Math.cos(t + i) * 140);
    ctx.bezierCurveTo(260, yb - 240 + Math.sin(t*1.8+i)*110, 780, yb + 260 + Math.cos(t*1.5+i)*110, 1260, yb - 90);
    ctx.stroke();
  }}
  ctx.restore();
}}

const SCENES = ["c0","c1","c2","c3","c4","c5","c6"].map(el);
function showScene(i, op = 1) {{ SCENES.forEach((s, idx) => s.style.opacity = idx === i ? op : 0); }}
let last3 = "", last4 = "";

window.__seekAsync = async function(t) {{
  let subTxt = "";
  for (const s of DATA.subs) {{ if (t >= s.start && t <= s.start + s.voiceDur + 0.35) {{ subTxt = s.spoken; break; }} }}
  el("sub").textContent = subTxt;
  const isEnd = t >= DATA.duration - 3.5;
  el("sub").style.color = isEnd ? "#0f172a" : "#ffffff";
  el("sub").style.webkitTextStroke = isEnd ? "0px transparent" : "7.5px rgba(14,14,18,0.95)";
  {cta_js}

  const d = DATA.duration;
  const T0 = 4.0, T1 = 6.4, T2 = 9.5, T3 = 16.5, T4 = 22.5, T5 = d - 3.5;
  if (t < T0) {{
    drawSilk(t, "dark"); showScene(0, 1);
    el("c0-win").style.transform = `rotateY(${{(-6 + 3*t/T0).toFixed(2)}}deg) rotateX(5deg) scale(${{(0.94 + 0.06*easeOut(clamp(t/0.8,0,1))).toFixed(3)}})`;
  }} else if (t < T1) {{
    const lt = t - T0; drawSilk(t, "dark"); showScene(1, 1);
    el("c1-dot").style.transform = `scale(${{(1 + 0.16*Math.sin(lt*8) + Math.max(0, lt-1.6)*3.5).toFixed(3)}})`;
    el("c1-txt").style.opacity = clamp(1 - (lt - 1.8) / 0.4, 0, 1);
  }} else if (t < T2) {{
    const lt = t - T1; drawSilk(t, "amber"); showScene(2, 1);
    const press = (lt > 1.25 && lt < 1.75) ? Math.sin(((lt - 1.25)/0.5)*Math.PI) : 0;
    el("c2-deck").style.transform = `rotateY(${{(-22+lt*6).toFixed(2)}}deg) rotateX(${{(14-lt*3).toFixed(2)}}deg) scale(${{(1.05+0.12*easeOut(clamp(lt/0.6,0,1))).toFixed(3)}})`;
    el("c2-key").style.transform = `translateZ(${{(-press*44).toFixed(1)}}px) scale(${{(1-press*0.05).toFixed(3)}})`;
    const rp = clamp((lt - 1.35) / 0.9, 0, 1);
    el("c2-ring").style.opacity = rp > 0 ? 1 - rp : 0; el("c2-ring").style.transform = `scale(${{(1+rp*2.8).toFixed(3)}})`;
  }} else if (t < T3) {{
    const lt = t - T2, span = T3 - T2; drawSilk(t, "amber"); showScene(3, 1);
    const items = DATA.studio.items;
    const ii = Math.min(items.length - 1, Math.floor((lt / span) * items.length));
    const itP = clamp((lt - ii * (span / items.length)) / (span / items.length), 0, 1);
    const item = items[ii];
    el("c3-label").textContent = item.label || "";
    let src = (item._frames && item._frames.length) ? item._frames[Math.min(item._frames.length-1, Math.floor(itP*(item._frames.length-1)))] : (item.image || "");
    if (src) {{
      el("c3-img").style.display = "block"; el("c3-fb").style.display = "none";
      if (src !== last3) {{ last3 = src; el("c3-img").src = src; try {{ await el("c3-img").decode(); }} catch (_) {{}} }}
    }} else {{
      el("c3-img").style.display = "none"; el("c3-fb").style.display = "flex"; el("c3-fb").textContent = item.label || "LIVE STUDIO";
    }}
    el("c3-nle").style.transform = `rotateY(${{(-7 + (lt/span)*10).toFixed(2)}}deg) rotateX(${{(5 - (lt/span)*3).toFixed(2)}}deg)`;
    el("c3-head").style.left = `${{(30 + (lt/span)*910).toFixed(0)}}px`;
  }} else if (t < T4) {{
    const lt = t - T3, span = T4 - T3; drawSilk(t, "blue"); showScene(4, 1);
    const items = DATA.focus3d.items;
    const ii = Math.min(items.length - 1, Math.floor((lt / span) * items.length));
    const itP = clamp((lt - ii * (span / items.length)) / (span / items.length), 0, 1);
    const item = items[ii];
    el("c4-url").textContent = item.url || item.label || "3D LIVE";
    let src = (item._frames && item._frames.length) ? item._frames[Math.min(item._frames.length-1, Math.floor(itP*(item._frames.length-1)))] : (item.image || "");
    if (src) {{
      el("c4-img").style.display = "block"; el("c4-fb").style.display = "none";
      if (src !== last4) {{ last4 = src; el("c4-img").src = src; try {{ await el("c4-img").decode(); }} catch (_) {{}} }}
    }} else {{
      el("c4-img").style.display = "none"; el("c4-fb").style.display = "flex"; el("c4-fb").textContent = item.url || "LIVE 3D";
    }}
    const rx = 5 + Math.sin(lt * 1.2) * 3, ry = -12 + lt * 3.2;
    el("c4-win").style.transform = `rotateY(${{ry.toFixed(2)}}deg) rotateX(${{rx.toFixed(2)}}deg)`;
    el("c4-insp").style.transform = `rotateY(${{(ry*0.5).toFixed(2)}}deg) rotateX(${{(rx*0.4).toFixed(2)}}deg)`;
    el("c4-rx").textContent = `${{Math.round(rx)}}°`; el("c4-ry").textContent = `${{Math.round(ry)}}°`;
  }} else if (t < T5) {{
    const lt = t - T4, span = Math.max(1.0, T5 - T4); drawSilk(t, "amber"); showScene(5, 1);
    const items = DATA.exploded.items;
    const ii = Math.min(items.length - 1, Math.floor((lt / span) * items.length));
    const item = items[ii];
    el("c5-name").textContent = item.name || "";
    el("c5-box").style.background = item.bg || "#111318";
    if (item.image) {{
      el("c5-img").style.display = "block"; el("c5-fb").style.display = "none"; el("c5-img").src = item.image;
    }} else {{
      el("c5-img").style.display = "none"; el("c5-fb").style.display = "flex"; el("c5-fb").textContent = item.name || "";
    }}
    const sw = lt / span;
    el("c5-left").style.transform = `rotateY(${{(14 - sw*12).toFixed(2)}}deg) translateZ(-40px) translateY(${{(-15 + sw*30).toFixed(1)}}px)`;
    el("c5-hero").style.transform = `rotateY(${{(-14 + sw*14).toFixed(2)}}deg) translateZ(60px) scale(${{(0.97 + 0.05*sw).toFixed(3)}})`;
  }} else {{
    const lt = t - T5; drawSilk(t, "amber"); showScene(6, clamp(lt / 0.35, 0, 1));
    el("c6-box").style.transform = `scale(${{(1.14 - 0.14 * easeOut(clamp(lt / 0.7, 0, 1))).toFixed(3)}})`;
  }}
}};
window.__seek = t => window.__seekAsync(t);
window.__seekAsync(0);
</script>
</body>
</html>"""


def compile_cinema_project(
    raw_spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    """Compile any of the 4 cinema / beat-flash templates into a self-contained HTML + WAV project."""
    mech = str(raw_spec.get("mechanism", "")).strip()
    if mech not in CINEMA_MECHANISMS:
        raise ValueError(f"Unsupported cinema mechanism: {mech!r}")

    out_dir.mkdir(parents=True, exist_ok=True)
    if mech in FX_MAGNIFIER_MECHANISMS:
        return compile_fx_magnifier_cinema(
            raw_spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    if mech in CREATOR_ATELIER_MECHANISMS:
        return compile_creator_atelier(
            raw_spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    spec = _bundle_media(raw_spec, spec_dir, out_dir)
    width, height = _canvas_dims(spec)
    fps = int(spec.get("fps", 30))

    if mech in STORY_DEMO_MECHANISMS:
        return compile_product_story_demo(
            spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    if mech in EDITORIAL_EXPLAINER_MECHANISMS:
        return compile_editorial_explainer(
            spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    if mech in DATA_PHYSICS_MECHANISMS:
        return compile_data_physics_cinema(
            spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    if mech in EDITORIAL_FLIPBOOK_MECHANISMS:
        return compile_editorial_flipbook(
            spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    if mech in SPATIAL_ODYSSEY_MECHANISMS:
        return compile_spatial_odyssey(
            raw_spec,
            spec_dir,
            out_dir,
            bgm_arg=bgm_arg,
            tts_mode=tts_mode,
        )

    # Zero-voiceover beat-locked flash templates (art-style-flash / kinetic-drop-launch)
    if mech in BEAT_FLASH_MECHANISMS:
        custom_bgm = None
        if bgm_arg not in ("auto", "default", "procedural", "none"):
            cand = _resolve_file(bgm_arg, spec_dir)
            if cand and cand.is_file():
                custom_bgm = cand
        elif bgm_arg in ("procedural", "none"):
            custom_bgm = Path("/__nonexistent_procedural__")

        font_css, font_loader_html = build_studio_font_assets(
            spec, out_dir, default_preset="kinetic-pop" if mech == "art-style-flash" else "bold-poster"
        )
        if mech == "art-style-flash":
            html_str, audio_meta = build_art_style_flash_html(
                spec, width, height, fps, font_css=font_css, font_loader_html=font_loader_html
            )
        else:
            html_str, audio_meta = build_kinetic_drop_html(
                spec, width, height, fps, font_css=font_css, font_loader_html=font_loader_html
            )

        audio_wav = out_dir / "assets/audio.wav"
        bgm_source = mix_beat_flash_audio(
            audio_wav,
            duration=audio_meta["duration"],
            bpm=audio_meta["bpm"],
            bgm_path=custom_bgm,
            bgm_offset=audio_meta["bgm_offset"],
            bgm_cut_at=audio_meta["bgm_cut_at"],
            booms=audio_meta["booms"],
            snaps=audio_meta["snaps"],
            whooshes=audio_meta["whooshes"],
            chimes=audio_meta["chimes"],
        )
        (out_dir / "index.html").write_text(html_str, encoding="utf-8")
        tl = {
            "mechanism": mech,
            "width": width,
            "height": height,
            "fps": fps,
            "bpm": audio_meta["bpm"],
            "duration": round(audio_meta["duration"], 3),
            "bgmSource": bgm_source,
            "voiceCount": 0,
        }
        (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
        return tl

    default_durs = {"eclipse-cinema": 42.0, "hardware-3d-reel": 32.0}
    duration = float(spec.get("duration", default_durs[mech]))

    voice_lines = _synth_narration(spec, out_dir, tts_mode=tts_mode)
    # Ensure video duration never cuts off the last voice line
    for ln in voice_lines:
        duration = max(duration, round(ln["start"] + ln["voiceDur"] + 1.4, 2))

    sfx = _gen_procedural_sfx(out_dir / "assets/sfx", bed_dur=max(duration + 4.0, 48.0))
    tracks_dir = STUDIO_ROOT / "assets/music/tracks"

    def pick_bgm() -> tuple[Path, float]:
        if bgm_arg not in ("auto", "default", "procedural", "none"):
            cand = _resolve_file(bgm_arg, spec_dir)
            if cand and cand.is_file():
                return cand, 0.22
        if mech == "eclipse-cinema":
            return sfx["dark_bed"], 0.48
        # hardware-3d-reel
        if (tracks_dir / "cold-funk.mp3").is_file():
            return tracks_dir / "cold-funk.mp3", 0.26 if voice_lines else 0.45
        return sfx["dark_bed"], 0.48

    bgm_path, bgm_vol = pick_bgm()

    if mech == "eclipse-cinema":
        sfx_cues = [
            (0.05, sfx["slash"], 0.60),
            (4.60, sfx["thump"], 0.82),
            (10.0, sfx["whoosh"], 0.55),
            (duration - 5.4, sfx["thump"], 0.85),
            (duration - 4.9, sfx["ding"], 0.45),
        ]
        html_str = _build_eclipse_cinema(spec, voice_lines, duration, width, height, fps, out_dir)
    else:
        sfx_cues = [
            (0.2, sfx["pop"], 0.50),
            (4.0, sfx["ding"], 0.50),
            (6.4, sfx["whoosh"], 0.65),
            (7.7, sfx["thump"], 0.92),
            (9.5, sfx["slash"], 0.70),
            (16.5, sfx["thump"], 0.85),
            (22.5, sfx["slash"], 0.72),
            (duration - 3.5, sfx["thump"], 0.88),
            (duration - 3.0, sfx["ding"], 0.55),
        ]
        html_str = _build_hardware_3d_reel(spec, voice_lines, duration, width, height, fps, out_dir)

    audio_wav = out_dir / "assets/audio.wav"
    _mix_cinema_audio(audio_wav, duration, bgm_path, bgm_vol, voice_lines, sfx_cues)
    (out_dir / "index.html").write_text(html_str, encoding="utf-8")
    tl = {
        "mechanism": mech,
        "width": width,
        "height": height,
        "fps": fps,
        "duration": round(duration, 3),
        "bgmSource": bgm_path.name,
        "voiceCount": len(voice_lines),
    }
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    return tl
