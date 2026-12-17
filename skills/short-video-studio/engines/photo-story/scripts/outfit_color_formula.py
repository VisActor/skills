#!/usr/bin/env python3
# ruff: noqa: E402
"""Build a data-driven color-formula (● + ● / ● + ● + ●) outfit video project from static photos."""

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

ASPECT_DIMENSIONS = {
    "9:16": (1080, 1920),
    "3:4": (1080, 1440),
}
VALID_CARD_STYLES = {"pill", "dots"}


def _resolve_photo(rel, base):
    p = (base / rel).resolve()
    if not p.is_file():
        raise ValueError(f"color-formula photo missing: {rel}")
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


def validate_color_formula_plan(plan, base):
    if not isinstance(plan, dict):
        raise ValueError("color-formula plan must be a JSON object")
    pres = plan.get("presentation") or {}
    if pres.get("primaryMechanism") != "color-formula":
        raise ValueError("presentation.primaryMechanism must be 'color-formula'")
    aspect = str(plan.get("aspect", "3:4"))
    if aspect not in ASPECT_DIMENSIONS:
        raise ValueError(f"unsupported aspect '{aspect}'; use '3:4' (default) or '9:16'")
    card_style = str(plan.get("cardStyle", "pill"))
    if card_style not in VALID_CARD_STYLES:
        raise ValueError(f"unsupported cardStyle '{card_style}'; use 'pill' or 'dots'")
    hook = plan.get("hook")
    if hook:
        _resolve_photo(hook.get("photo", ""), base)
        if not str(hook.get("headline", "")).strip():
            raise ValueError("hook.headline must be nonempty when hook is provided")
    formulas = plan.get("formulas") or []
    if not 2 <= len(formulas) <= 10:
        raise ValueError("color-formula plan requires 2-10 formulas")
    for idx, fm in enumerate(formulas):
        _resolve_photo(fm.get("photo", ""), base)
        colors = fm.get("colors") or []
        if not 2 <= len(colors) <= 4:
            raise ValueError(f"formula {idx}: provide 2-4 color entries")
        for c in colors:
            hx = c if isinstance(c, str) else c.get("hex", "")
            if not isinstance(hx, str) or not hx.startswith("#") or len(hx) not in (4, 7):
                raise ValueError(f"formula {idx}: invalid hex color '{hx}'")
    return aspect, card_style


