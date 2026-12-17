#!/usr/bin/env python3
# ruff: noqa: E402
"""Build a data-driven 3:4 (or 9:16) INS-blogger style-breakdown HTML video project."""

import hashlib
import html
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import synthesize_voice as sv

_STUDIO_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_seek_js

VALID_SEGMENT_TYPES = {
    "flash_intro",
    "profile_grid",
    "full_bleed",
    "paper_palette",
    "album_swipe",
    "arrow_callouts",
    "paper_grid_2x2",
    "paper_frame",
    "summary_stack",
}

ASPECT_DIMENSIONS = {
    "3:4": (1080, 1440),
    "9:16": (1080, 1920),
}


def _resolve_photo(rel, base):
    p = (base / rel).resolve()
    if not p.is_file():
        raise ValueError(f"ins-blogger photo missing: {rel}")
    return p


def _stage_photo(src, assets_dir, cache):
    key = str(src.resolve())
    if key in cache:
        return cache[key]
    digest = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
    ext = src.suffix.lower() if src.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    name = f"{src.stem[:24]}-{digest}{ext}"
    dst = assets_dir / name
    shutil.copy2(src, dst)
    rel = f"assets/{name}"
    cache[key] = rel
    return rel


def validate_ins_blogger_plan(plan, base):
    if not isinstance(plan, dict):
        raise ValueError("ins-blogger plan must be a JSON object")
    pres = plan.get("presentation") or {}
    if pres.get("primaryMechanism") != "ins-blogger":
        raise ValueError("presentation.primaryMechanism must be 'ins-blogger'")
    aspect = str(plan.get("aspect", "3:4"))
    if aspect not in ASPECT_DIMENSIONS:
        raise ValueError(f"unsupported aspect '{aspect}'; use '3:4' (default) or '9:16'")
    blogger = plan.get("blogger")
    if not isinstance(blogger, dict) or not str(blogger.get("handle", "")).strip():
        raise ValueError(
            "ins-blogger plan requires blogger.handle (anchor on one specific blogger or column)"
        )
    _resolve_photo(blogger.get("avatar", ""), base)
    grid = plan.get("gridPhotos") or []
    if len(grid) < 9:
        raise ValueError("ins-blogger plan requires at least 9 gridPhotos for the 3x3 profile grid")
    for gp in grid[:9]:
        _resolve_photo(gp, base)
    segments = plan.get("segments") or []
    if not segments:
        raise ValueError("ins-blogger plan requires nonempty segments")
    for idx, seg in enumerate(segments):
        st = seg.get("type")
        if st not in VALID_SEGMENT_TYPES:
            raise ValueError(f"segment {idx}: unsupported type '{st}'")
        caps = seg.get("captions") or []
        if not caps or any(not isinstance(c, str) or not c.strip() for c in caps):
            raise ValueError(
                f"segment {idx} ({st}): captions must be a nonempty list of spoken lines"
            )
        if st in {"flash_intro", "full_bleed", "album_swipe"}:
            photos = seg.get("photos") or []
            if not photos:
                raise ValueError(f"segment {idx} ({st}): photos required")
            for p in photos:
                _resolve_photo(p, base)
            for p in seg.get("moments") or []:
                _resolve_photo(p, base)
        elif st == "paper_palette":
            _resolve_photo(seg.get("mainPhoto", ""), base)
            for p in seg.get("layerPhotos") or []:
                _resolve_photo(p, base)
            swatches = seg.get("swatches") or []
            if not 3 <= len(swatches) <= 8:
                raise ValueError(f"segment {idx} (paper_palette): provide 3-8 hex swatches")
        elif st == "arrow_callouts":
            items = seg.get("items") or []
            if not items:
                raise ValueError(f"segment {idx} (arrow_callouts): items required")
            for it in items:
                _resolve_photo(it.get("photo", ""), base)
        elif st == "paper_grid_2x2":
            photos = seg.get("photos") or []
            if len(photos) != 4:
                raise ValueError(f"segment {idx} (paper_grid_2x2): requires exactly 4 photos")
            for p in photos:
                _resolve_photo(p, base)
        elif st == "paper_frame":
            _resolve_photo(seg.get("photo", ""), base)
        elif st == "summary_stack":
            _resolve_photo(seg.get("photo", ""), base)
            if seg.get("outroPhoto"):
                _resolve_photo(seg["outroPhoto"], base)
            if not seg.get("points"):
                raise ValueError(f"segment {idx} (summary_stack): points required")
    return aspect


def _prepare_audio_and_cues(plan, base, out_dir, voice_model=None, voice_lines=None, tts="auto"):
    audio_dir = out_dir / "audio"
    lines_dir = audio_dir / "lines"
    lines_dir.mkdir(parents=True, exist_ok=True)

    all_lines = []
    seg_line_ranges = []
    for seg in plan["segments"]:
        start_i = len(all_lines)
        for c in seg["captions"]:
            all_lines.append(c.strip())
        seg_line_ranges.append((start_i, len(all_lines)))

    voice_cfg = (plan.get("global") or {}).get("voice") or {}
    speed = float(voice_cfg.get("speed", 1.0))
    seed = int(voice_cfg.get("seed", 53))
    api_url = voice_cfg.get("apiUrl")

    wav_paths = []
    if voice_lines:
        vl_path = Path(voice_lines).resolve()
        vl_data = json.loads(vl_path.read_text(encoding="utf-8"))
        entries = vl_data.get("lines") if isinstance(vl_data, dict) else vl_data
        if len(entries) != len(all_lines):
            raise ValueError(
                f"voice_lines count ({len(entries)}) does not match captions ({len(all_lines)})"
            )
        for i, entry in enumerate(entries):
            src = entry if isinstance(entry, str) else entry.get("path") or entry.get("audio")
            p = (vl_path.parent / src).resolve()
            if not p.is_file():
                raise ValueError(f"voice_lines entry {i} missing: {src}")
            dst = lines_dir / f"speech-{i:03d}.wav"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(p),
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s24le",
                    str(dst),
                ],
                check=True,
            )
            wav_paths.append(dst)
        backend_used = "voice-lines"
    else:
        backend_used = sv.resolve_tts_backend(
            tts, api_url=api_url, voice_gender=voice_cfg.get("gender", "female")
        )
        if backend_used == "qwen-mlx":
            wav_paths = sv.generate_lines(
                all_lines,
                lines_dir,
                profile_path=sv.DEFAULT_PROFILE,
                model_path=voice_model,
                speed=speed,
                seed=seed,
            )
        elif backend_used == "remote":
            wav_paths = sv.generate_remote_lines(
                all_lines,
                lines_dir,
                api_url=api_url,
                speed=speed,
                seed=seed,
                allow_edge_fallback=(tts == "auto"),
            )
        elif backend_used == "edge":
            wav_paths = sv.generate_edge_lines(
                all_lines,
                lines_dir,
                rate=voice_cfg.get("rate"),
                voice_gender=voice_cfg.get("gender", "female"),
            )
        else:
            raise ValueError(f"unsupported TTS backend: {backend_used}")

    t = 0.06
    cues = []
    for i, (text, wp) in enumerate(zip(all_lines, wav_paths)):
        dur = sv._probe_duration(wp)
        cues.append(
            {
                "index": i,
                "start": round(t, 3),
                "duration": round(dur, 3),
                "end": round(t + dur, 3),
                "text": text,
                "wav": str(wp),
            }
        )
        t += dur + 0.30

    total_duration = round(math.ceil((t + 0.35) * 2) / 2, 1)

    seg_timings = []
    for idx, (lo, hi) in enumerate(seg_line_ranges):
        s_start = 0.0 if idx == 0 else round(cues[lo]["start"] - 0.08, 3)
        s_end = (
            total_duration
            if idx == len(seg_line_ranges) - 1
            else round(cues[hi]["start"] - 0.08, 3)
        )
        seg_timings.append((s_start, s_end))

    # Build voice track
    inputs = ["-f", "lavfi", "-t", str(total_duration), "-i", "anullsrc=r=44100:cl=stereo"]
    filters, v_labels = [], []
    for i, c in enumerate(cues, 1):
        inputs += ["-i", c["wav"]]
        ms = int(round(c["start"] * 1000))
        filters.append(
            f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms}[v{i}]"
        )
        v_labels.append(f"[v{i}]")
    voice_wav = audio_dir / "voice-track.wav"
    filters.append(
        "[0:a]"
        + "".join(v_labels)
        + f"amix=inputs={len(cues) + 1}:duration=first:dropout_transition=0:normalize=0[voice]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[voice]",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(voice_wav),
        ],
        check=True,
    )

    # Resolve BGM track from bundled tracks directory
    music_cfg = (plan.get("global") or {}).get("music") or {}
    bgm_id = str(music_cfg.get("trackId") or music_cfg.get("id") or "cold-funk").strip()
    bgm_vol = float(music_cfg.get("volume", 0.14))
    tracks_dir = ROOT.parents[1] / "assets/music/tracks"  # shared studio music library
    bgm_path = tracks_dir / f"{bgm_id}.mp3"
    if not bgm_path.is_file():
        bgm_path = tracks_dir / "cold-funk.mp3"

    sfx_turn = ROOT / "assets/audio/scrapbook-paper-turn.wav"
    sfx_click = ROOT / "assets/audio/scrapbook-click.wav"
    sfx_events = []
    for seg, (st, _) in zip(plan["segments"], seg_timings):
        t_type = seg["type"]
        if t_type in {"paper_palette", "paper_grid_2x2", "paper_frame"} and sfx_turn.is_file():
            sfx_events.append((sfx_turn, max(0.0, st), 0.28))
        elif t_type in {"profile_grid", "album_swipe"} and sfx_click.is_file():
            sfx_events.append((sfx_click, max(0.0, st), 0.24))

    mix_wav = audio_dir / "mix.wav"
    if bgm_path and Path(bgm_path).is_file():
        m_inputs = [
            "-i",
            str(voice_wav),
            "-stream_loop",
            "-1",
            "-t",
            str(total_duration),
            "-i",
            str(bgm_path),
        ]
        m_filters = [
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume={bgm_vol},afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.5, total_duration - 1.5)}:d=1.5,aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[bgm_raw]",
            "[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v_main][v_sc]",
            "[bgm_raw][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=260:makeup=1[bgm_duck]",
        ]
        sfx_labels = []
        for idx, (sp, st, vol) in enumerate(sfx_events, 2):
            m_inputs += ["-i", str(sp)]
            ms = int(round(st * 1000))
            m_filters.append(
                f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={vol},adelay={ms}|{ms}[sx{idx}]"
            )
            sfx_labels.append(f"[sx{idx}]")
        m_filters.append(
            "[v_main][bgm_duck]"
            + "".join(sfx_labels)
            + f"amix=inputs={2 + len(sfx_events)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.92[out]"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                *m_inputs,
                "-filter_complex",
                ";".join(m_filters),
                "-map",
                "[out]",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(mix_wav),
            ],
            check=True,
        )
        credits_src = ROOT / "assets/music/CREDITS.txt"
        if credits_src.is_file():
            shutil.copy2(credits_src, out_dir / "music-credits.txt")
    else:
        shutil.copy2(voice_wav, mix_wav)

    (audio_dir / "cues.json").write_text(
        json.dumps(
            {"backend": backend_used, "total_duration": total_duration, "cues": cues},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return total_duration, cues, seg_timings, backend_used


def _render_html(spec, width, height):
    spec_json = json.dumps(spec, ensure_ascii=False)
    is_tall = height > 1500
    sub_bottom = 260 if is_tall else 160
    banner_top = 120 if is_tall else 56
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{html.escape(spec["title"])}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 100%; height: 100%; background: #0d0e11; overflow: hidden;
      display: flex; align-items: center; justify-content: center;
      font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, sans-serif;
    }}
    #stage {{
      position: relative; width: {width}px; height: {height}px;
      background: #141416; overflow: hidden; transform-origin: center center;
    }}
    .scene {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; background: #141416; }}
    .full-photo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center 20%; }}
    .paper-bg {{
      background-color: #f0ebe2;
      background-image: radial-gradient(rgba(120,102,82,.08) 1px, transparent 0), radial-gradient(rgba(90,76,62,.05) 1px, transparent 0);
      background-size: 26px 26px, 18px 18px; background-position: 0 0, 9px 11px;
    }}
    .script-svg {{ position: absolute; inset: 0; width: 100%; height: 100%; opacity: .24; pointer-events: none; }}
    .ins-grid {{ position: absolute; inset: -24px; display: grid; grid-template-columns: repeat(3,1fr); grid-template-rows: repeat(3,1fr); gap: 5px; background: #0f1012; }}
    .ins-grid img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 18%; filter: brightness(.84); }}
    .ins-overlay {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 20px; padding: 0 54px; background: radial-gradient(circle at center, rgba(10,10,14,.28), rgba(10,10,14,.55)); }}
    .tw-wrap {{ display: inline-flex; align-items: center; font-size: 64px; font-weight: 900; color: #fff; paint-order: stroke fill; -webkit-text-stroke: 9px #111318; filter: drop-shadow(0 5px 0 #facc15) drop-shadow(0 10px 24px rgba(0,0,0,.72)); min-height: 82px; text-align: center; }}
    .tw-cursor {{ display: inline-block; width: 14px; height: 58px; background: #facc15; border: 3px solid #111318; margin-left: 6px; border-radius: 2px; }}
    .profile-card {{ width: 820px; background: rgba(18,20,24,.86); backdrop-filter: blur(18px); border: 1.5px solid rgba(255,255,255,.16); border-radius: 30px; padding: 30px 36px; color: #f8fafc; box-shadow: 0 24px 60px rgba(0,0,0,.56); }}
    .pc-top {{ display: flex; align-items: center; gap: 24px; margin-bottom: 18px; }}
    .pc-avatar {{ width: 112px; height: 112px; border-radius: 50%; object-fit: cover; object-position: center 12%; border: 3px solid rgba(255,255,255,.9); flex-shrink: 0; }}
    .pc-meta h3 {{ font-size: 34px; font-weight: 700; display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }}
    .pc-badge {{ display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: 50%; background: #3897f0; color: #fff; font-size: 15px; font-weight: 800; }}
    .pc-stats {{ display: flex; gap: 24px; font-size: 22px; color: #cbd5e1; flex-wrap: wrap; }}
    .pc-bio {{ font-size: 23px; color: #e2e8f0; line-height: 1.5; }}
    .chapter-banner {{ position: absolute; top: {banner_top}px; left: 0; right: 0; display: flex; justify-content: center; z-index: 15; pointer-events: none; }}
    .chapter-pill {{ background: #f3eba8; color: #1c1b18; font-size: 38px; font-weight: 700; padding: 10px 28px; border-radius: 8px; box-shadow: 0 8px 22px rgba(0,0,0,.22); max-width: 980px; text-align: center; }}
    .curl-frame {{ position: absolute; left: 72px; top: 86px; width: 780px; height: {height - 460}px; border-radius: 4px; overflow: hidden; box-shadow: 0 24px 54px rgba(45,36,26,.22); }}
    .curl-frame img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 15%; }}
    .curl-corner {{ position: absolute; right: 0; bottom: 0; width: 220px; height: 220px; background: linear-gradient(135deg, rgba(240,235,226,.97) 0%, rgba(218,210,198,.92) 48%, rgba(160,148,132,.48) 52%, transparent 56%); pointer-events: none; }}
    .layer-photo {{ position: absolute; border-radius: 6px; overflow: hidden; box-shadow: 0 20px 48px rgba(32,26,20,.26); border: 7px solid #faf7f2; }}
    .layer-photo img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 16%; }}
    .swatch-bar {{ position: absolute; left: 90px; right: 50px; bottom: 34px; height: 104px; background: #fff; border-radius: 52px; display: flex; align-items: center; justify-content: space-evenly; padding: 0 22px; box-shadow: 0 14px 36px rgba(42,34,24,.15); z-index: 12; }}
    .swatch-dot {{ width: 68px; height: 68px; border-radius: 50%; border: 2px solid rgba(0,0,0,.08); }}
    .album-ui {{ position: absolute; inset: 0; background: #fff; color: #111214; display: flex; flex-direction: column; padding: 46px 0 34px; }}
    .album-head {{ padding: 0 42px 20px; display: flex; justify-content: space-between; align-items: baseline; }}
    .album-head h2 {{ font-size: 46px; font-weight: 700; }}
    .album-head span {{ font-size: 28px; font-weight: 500; color: #2c7be5; }}
    .album-track-wrap {{ width: 100%; overflow: hidden; flex: 1; display: flex; align-items: center; }}
    .album-track {{ display: flex; gap: 28px; padding: 0 42px; }}
    .album-card {{ width: 650px; height: {height - 580}px; border-radius: 36px; overflow: hidden; flex-shrink: 0; box-shadow: 0 20px 46px rgba(17,24,39,.13); background: #f3f4f6; }}
    .album-card img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 18%; }}
    .album-foot-title {{ padding: 20px 42px 12px; font-size: 36px; font-weight: 700; }}
    .album-moments {{ display: grid; grid-template-columns: repeat(3,1fr); gap: 14px; padding: 0 42px 16px; }}
    .album-moments img {{ width: 100%; height: 132px; object-fit: cover; border-radius: 18px; }}
    .album-nav {{ margin: 0 74px; height: 84px; border-radius: 42px; background: rgba(245,246,248,.96); border: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-around; padding: 0 32px; }}
    .album-nav svg {{ width: 38px; height: 38px; stroke: #374151; fill: none; stroke-width: 2.2; }}
    .album-nav svg.active {{ stroke: #2c7be5; }}
    .callout {{ position: absolute; z-index: 16; pointer-events: none; }}
    .callout-tag {{ display: inline-block; background: #f5efd6; color: #1c1b18; font-size: 33px; font-weight: 700; padding: 10px 22px; border-radius: 9px; box-shadow: 0 8px 22px rgba(0,0,0,.26); white-space: nowrap; }}
    .callout-arrow {{ position: absolute; overflow: visible; filter: drop-shadow(0 3px 7px rgba(0,0,0,.36)); }}
    .grid-2x2 {{ position: absolute; inset: 36px 26px 40px; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 16px; }}
    .tile-2x2 {{ border-radius: 6px; overflow: hidden; box-shadow: 0 14px 34px rgba(42,34,24,.2); border: 5px solid #faf7f2; background: #e8e2d8; }}
    .tile-2x2 img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 15%; }}
    .center-frame {{ position: absolute; left: 124px; top: 146px; width: 832px; height: {height - 380}px; background: #fff; padding: 20px; border-radius: 3px; box-shadow: 0 24px 58px rgba(42,34,24,.2); }}
    .center-frame img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 18%; }}
    .summary-stack {{ position: absolute; left: 36px; top: 58px; display: flex; flex-direction: column; align-items: flex-start; gap: 16px; z-index: 18; }}
    .sum-item {{ background: #f3eba8; color: #1c1b18; font-size: 36px; font-weight: 700; padding: 11px 24px; border-radius: 8px; box-shadow: 0 10px 24px rgba(0,0,0,.24); }}
    #subtitle-wrap {{ position: absolute; left: 44px; right: 44px; bottom: {sub_bottom}px; display: flex; justify-content: center; z-index: 50; pointer-events: none; }}
    #subtitle-text {{ background: transparent; color: #fff; font-size: 40px; font-weight: 900; letter-spacing: 1px; padding: 6px 18px; text-align: center; max-width: 960px; line-height: 1.36; paint-order: stroke fill; -webkit-text-stroke: 7px #0f1115; filter: drop-shadow(0 4px 14px rgba(0,0,0,.85)); opacity: 0; }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="stage">
    <div id="scenes-root"></div>
    {render_cta_bar_html(spec, default_prompt="点赞收藏，跟着穿不踩雷", floating=True, compact=True)}
    <div id="subtitle-wrap"><div id="subtitle-text"></div></div>
  </div>
  <script>
    const SPEC = {spec_json};
    const root = document.getElementById("scenes-root");
    const subEl = document.getElementById("subtitle-text");
    const clamp01 = (v) => Math.max(0, Math.min(1, v));
    const easeOut = (t) => 1 - Math.pow(1 - clamp01(t), 3);
    const easeBack = (t) => {{ const c = 1.6, x = clamp01(t) - 1; return 1 + (c + 1) * x * x * x + c * x * x; }};
    const scriptBg = `<svg class="script-svg" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg"><g fill="#7d6e5d" font-family="Georgia,serif" font-style="italic" font-size="34"><text x="48" y="110">Editorial wardrobe notes — quiet tones, soft silhouettes, effortless balance.</text><text x="58" y="420">Restrained palette, tactile layers, relaxed proportions for daily wear.</text><text x="44" y="880">Style archive — calm street looks &amp; repeatable wardrobe formulas.</text><text x="54" y="1320">Less is more · timeless everyday dressing.</text></g></svg>`;

    const sceneNodes = SPEC.segments.map((seg, idx) => {{
      const el = document.createElement("section");
      el.className = "scene" + (seg.type.startsWith("paper_") ? " paper-bg" : "");
      el.id = `seg-${{idx}}`;
      if (seg.type === "flash_intro" || seg.type === "full_bleed") {{
        el.innerHTML = seg.photos.map((p, i) => `<img class="full-photo" data-p="${{i}}" src="${{p}}" style="opacity:${{i===0?1:0}}">`).join("")
          + (seg.chapterBanner ? `<div class="chapter-banner" data-banner><div class="chapter-pill">${{seg.chapterBanner}}</div></div>` : "");
      }} else if (seg.type === "profile_grid") {{
        const b = SPEC.blogger;
        el.innerHTML = `<div class="ins-grid" data-grid>${{SPEC.gridPhotos.slice(0,9).map(p=>`<img src="${{p}}">`).join("")}}</div>
          <div class="ins-overlay">
            <div class="tw-wrap"><span data-tw></span><span class="tw-cursor" data-cur></span></div>
            <div class="profile-card" data-card>
              <div class="pc-top">
                <img class="pc-avatar" src="${{b.avatar}}">
                <div class="pc-meta">
                  <h3>${{b.handle}} ${{b.verified !== false ? '<span class="pc-badge">✓</span>' : ''}}</h3>
                  <div class="pc-stats">${{(b.stats||[]).map(s=>`<span>${{s}}</span>`).join("")}}</div>
                </div>
              </div>
              <div class="pc-bio">${{b.bio || ""}}</div>
            </div>
          </div>`;
      }} else if (seg.type === "paper_palette") {{
        const lps = (seg.layerPhotos || []).slice(0, 2);
        el.innerHTML = scriptBg
          + `<div class="curl-frame" data-curl><img src="${{seg.mainPhoto}}"><div class="curl-corner" data-corner></div></div>`
          + (lps[0] ? `<div class="layer-photo" data-l0 style="left:48px;top:390px;width:520px;height:680px;opacity:0"><img src="${{lps[0]}}"></div>` : "")
          + (lps[1] ? `<div class="layer-photo" data-l1 style="right:46px;top:280px;width:510px;height:670px;opacity:0"><img src="${{lps[1]}}"></div>` : "")
          + `<div class="swatch-bar" data-swbar>${{(seg.swatches||[]).map((hex,i)=>`<div class="swatch-dot" data-sw="${{i}}" style="background:${{hex}};transform:scale(0)"></div>`).join("")}}</div>`;
      }} else if (seg.type === "album_swipe") {{
        const moms = (seg.moments && seg.moments.length ? seg.moments : SPEC.gridPhotos.slice(0,3)).slice(0,3);
        el.innerHTML = `<div class="album-ui">
          <div class="album-head"><h2>My Favourite</h2><span>See All</span></div>
          <div class="album-track-wrap"><div class="album-track" data-track>${{seg.photos.map(p=>`<div class="album-card"><img src="${{p}}"></div>`).join("")}}</div></div>
          <div class="album-foot-title">Moments</div>
          <div class="album-moments">${{moms.map(p=>`<img src="${{p}}">`).join("")}}</div>
          <div class="album-nav">
            <svg viewBox="0 0 24 24"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>
            <svg class="active" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>
            <svg viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
            <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          </div></div>`;
      }} else if (seg.type === "arrow_callouts") {{
        el.innerHTML = (seg.chapterBanner ? `<div class="chapter-banner" data-banner><div class="chapter-pill">${{seg.chapterBanner}}</div></div>` : "")
          + seg.items.map((it, ii) => {{
            const calls = (it.callouts || []).map((c, ci) => {{
              const right = c.side === "right";
              const posStyle = right ? `right:${{c.x||54}}px;top:${{c.y||500}}px` : `left:${{c.x||54}}px;top:${{c.y||480}}px`;
              const arrowSvg = right
                ? `<svg class="callout-arrow" width="150" height="96" style="left:-130px;top:18px"><path d="M 138 20 Q 72 10 12 68" stroke="#fff" stroke-width="6.5" fill="none" stroke-linecap="round"/><path d="M 38 70 L 10 70 L 18 44" stroke="#fff" stroke-width="6.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`
                : `<svg class="callout-arrow" width="160" height="96" style="left:190px;top:48px"><path d="M 10 10 Q 60 76 148 54" stroke="#fff" stroke-width="6.5" fill="none" stroke-linecap="round"/><path d="M 126 40 L 152 54 L 130 72" stroke="#fff" stroke-width="6.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
              return `<div class="callout" data-item="${{ii}}" data-call="${{ci}}" style="${{posStyle}};opacity:0"><div class="callout-tag">${{c.label}}</div>${{arrowSvg}}</div>`;
            }}).join("");
            return `<img class="full-photo" data-itemimg="${{ii}}" src="${{it.photo}}" style="opacity:${{ii===0?1:0}}">${{calls}}`;
          }}).join("");
      }} else if (seg.type === "paper_grid_2x2") {{
        el.innerHTML = scriptBg + `<div class="grid-2x2">${{seg.photos.slice(0,4).map((p,i)=>`<div class="tile-2x2" data-tile="${{i}}" style="opacity:0"><img src="${{p}}"></div>`).join("")}}</div>`;
      }} else if (seg.type === "paper_frame") {{
        el.innerHTML = scriptBg + `<div class="center-frame" data-frame><img src="${{seg.photo}}"></div>`;
      }} else if (seg.type === "summary_stack") {{
        el.innerHTML = `<img class="full-photo" data-sp1 src="${{seg.photo}}">
          <div class="summary-stack" data-stack>${{(seg.points||[]).map((pt,i)=>`<div class="sum-item" data-sum="${{i}}" style="opacity:0">${{pt}}</div>`).join("")}}</div>`
          + (seg.outroPhoto ? `<img class="full-photo" data-sp2 src="${{seg.outroPhoto}}" style="opacity:0">` : "");
      }}
      root.appendChild(el);
      return {{ seg, el }};
    }});

    window.__seek = function(sec) {{
      const t = Math.max(0, Math.min(SPEC.totalDuration, Number(sec) || 0));
      sceneNodes.forEach(({{ seg, el }}) => {{
        const active = t >= seg.start && (t < seg.end || (seg.end >= SPEC.totalDuration && t <= SPEC.totalDuration));
        el.style.opacity = active ? "1" : "0";
        if (!active) return;
        const lt = t - seg.start;
        const dur = Math.max(0.1, seg.end - seg.start);
        const p = clamp01(lt / dur);

        if (seg.type === "flash_intro" || seg.type === "full_bleed") {{
          const n = seg.photos.length;
          const idx = Math.min(n - 1, Math.floor(p * n));
          const subP = clamp01((p * n) - idx);
          el.querySelectorAll("[data-p]").forEach((img, i) => {{
            img.style.opacity = i === idx ? "1" : "0";
            if (i === idx) img.style.transform = `scale(${{1.06 - 0.06 * subP}})`;
          }});
          const bn = el.querySelector("[data-banner]");
          if (bn) {{
            // Frame-0 rule: opening banner visible immediately at t=0.00s
            const bp = seg.start <= 0.05 ? 1 : easeOut(lt / 0.20);
            bn.style.opacity = String(bp);
            bn.style.transform = `translateY(${{-12 * (1 - easeOut(lt / 0.20))}}px)`;
          }}
        }} else if (seg.type === "profile_grid") {{
          el.querySelector("[data-grid]").style.transform = `scale(${{1.10 - 0.09 * p}})`;
          const isOpening = seg.start <= 0.05;
          const cp = isOpening ? 1 : easeOut((lt - 0.05) / 0.26);
          const card = el.querySelector("[data-card]");
          card.style.opacity = String(cp);
          card.style.transform = `translateY(${{(isOpening ? 10 : 32) * (1 - easeOut(lt / 0.26))}}px) scale(${{0.96 + 0.04 * easeOut(lt / 0.26)}})`;
          const handle = seg.headline || SPEC.openingHeadline || ("跟着 " + SPEC.blogger.handle + " 学穿搭");
          const count = isOpening ? handle.length : Math.floor(clamp01((lt - 0.04) / 0.55) * handle.length);
          el.querySelector("[data-tw]").textContent = handle.slice(0, count);
          el.querySelector("[data-cur]").style.opacity = Math.floor(t * 2.5) % 2 === 0 ? "1" : "0.15";
        }} else if (seg.type === "paper_palette") {{
          const cp = easeOut(lt / 0.45);
          el.querySelector("[data-curl]").style.clipPath = `inset(0 ${{100 * (1 - cp)}}% 0 0)`;
          const corner = el.querySelector("[data-corner]");
          const cw = 300 - 210 * cp;
          corner.style.width = cw + "px"; corner.style.height = cw + "px";
          const l0 = el.querySelector("[data-l0]"), l1 = el.querySelector("[data-l1]");
          if (l0) {{ const q = easeOut((lt - 0.45) / 0.30); l0.style.opacity = String(q); l0.style.transform = `translateY(${{28*(1-q)}}px) rotate(-1.5deg)`; }}
          if (l1) {{ const q = easeOut((lt - 0.85) / 0.30); l1.style.opacity = String(q); l1.style.transform = `translateY(${{28*(1-q)}}px) rotate(1.5deg)`; }}
          el.querySelectorAll("[data-sw]").forEach((dot, i) => {{
            const s = easeBack((lt - 0.16 - i * 0.16) / 0.22);
            dot.style.transform = `scale(${{Math.max(0, s)}})`;
          }});
        }} else if (seg.type === "album_swipe") {{
          const maxShift = Math.max(0, (seg.photos.length - 1) * 580);
          el.querySelector("[data-track]").style.transform = `translateX(${{-maxShift * p}}px)`;
        }} else if (seg.type === "arrow_callouts") {{
          const n = seg.items.length;
          const idx = Math.min(n - 1, Math.floor(p * n));
          const subT = lt - (idx * dur / n);
          el.querySelectorAll("[data-itemimg]").forEach((img, i) => {{
            img.style.opacity = i === idx ? "1" : "0";
            if (i === idx) img.style.transform = `scale(${{1.05 - 0.05 * clamp01(subT / (dur / n))}})`;
          }});
          el.querySelectorAll("[data-call]").forEach((c) => {{
            const belongs = Number(c.dataset.item) === idx;
            if (!belongs) {{ c.style.opacity = "0"; return; }}
            const ci = Number(c.dataset.call);
            const q = easeBack((subT - 0.25 - ci * 0.65) / 0.32);
            c.style.opacity = String(clamp01(q));
            c.style.transform = `scale(${{0.82 + 0.18 * clamp01(q)}})`;
          }});
          const bn = el.querySelector("[data-banner]");
          if (bn) {{ const bp = easeOut(lt / 0.40); bn.style.opacity = String(bp); bn.style.transform = `translateY(${{-30*(1-bp)}}px)`; }}
        }} else if (seg.type === "paper_grid_2x2") {{
          el.querySelectorAll("[data-tile]").forEach((tile, i) => {{
            const q = easeOut((lt - 0.10 - i * 0.75) / 0.42);
            tile.style.opacity = String(q);
            tile.style.transform = `translateY(${{32*(1-q)}}px) scale(${{0.92 + 0.08*q}})`;
          }});
        }} else if (seg.type === "paper_frame") {{
          const fr = el.querySelector("[data-frame]");
          const q = easeOut(lt / 0.50);
          fr.style.opacity = String(q);
          fr.style.transform = `scale(${{0.94 + 0.10 * p}})`;
        }} else if (seg.type === "summary_stack") {{
          const hasOutro = Boolean(seg.outroPhoto);
          const cutAt = hasOutro ? dur * 0.62 : dur + 1;
          const sp1 = el.querySelector("[data-sp1]"), stack = el.querySelector("[data-stack]"), sp2 = el.querySelector("[data-sp2]");
          if (lt < cutAt) {{
            sp1.style.opacity = "1"; sp1.style.transform = `scale(${{1.06 - 0.06 * clamp01(lt / cutAt)}})`;
            stack.style.opacity = "1";
            el.querySelectorAll("[data-sum]").forEach((it, i) => {{
              const q = easeOut((lt - 0.15 - i * 0.65) / 0.36);
              it.style.opacity = String(q);
              it.style.transform = `translateX(${{-36*(1-q)}}px)`;
            }});
            if (sp2) sp2.style.opacity = "0";
          }} else if (sp2) {{
            sp1.style.opacity = "0"; stack.style.opacity = "0";
            sp2.style.opacity = "1"; sp2.style.transform = `scale(${{1.05 - 0.05 * clamp01((lt - cutAt)/(dur - cutAt))}})`;
          }}
        }}
      }});

      const cue = SPEC.cues.find((c) => t >= c.start - 0.04 && t <= c.end + 0.08);
      if (cue) {{ subEl.textContent = cue.text; subEl.style.opacity = "1"; }}
      else {{ subEl.style.opacity = "0"; }}
      {render_cta_seek_js("t", "Math.max(0, SPEC.totalDuration - 2.4)")}
      return t;
    }};

    function fitStage() {{
      const stage = document.getElementById("stage");
      stage.style.transform = `scale(${{Math.min(window.innerWidth / {width}, window.innerHeight / {height})}})`;
    }}
    window.addEventListener("resize", fitStage);
    fitStage();
    window.__seek(0);
    if (location.search.includes("play=1")) {{
      let startTs = null;
      const loop = (ts) => {{ if (!startTs) startTs = ts; window.__seek(((ts - startTs) / 1000) % SPEC.totalDuration); requestAnimationFrame(loop); }};
      requestAnimationFrame(loop);
    }}
    window.__ready = true;
  </script>
</body>
</html>
"""


def prepare_ins_blogger(
    plan_path,
    output,
    font_config=None,
    voice_model=None,
    voice_lines=None,
    install=False,
    tts="auto",
):
    plan_path = Path(plan_path).resolve()
    base = plan_path.parent
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    aspect = validate_ins_blogger_plan(plan, base)
    width, height = ASPECT_DIMENSIONS[aspect]

    out_dir = Path(output).resolve()
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    cache = {}

    blogger = dict(plan["blogger"])
    blogger["avatar"] = _stage_photo(_resolve_photo(blogger["avatar"], base), assets_dir, cache)
    grid_photos = [
        _stage_photo(_resolve_photo(p, base), assets_dir, cache) for p in plan["gridPhotos"][:9]
    ]

    total_duration, cues, seg_timings, backend_used = _prepare_audio_and_cues(
        plan, base, out_dir, voice_model=voice_model, voice_lines=voice_lines, tts=tts
    )

    staged_segments = []
    for seg, (st, ed) in zip(plan["segments"], seg_timings):
        row = {"type": seg["type"], "start": st, "end": ed}
        if seg.get("chapterBanner"):
            row["chapterBanner"] = seg["chapterBanner"]
        if seg.get("photos"):
            row["photos"] = [
                _stage_photo(_resolve_photo(p, base), assets_dir, cache) for p in seg["photos"]
            ]
        if seg.get("moments"):
            row["moments"] = [
                _stage_photo(_resolve_photo(p, base), assets_dir, cache) for p in seg["moments"]
            ]
        if seg.get("mainPhoto"):
            row["mainPhoto"] = _stage_photo(
                _resolve_photo(seg["mainPhoto"], base), assets_dir, cache
            )
        if seg.get("layerPhotos"):
            row["layerPhotos"] = [
                _stage_photo(_resolve_photo(p, base), assets_dir, cache) for p in seg["layerPhotos"]
            ]
        if seg.get("swatches"):
            row["swatches"] = list(seg["swatches"])
        if seg.get("items"):
            row["items"] = [
                {
                    "photo": _stage_photo(_resolve_photo(it["photo"], base), assets_dir, cache),
                    "callouts": it.get("callouts") or [],
                }
                for it in seg["items"]
            ]
        if seg.get("photo"):
            row["photo"] = _stage_photo(_resolve_photo(seg["photo"], base), assets_dir, cache)
        if seg.get("outroPhoto"):
            row["outroPhoto"] = _stage_photo(
                _resolve_photo(seg["outroPhoto"], base), assets_dir, cache
            )
        if seg.get("points"):
            row["points"] = list(seg["points"])
        staged_segments.append(row)

    spec = {
        "title": plan.get("title", "INS 博主穿搭拆解"),
        "aspect": aspect,
        "width": width,
        "height": height,
        "fps": int(plan.get("fps", 30)),
        "totalDuration": total_duration,
        "blogger": blogger,
        "gridPhotos": grid_photos,
        "segments": staged_segments,
        "cues": [{"start": c["start"], "end": c["end"], "text": c["text"]} for c in cues],
        **({"cta": plan["cta"]} if "cta" in plan else {}),
        **({"openingHeadline": plan["openingHeadline"]} if plan.get("openingHeadline") else {}),
    }

    (out_dir / "spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "index.html").write_text(_render_html(spec, width, height), encoding="utf-8")
    (out_dir / "copy.txt").write_text("\n".join(c["text"] for c in cues) + "\n", encoding="utf-8")
    (out_dir / "authored-plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    receipt = {
        "mechanism": "ins-blogger",
        "aspect": aspect,
        "width": width,
        "height": height,
        "fps": spec["fps"],
        "duration": total_duration,
        "segments": len(staged_segments),
        "cues": len(cues),
        "tts_backend": backend_used,
        "audio_mix": "audio/mix.wav",
        "html": "index.html",
    }
    (out_dir / "receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return receipt