def _prepare_audio_and_timings(plan, base, out_dir, voice_model=None, voice_lines=None, tts="auto"):
    audio_dir = out_dir / "audio"
    lines_dir = audio_dir / "lines"
    lines_dir.mkdir(parents=True, exist_ok=True)

    # Collect optional narration lines (hook + each formula + optional summary)
    slots = []
    if plan.get("hook"):
        slots.append(
            (
                "hook",
                0,
                (plan["hook"].get("caption") or "").strip(),
                float(plan["hook"].get("duration", 1.5)),
            )
        )
    for idx, fm in enumerate(plan["formulas"]):
        slots.append(
            ("formula", idx, (fm.get("caption") or "").strip(), float(fm.get("duration", 2.6)))
        )
    if plan.get("summaryWall"):
        sw = plan["summaryWall"]
        slots.append(
            ("summary", 0, (sw.get("caption") or "").strip(), float(sw.get("duration", 2.4)))
        )

    has_voice = any(s[2] for s in slots)
    voice_cfg = (plan.get("global") or {}).get("voice") or {}
    if voice_cfg.get("enabled") is False:
        has_voice = False

    cues = []
    slot_timings = []
    backend_used = "bgm-only"

    if has_voice:
        spoken_indices = [i for i, s in enumerate(slots) if s[2]]
        spoken_texts = [slots[i][2] for i in spoken_indices]
        speed = float(voice_cfg.get("speed", 1.0))
        seed = int(voice_cfg.get("seed", 53))
        api_url = voice_cfg.get("apiUrl")

        wav_paths = []
        if voice_lines:
            vl_path = Path(voice_lines).resolve()
            vl_data = json.loads(vl_path.read_text(encoding="utf-8"))
            entries = vl_data.get("lines") if isinstance(vl_data, dict) else vl_data
            if len(entries) != len(spoken_texts):
                raise ValueError(
                    f"voice_lines count ({len(entries)}) != spoken captions ({len(spoken_texts)})"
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
                    spoken_texts,
                    lines_dir,
                    profile_path=sv.DEFAULT_PROFILE,
                    model_path=voice_model,
                    speed=speed,
                    seed=seed,
                )
            elif backend_used == "remote":
                wav_paths = sv.generate_remote_lines(
                    spoken_texts,
                    lines_dir,
                    api_url=api_url,
                    speed=speed,
                    seed=seed,
                    allow_edge_fallback=(tts == "auto"),
                )
            elif backend_used == "edge":
                wav_paths = sv.generate_edge_lines(
                    spoken_texts,
                    lines_dir,
                    rate=voice_cfg.get("rate"),
                    voice_gender=voice_cfg.get("gender", "female"),
                )
            else:
                raise ValueError(f"unsupported TTS backend: {backend_used}")

        wav_map = dict(zip(spoken_indices, wav_paths))
        t = 0.0
        for i, (kind, idx, text, default_dur) in enumerate(slots):
            st = round(t, 3)
            if i in wav_map:
                dur = sv._probe_duration(wav_map[i])
                c_start = round(t + 0.06, 3)
                c_end = round(c_start + dur, 3)
                cues.append(
                    {
                        "index": len(cues),
                        "start": c_start,
                        "duration": round(dur, 3),
                        "end": c_end,
                        "text": text,
                        "wav": str(wav_map[i]),
                    }
                )
                seg_dur = max(default_dur, dur + 0.34)
            else:
                seg_dur = default_dur
            t += seg_dur
            slot_timings.append((kind, idx, st, round(t, 3)))
        total_duration = round(math.ceil((t + 0.30) * 2) / 2, 1)
        if slot_timings:
            k, idx, st, _ = slot_timings[-1]
            slot_timings[-1] = (k, idx, st, total_duration)
    else:
        t = 0.0
        for kind, idx, _, default_dur in slots:
            st = round(t, 3)
            t += default_dur
            slot_timings.append((kind, idx, st, round(t, 3)))
        total_duration = round(t, 2)

    # Resolve BGM track
    music_cfg = (plan.get("global") or {}).get("music") or {}
    bgm_id = str(music_cfg.get("trackId") or music_cfg.get("id") or "cold-funk").strip()
    bgm_vol = float(music_cfg.get("volume", 0.16 if cues else 0.34))
    tracks_dir = ROOT.parents[1] / "assets/music/tracks"  # shared studio music library
    bgm_path = tracks_dir / f"{bgm_id}.mp3"
    if not bgm_path.is_file():
        bgm_path = tracks_dir / "cold-funk.mp3"

    sfx_click = ROOT / "assets/audio/scrapbook-click.wav"
    sfx_events = [
        (sfx_click, st, 0.22)
        for (k, _, st, _) in slot_timings
        if k == "formula" and st > 0 and sfx_click.is_file()
    ]

    mix_wav = audio_dir / "mix.wav"
    if cues:
        v_inputs = ["-f", "lavfi", "-t", str(total_duration), "-i", "anullsrc=r=44100:cl=stereo"]
        v_filters, v_labels = [], []
        for i, c in enumerate(cues, 1):
            v_inputs += ["-i", c["wav"]]
            ms = int(round(c["start"] * 1000))
            v_filters.append(
                f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms}[v{i}]"
            )
            v_labels.append(f"[v{i}]")
        voice_wav = audio_dir / "voice-track.wav"
        v_filters.append(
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
                *v_inputs,
                "-filter_complex",
                ";".join(v_filters),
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
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume={bgm_vol},afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.4, total_duration - 1.2)}:d=1.2,aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[bgm_raw]",
            "[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v_main][v_sc]",
            "[bgm_raw][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=240:makeup=1[bgm_duck]",
        ]
        sfx_labels = []
        for idx, (sp, st, vol) in enumerate(sfx_events, 2):
            m_inputs += ["-i", str(sp)]
            ms = max(0, int(round(st * 1000)))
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
    else:
        m_inputs = ["-stream_loop", "-1", "-t", str(total_duration), "-i", str(bgm_path)]
        m_filters = [
            f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={bgm_vol},afade=t=in:st=0:d=0.5,afade=t=out:st={max(0.4, total_duration - 1.0)}:d=1.0[bgm]"
        ]
        sfx_labels = []
        for idx, (sp, st, vol) in enumerate(sfx_events, 1):
            m_inputs += ["-i", str(sp)]
            ms = max(0, int(round(st * 1000)))
            m_filters.append(
                f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={vol},adelay={ms}|{ms}[sx{idx}]"
            )
            sfx_labels.append(f"[sx{idx}]")
        m_filters.append(
            "[bgm]"
            + "".join(sfx_labels)
            + f"amix=inputs={1 + len(sfx_events)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.92[out]"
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
    (audio_dir / "cues.json").write_text(
        json.dumps(
            {"backend": backend_used, "total_duration": total_duration, "cues": cues},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return total_duration, cues, slot_timings, backend_used


def _render_html(spec, width, height):
    spec_json = json.dumps(spec, ensure_ascii=False)
    is_tall = height > 1500
    top_pad = 74 if is_tall else 48
    sub_bottom = 220 if is_tall else 148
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
    .full-photo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center 14%; }}
    .vignette {{
      position: absolute; inset: 0; pointer-events: none;
      background: linear-gradient(180deg, rgba(12,12,15,.46) 0%, rgba(12,12,15,.12) 22%, rgba(12,12,15,0) 38%, rgba(12,12,15,0) 72%, rgba(12,12,15,.44) 100%);
    }}

    /* Hook intro (matches p01 1.4w likes centered bold white stroke title) */
    .hook-center {{
      position: absolute; inset: 0; display: flex; flex-direction: column;
      align-items: center; justify-content: center; padding: 0 72px; text-align: center; gap: 18px;
    }}
    .hook-title {{
      font-size: 72px; font-weight: 800; color: #ffffff; line-height: 1.28;
      -webkit-text-stroke: 3px rgba(24,24,28,.75);
      paint-order: stroke fill;
      text-shadow: 0 10px 30px rgba(0,0,0,.55);
      white-space: pre-line;
    }}
    .hook-sub {{
      font-size: 32px; font-weight: 600; color: #f3eba8;
      background: rgba(18,20,24,.72); padding: 10px 26px; border-radius: 999px;
    }}

    /* Top Color Formula Bar (pill style = p01, dots style = p02/p03) */
    .formula-top {{
      position: absolute; top: {top_pad}px; left: 40px; right: 40px;
      display: flex; flex-direction: column; align-items: center; gap: 18px; z-index: 20;
    }}
    .swatch-pill {{
      background: rgba(255,255,255,.94); backdrop-filter: blur(12px);
      border-radius: 999px; padding: 12px 26px;
      display: inline-flex; align-items: center; gap: 18px;
      box-shadow: 0 14px 36px rgba(0,0,0,.26);
    }}
    .swatch-dots-bare {{
      display: inline-flex; align-items: center; gap: 20px; padding: 6px 16px;
    }}
    .dot-unit {{ display: flex; flex-direction: column; align-items: center; gap: 5px; }}
    .dot-circle {{
      width: 96px; height: 96px; border-radius: 50%;
      border: 3px solid rgba(255,255,255,.92);
      box-shadow: 0 10px 24px rgba(0,0,0,.24), inset 0 2px 6px rgba(255,255,255,.18);
    }}
    .swatch-pill .dot-circle {{
      width: 78px; height: 78px; border: 2px solid rgba(0,0,0,.08);
      box-shadow: inset 0 2px 6px rgba(255,255,255,.2);
    }}
    .dot-name {{
      font-size: 22px; font-weight: 600; color: #374151;
    }}
    .swatch-dots-bare .dot-name {{ color: #ffffff; text-shadow: 0 2px 10px rgba(0,0,0,.6); }}
    .plus {{
      font-size: 46px; font-weight: 700; color: #6b7280; margin-top: -18px;
    }}
    .swatch-dots-bare .plus {{ color: #ffffff; text-shadow: 0 3px 12px rgba(0,0,0,.55); }}

    .bilingual-box {{
      display: flex; flex-direction: column; align-items: center; gap: 6px; text-align: center;
      max-width: 920px;
    }}
    .bi-en {{
      font-family: Georgia, "Times New Roman", serif; font-style: italic;
      font-size: 32px; color: #f8f5ec; text-shadow: 0 3px 14px rgba(0,0,0,.65);
    }}
    .bi-zh {{
      font-size: 34px; font-weight: 700; color: #1c1b18;
      background: #f3eba8; padding: 8px 24px; border-radius: 8px;
      box-shadow: 0 8px 22px rgba(0,0,0,.24);
    }}
    .ratio-bar {{
      width: 520px; height: 14px; border-radius: 999px; overflow: hidden;
      display: flex; background: rgba(255,255,255,.35);
      box-shadow: 0 4px 12px rgba(0,0,0,.22);
    }}
    .formula-badge {{
      position: absolute; left: 48px; bottom: {sub_bottom + 84}px;
      background: rgba(18,19,22,.72); color: #f3f4f6; font-size: 26px; font-weight: 600;
      padding: 8px 18px; border-radius: 999px; letter-spacing: .04em; z-index: 20;
    }}

    /* Summary Wall (screenshot-worthy palette cheat sheet) */
    .summary-bg {{
      background: #f4f0e8; color: #1a1a1d; padding: {top_pad}px 56px 140px;
      display: flex; flex-direction: column; gap: 28px;
    }}
    .sum-head {{ text-align: center; }}
    .sum-head h2 {{ font-size: 54px; font-weight: 800; color: #1a1a1d; margin-bottom: 8px; }}
    .sum-head p {{ font-size: 26px; color: #6b655c; }}
    .sum-list {{ display: flex; flex-direction: column; gap: 22px; flex: 1; justify-content: center; }}
    .sum-row {{
      background: #ffffff; border: 1.5px solid #e5dfd3; border-radius: 24px;
      padding: 20px 26px; display: flex; align-items: center; gap: 24px;
      box-shadow: 0 10px 26px rgba(38,32,24,.07);
    }}
    .sum-thumb {{ width: 120px; height: 150px; border-radius: 14px; object-fit: cover; object-position: center 18%; flex-shrink: 0; }}
    .sum-info {{ flex: 1; display: flex; flex-direction: column; gap: 12px; }}
    .sum-title {{ font-size: 32px; font-weight: 700; color: #1a1a1d; }}
    .sum-dots {{ display: flex; align-items: center; gap: 14px; }}
    .sum-dot {{ width: 52px; height: 52px; border-radius: 50%; border: 2px solid rgba(0,0,0,.08); }}
    .sum-plus {{ font-size: 26px; font-weight: 700; color: #9ca3af; }}

    #subtitle-wrap {{
      position: absolute; left: 44px; right: 44px; bottom: {sub_bottom}px;
      display: flex; justify-content: center; z-index: 50; pointer-events: none;
    }}
    #subtitle-text {{
      background: transparent; color: #fff; font-size: 40px; font-weight: 900;
      letter-spacing: 1px; padding: 6px 18px; text-align: center; max-width: 960px;
      line-height: 1.36; paint-order: stroke fill; -webkit-text-stroke: 7px #0f1115;
      filter: drop-shadow(0 4px 14px rgba(0,0,0,.85)); opacity: 0;
    }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="stage">
    <div id="scenes-root"></div>
    {render_cta_bar_html(spec, default_prompt="点赞收藏，配色直接照着穿", floating=True, compact=True)}
    <div id="subtitle-wrap"><div id="subtitle-text"></div></div>
  </div>
  <script>
    const SPEC = {spec_json};
    const root = document.getElementById("scenes-root");
    const subEl = document.getElementById("subtitle-text");
    const clamp01 = (v) => Math.max(0, Math.min(1, v));
    const easeOut = (t) => 1 - Math.pow(1 - clamp01(t), 3);
    const easeBack = (t) => {{ const c = 1.6, x = clamp01(t) - 1; return 1 + (c + 1) * x * x * x + c * x * x; }};

    const nodes = SPEC.scenes.map((sc, idx) => {{
      const el = document.createElement("section");
      el.className = "scene" + (sc.kind === "summary" ? " summary-bg" : "");
      if (sc.kind === "hook") {{
        el.innerHTML = `<img class="full-photo" data-bg src="${{sc.photo}}"><div class="vignette"></div>
          <div class="hook-center">
            <div class="hook-title" data-ht>${{sc.headline}}</div>
            ${{sc.subtitle ? `<div class="hook-sub" data-hs>${{sc.subtitle}}</div>` : ""}}
          </div>`;
      }} else if (sc.kind === "formula") {{
        const cls = SPEC.cardStyle === "dots" ? "swatch-dots-bare" : "swatch-pill";
        const dotsHtml = sc.colors.map((c, i) => {{
          const unit = `<div class="dot-unit" data-dot="${{i}}" style="transform:scale(0)">
            <div class="dot-circle" style="background:${{c.hex}}"></div>
            ${{c.name ? `<span class="dot-name">${{c.name}}</span>` : ""}}
          </div>`;
          return i < sc.colors.length - 1 ? unit + `<span class="plus" data-plus="${{i}}">+</span>` : unit;
        }}).join("");
        const ratioHtml = sc.colors.some(c => c.ratio)
          ? `<div class="ratio-bar" data-ratio>${{sc.colors.map(c => `<div style="flex:${{c.ratio || 1}};background:${{c.hex}}"></div>`).join("")}}</div>`
          : "";
        el.innerHTML = `<img class="full-photo" data-bg src="${{sc.photo}}"><div class="vignette"></div>
          <div class="formula-top">
            <div class="${{cls}}" data-bar>${{dotsHtml}}</div>
            ${{ratioHtml}}
            ${{(sc.enNote || sc.zhNote) ? `<div class="bilingual-box" data-bi>
              ${{sc.enNote ? `<div class="bi-en">${{sc.enNote}}</div>` : ""}}
              ${{sc.zhNote ? `<div class="bi-zh">${{sc.zhNote}}</div>` : ""}}
            </div>` : ""}}
          </div>
          <div class="formula-badge">${{String(sc.order).padStart(2, "0")}} / ${{String(SPEC.formulaCount).padStart(2, "0")}} · ${{sc.label || "配色公式"}}</div>`;
      }} else if (sc.kind === "summary") {{
        const rows = SPEC.formulas.map((fm, i) => {{
          const ds = fm.colors.map((c, ci) => `<div class="sum-dot" style="background:${{c.hex}}"></div>` + (ci < fm.colors.length - 1 ? `<span class="sum-plus">+</span>` : "")).join("");
          return `<div class="sum-row" data-srow="${{i}}" style="opacity:0">
            <img class="sum-thumb" src="${{fm.photo}}">
            <div class="sum-info">
              <div class="sum-title">${{String(i + 1).padStart(2, "0")}}. ${{fm.label || fm.zhNote || "配色公式"}}</div>
              <div class="sum-dots">${{ds}}</div>
            </div>
          </div>`;
        }}).join("");
        el.innerHTML = `<div class="sum-head"><h2>${{sc.title || "本季万能配色速查卡"}}</h2><p>${{sc.subtitle || "截图保存 · 照着穿不出错"}}</p></div><div class="sum-list">${{rows}}</div>`;
      }}
      root.appendChild(el);
      return {{ sc, el }};
    }});

    window.__seek = function(sec) {{
      const t = Math.max(0, Math.min(SPEC.totalDuration, Number(sec) || 0));
      nodes.forEach(({{ sc, el }}) => {{
        const active = t >= sc.start && (t < sc.end || (sc.end >= SPEC.totalDuration && t <= SPEC.totalDuration));
        el.style.opacity = active ? "1" : "0";
        if (!active) return;
        const lt = t - sc.start;
        const dur = Math.max(0.1, sc.end - sc.start);
        const p = clamp01(lt / dur);
        const bg = el.querySelector("[data-bg]");
        if (bg) bg.style.transform = `scale(${{1.06 - 0.06 * p}})`;

        if (sc.kind === "hook") {{
          const ht = el.querySelector("[data-ht]");
          const q = easeBack(lt / 0.24);
          // Frame-0 rule: opening headline visible immediately at t=0.00s
          ht.style.opacity = "1";
          ht.style.transform = `scale(${{0.95 + 0.05 * clamp01(q)}})`;
        }} else if (sc.kind === "formula") {{
          const bar = el.querySelector("[data-bar]");
          const bp = easeOut(lt / 0.22);
          bar.style.opacity = String(bp);
          bar.style.transform = `translateY(${{-22 * (1 - bp)}}px)`;
          el.querySelectorAll("[data-dot]").forEach((d, i) => {{
            const s = easeBack((lt - 0.06 - i * 0.10) / 0.20);
            d.style.transform = `scale(${{Math.max(0, s)}})`;
          }});
          const bi = el.querySelector("[data-bi]");
          if (bi) {{
            const qp = easeOut((lt - 0.18) / 0.24);
            bi.style.opacity = String(qp);
            bi.style.transform = `translateY(${{14 * (1 - qp)}}px)`;
          }}
        }} else if (sc.kind === "summary") {{
          el.querySelectorAll("[data-srow]").forEach((r, i) => {{
            const q = easeOut((lt - 0.10 - i * 0.16) / 0.34);
            r.style.opacity = String(q);
            r.style.transform = `translateY(${{24 * (1 - q)}}px)`;
          }});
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


def prepare_color_formula(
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
    aspect, card_style = validate_color_formula_plan(plan, base)
    width, height = ASPECT_DIMENSIONS[aspect]

    out_dir = Path(output).resolve()
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    cache = {}

    total_duration, cues, slot_timings, backend_used = _prepare_audio_and_timings(
        plan, base, out_dir, voice_model=voice_model, voice_lines=voice_lines, tts=tts
    )

    staged_formulas = []
    for fm in plan["formulas"]:
        colors = []
        for c in fm["colors"]:
            if isinstance(c, str):
                colors.append({"hex": c, "name": "", "ratio": 0})
            else:
                colors.append(
                    {"hex": c["hex"], "name": c.get("name", ""), "ratio": c.get("ratio", 0)}
                )
        staged_formulas.append(
            {
                "photo": _stage_photo(_resolve_photo(fm["photo"], base), assets_dir, cache),
                "colors": colors,
                "label": fm.get("label", ""),
                "enNote": fm.get("enNote", ""),
                "zhNote": fm.get("zhNote", ""),
            }
        )

    scenes = []
    for kind, idx, st, ed in slot_timings:
        if kind == "hook":
            hk = plan["hook"]
            scenes.append(
                {
                    "kind": "hook",
                    "start": st,
                    "end": ed,
                    "photo": _stage_photo(_resolve_photo(hk["photo"], base), assets_dir, cache),
                    "headline": hk["headline"],
                    "subtitle": hk.get("subtitle", ""),
                }
            )
        elif kind == "formula":
            sf = staged_formulas[idx]
            scenes.append({"kind": "formula", "order": idx + 1, "start": st, "end": ed, **sf})
        elif kind == "summary":
            sw = plan["summaryWall"]
            scenes.append(
                {
                    "kind": "summary",
                    "start": st,
                    "end": ed,
                    "title": sw.get("title", "本季万能配色速查卡"),
                    "subtitle": sw.get("subtitle", "截图保存 · 照着穿不出错"),
                }
            )

    spec = {
        "title": plan.get("title", "穿搭配色公式色卡"),
        "aspect": aspect,
        "cardStyle": card_style,
        "width": width,
        "height": height,
        "fps": int(plan.get("fps", 30)),
        "totalDuration": total_duration,
        "formulaCount": len(staged_formulas),
        "formulas": staged_formulas,
        "scenes": scenes,
        "cues": [{"start": c["start"], "end": c["end"], "text": c["text"]} for c in cues],
        **({"cta": plan["cta"]} if "cta" in plan else {}),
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
        "mechanism": "color-formula",
        "aspect": aspect,
        "cardStyle": card_style,
        "width": width,
        "height": height,
        "fps": spec["fps"],
        "duration": total_duration,
        "formulas": len(staged_formulas),
        "cues": len(cues),
        "tts_backend": backend_used,
        "audio_mix": "audio/mix.wav",
        "html": "index.html",
    }
    (out_dir / "receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return receipt
