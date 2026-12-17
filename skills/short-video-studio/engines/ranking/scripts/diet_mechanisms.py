#!/usr/bin/env python3
# ruff: noqa: E402
"""List / ranking presentation forms (topic-neutral; copy comes from the spec):
- tier-list (D1: '从夯到拉' 5-Tier Ranking Table, default 1080x1440 3:4 portrait, optional 9:16 / 16:9)
- red-black-cards (D2: Minimalist Studio White Red-vs-Black Flashcards, default 1080x1440 3:4 portrait, optional 1:1 / 9:16)
- equal-kcal-pk (D3: Equal-Calorie Split-Screen Portion Comparison PK, default 1080x1440 3:4 portrait, optional 9:16)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from generic_fields import (
    build_subtitle_cues,
    item_desc,
    item_meta,
    labels,
    resolve_image,
    spoken_subtitle,
)

_STUDIO_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js

TIER_DEFS = [
    {"key": "夯", "label": "夯", "color": "#ef4444", "text": "#111"},
    {"key": "顶级", "label": "顶级", "color": "#fb923c", "text": "#111"},
    {"key": "人上人", "label": "人上人", "color": "#fde047", "text": "#111"},
    {"key": "NPC", "label": "NPC", "color": "#e5e7eb", "text": "#111"},
    {"key": "拉完了", "label": "拉完了", "color": "#ffffff", "text": "#111"},
]


def _tier_defs(spec: dict) -> list[dict]:
    """Five tier rows; spec['tiers'] may rename them (strings or {label,color,text})."""
    custom = spec.get("tiers")
    if not custom:
        return TIER_DEFS
    out = []
    for i, base in enumerate(TIER_DEFS):
        if i < len(custom):
            c = custom[i]
            c = {"label": c} if isinstance(c, str) else dict(c)
            label = str(c.get("label") or base["label"])
            out.append(
                {
                    "key": label,
                    "label": label,
                    "color": c.get("color", base["color"]),
                    "text": c.get("text", base["text"]),
                }
            )
        else:
            out.append(base)
    return out


def _split_tier_title(title: str, spec: dict) -> tuple[str, str]:
    """Split a tier-list title into (crimson_highlight_prefix, stark_white_suffix) for impact slam."""
    if spec.get("introHighlight") and spec.get("introSuffix"):
        return str(spec["introHighlight"]), str(spec["introSuffix"])
    m = re.match(r"^(.+?)(「.+)$", title)
    if m:
        return m.group(1), m.group(2)
    idx = title.find("从夯到拉")
    if idx > 0:
        return title[:idx], title[idx:]
    mid = max(2, len(title) // 2)
    return title[:mid], title[mid:]


def _extract_first_int(text: str, default: int = 200) -> int:
    m = re.search(r"(\d+)", str(text))
    return int(m.group(1)) if m else default


def mix_diet_audio(
    bgm_track: Path,
    total_dur: float,
    bgm_vol: float,
    audio_clips: list[dict],
    sfx_cues: list[dict],
    out_wav: Path,
    work_dir: Path,
) -> None:
    bgm_wav = work_dir / "bgm_bed.wav"
    fade_out = max(0.4, total_dur - 1.5)
    fc_bgm = (
        f"[0:a]atrim=start=12:duration={total_dur:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates=44100:channel_layouts=stereo,"
        f"lowpass=f=4500,volume={bgm_vol:.3f},"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.3f}:d=1.5[out]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(bgm_track),
            "-filter_complex",
            fc_bgm,
            "-map",
            "[out]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(bgm_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    inputs = ["-i", str(bgm_wav)]
    parts = ["[0:a]aformat=sample_rates=44100:channel_layouts=stereo[bg]"]
    labels = ["[bg]"]
    idx = 1
    for clip in audio_clips:
        inputs += ["-i", clip["wav"]]
        ms = int(round(clip["start"] * 1000))
        lbl = f"[v{idx}]"
        parts.append(
            f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=1.22,adelay={ms}|{ms}{lbl}"
        )
        labels.append(lbl)
        idx += 1
    for cue in sfx_cues:
        inputs += ["-i", cue["file"]]
        ms = int(round(cue["time"] * 1000))
        lbl = f"[s{idx}]"
        parts.append(
            f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={cue['vol']},adelay={ms}|{ms}{lbl}"
        )
        labels.append(lbl)
        idx += 1

    parts.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95[mix]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(parts),
            "-map",
            "[mix]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(out_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def compile_tier_list(
    spec: dict,
    spec_dir: Path,
    project_dir: Path,
    synthesize_fn,
    probe_fn,
    copy_asset_fn,
    sfx_dir: Path,
    bgm_track: Path,
) -> dict:
    """Compile D1: '从夯到拉' 5-Tier Ranking Table (default 1080x1440 3:4 portrait; optional 9:16 / 16:9)."""
    aspect = str(spec.get("aspect", "3:4")).strip()
    is_landscape = aspect == "16:9"
    if is_landscape:
        width, height = 1280, 720
    elif aspect == "9:16":
        width, height = 1080, 1920
    else:
        width, height = 1080, 1440
    voice_dir = project_dir / "audio_parts"
    texts = [spec["hookSpoken"]] + [it["spoken"] for it in spec["items"]] + [spec["outroSpoken"]]
    wavs = synthesize_fn(
        texts,
        voice_dir,
        spec.get("ttsMode", "auto"),
        spec.get("ttsRate"),
        voice_gender=spec.get("voiceGender", "male"),
    )

    hook_wav, item_wavs, outro_wav = wavs[0], wavs[1:-1], wavs[-1]
    audio_clips = []
    sfx_cues = []

    hook_dur = probe_fn(hook_wav)
    intro_end = round(max(1.65, hook_dur + 0.32), 3)
    audio_clips.append({"wav": str(hook_wav), "start": 0.08})
    # Multi-layered opening SFX: anime whoosh -> heavy title slam -> fanned card clicks -> transition sweep
    sfx_cues.append({"file": str(sfx_dir / "sfx-whoosh.wav"), "time": 0.02, "vol": 0.50})
    sfx_cues.append({"file": str(sfx_dir / "sfx-ding.wav"), "time": 0.14, "vol": 0.38})
    sfx_cues.append({"file": str(sfx_dir / "sfx-pop.wav"), "time": 0.36, "vol": 0.36})
    sfx_cues.append({"file": str(sfx_dir / "scrapbook-click.wav"), "time": 0.54, "vol": 0.34})
    sfx_cues.append(
        {
            "file": str(sfx_dir / "sfx-whoosh.wav"),
            "time": max(0.85, round(intro_end - 0.28, 3)),
            "vol": 0.44,
        }
    )
    t = intro_end

    tier_defs = _tier_defs(spec)
    top_tier = tier_defs[0]["key"]
    tier_counts = {td["key"]: 0 for td in tier_defs}
    tier_index_map = {td["key"]: idx for idx, td in enumerate(tier_defs)}
    tl_labels = labels(
        spec,
        {
            "disclaimer": "注：个人主观分级，仅供参考",
            "outroHeader": "✅ 一句话总结",
            "outroRule": "优先选前两档，最后一档能避就避。",
            "introKicker": "⚡ 硬核测评 · 五档定级不恰饭",
        },
    )

    hook_sub = spoken_subtitle(spec, spec["hookSpoken"], spec.get("hookSub"))
    sub_segments = [(hook_sub, 0.06, round(0.06 + hook_dur, 3), intro_end)]
    items_meta = []
    allow_tc = bool(spec.get("allowTextCards"))
    for idx, (it, wpath) in enumerate(zip(spec["items"], item_wavs)):
        img_rel = resolve_image(
            copy_asset_fn, spec_dir, project_dir, it, idx, allow_text_cards=allow_tc
        )
        dur = probe_fn(wpath)
        s_start = round(t, 3)
        s_end = round(s_start + dur + 0.34, 3)
        fly_at = round(s_end - 0.42, 3)

        v_start = round(s_start + 0.08, 3)
        audio_clips.append({"wav": str(wpath), "start": v_start})
        sfx_cues.append(
            {"file": str(sfx_dir / "sfx-pop.wav"), "time": round(s_start + 0.03, 3), "vol": 0.36}
        )
        sfx_cues.append({"file": str(sfx_dir / "sfx-whoosh.wav"), "time": fly_at, "vol": 0.42})
        sfx_cues.append(
            {
                "file": str(
                    sfx_dir / ("sfx-ding.wav" if it["tier"] == top_tier else "scrapbook-click.wav")
                ),
                "time": round(fly_at + 0.22, 3),
                "vol": 0.38,
            }
        )

        tier_key = it["tier"] if it["tier"] in tier_index_map else tier_defs[2]["key"]
        t_row = tier_index_map[tier_key]
        t_col = tier_counts[tier_key]
        tier_counts[tier_key] += 1
        item_sub = spoken_subtitle(spec, it["spoken"], it.get("sub"))
        sub_segments.append((item_sub, s_start, round(v_start + dur, 3), s_end))

        items_meta.append(
            {
                "idx": idx,
                "name": it["name"],
                "tier": tier_key,
                "tierRow": t_row,
                "tierCol": t_col,
                "meta": item_meta(it),
                "sub": item_sub,
                "image": img_rel,
                "start": s_start,
                "flyAt": fly_at,
                "end": s_end,
            }
        )
        t = s_end

    outro_dur = probe_fn(outro_wav)
    outro_start = round(t, 3)
    total_dur = round(outro_start + outro_dur + 0.85, 2)
    outro_v_start = round(outro_start + 0.10, 3)
    audio_clips.append({"wav": str(outro_wav), "start": outro_v_start})
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-ding.wav"), "time": round(outro_start + 0.04, 3), "vol": 0.38}
    )
    outro_sub = spoken_subtitle(spec, spec["outroSpoken"], spec.get("outroSub"))
    sub_segments.append((outro_sub, outro_start, round(outro_v_start + outro_dur, 3), total_dur))
    tier_sub_cues = build_subtitle_cues(sub_segments, max_chars=24 if is_landscape else 20)

    mix_diet_audio(
        bgm_track,
        total_dur,
        float(spec.get("bgmVolume", 0.20)),
        audio_clips,
        sfx_cues,
        project_dir / "assets/audio.wav",
        voice_dir,
    )

    intro_hl, intro_rest = _split_tier_title(spec["title"], spec)

    # Intro 5-tier preview pills & fanned candidate cards
    intro_tier_pills = []
    for p_idx, td in enumerate(tier_defs):
        intro_tier_pills.append(
            f'<span class="it-pill" id="itp-{p_idx}" style="background:{td["color"]}; color:{td["text"]};">{td["label"]}</span>'
        )

    preview_items = items_meta[:6]
    n_prev = max(1, len(preview_items))
    deck_step = 126 if is_landscape else 142
    intro_deck_html = []
    for p_idx, pim in enumerate(preview_items):
        spread = p_idx - (n_prev - 1) / 2.0
        offset_x = round(spread * deck_step, 1)
        rot_deg = round(spread * 4.2, 1)
        arc_y = round(abs(spread) * 10, 1)
        intro_deck_html.append(f"""
        <div class="deck-card" id="dc-{p_idx}" data-ox="{offset_x}" data-oy="{arc_y}" data-rot="{rot_deg}">
          <div class="dc-qmark">?</div>
          <img src="{pim["image"]}" alt="{pim["name"]}" />
          <div class="dc-name">{pim["name"]}</div>
        </div>""")

    rows_html = []
    for r_idx, td in enumerate(tier_defs):
        rows_html.append(f"""
        <div class="tier-row" id="trow-{r_idx}">
          <div class="tier-label" style="background:{td["color"]}; color:{td["text"]};">{td["label"]}</div>
          <div class="tier-cells" id="tcells-{r_idx}"></div>
        </div>""")

    if is_landscape:
        table_left, table_top, table_w, row_h, label_w = 34, 64, 604, 104, 124
        show_left, show_top, show_w, show_h = 678, 64, 568, 520
        chip_w, chip_h, chip_img_h, chip_step = 86, 84, 62, 96
        chip_start_x, chip_start_y = 915, 265
        intro_pad_top, headline_fs, sub_bottom, sub_fs = 44, 74, 24, 38
    else:
        table_left, table_top, table_w, row_h, label_w = 34, 92, 1012, 110, 154
        show_left, show_top, show_w = 34, 668, 1012
        show_h = 586 if height <= 1500 else 920
        chip_w, chip_h, chip_img_h, chip_step = 90, 90, 66, 98
        chip_start_x, chip_start_y = 495, show_top + show_h // 2 - 45
        intro_pad_top = 185 if height <= 1500 else 360
        headline_fs, sub_bottom, sub_fs = 82, 56 if height <= 1500 else 110, 44
    table_h = row_h * 5
    cx_bg, cy_bg = width // 2, int(height * 0.36)

    showcase_html = []
    chips_html = []
    for im in items_meta:
        target_x = table_left + label_w + 12 + im["tierCol"] * chip_step
        target_y = table_top + im["tierRow"] * row_h + (row_h - chip_h) // 2
        showcase_html.append(f"""
      <div class="show-card" id="show-{im["idx"]}">
        <div class="show-img-wrap">
          <img src="{im["image"]}" alt="{im["name"]}" />
          {f'<div class="show-kcal-pill">{im["meta"]}</div>' if im["meta"] else ""}
        </div>
        <div class="show-title">{im["name"]}</div>
      </div>""")
        chips_html.append(f"""
      <div class="fly-chip" id="chip-{im["idx"]}" data-tx="{target_x}" data-ty="{target_y}">
        <img src="{im["image"]}" alt="{im["name"]}" />
        <span>{im["name"]}</span>
      </div>""")

    items_json = json.dumps(items_meta, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{spec["title"]}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px; height: {height}px; overflow: hidden; background: #090b10;
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; background: #090b10; }}
    #stageWrap {{ position: absolute; inset: 0; width: {width}px; height: {height}px; }}
    #bgLines {{ position: absolute; inset: 0; width: {width}px; height: {height}px; z-index: 1; pointer-events: none; }}

    /* Full-Screen High-Impact Opening Layer */
    .intro-slam {{
      position: absolute; inset: 0; z-index: 24;
      display: flex; flex-direction: column; align-items: center;
      padding: {intro_pad_top}px 44px 0; pointer-events: none;
      background: radial-gradient(ellipse 75% 65% at 50% 42%, rgba(239,68,68,0.22) 0%, rgba(88,28,135,0.16) 46%, rgba(9,11,16,0.72) 100%);
    }}
    .intro-kicker {{
      font-size: 24px; font-weight: 900; letter-spacing: 4px; color: #fde047;
      background: rgba(15,18,28,0.88); border: 2px solid rgba(253,224,71,0.65);
      padding: 8px 28px; border-radius: 99px;
      box-shadow: 0 0 28px rgba(253,224,71,0.32);
    }}
    .slam-headline {{
      margin-top: 22px; text-align: center; line-height: 1.18;
      font-size: {headline_fs}px; font-weight: 900; letter-spacing: 3px;
      filter: drop-shadow(0 12px 28px rgba(0,0,0,0.95));
    }}
    .slam-red {{
      display: inline-block; color: #ff3b3b;
      paint-order: stroke fill; -webkit-text-stroke: 9px #000;
      text-shadow: 0 0 34px rgba(239,68,68,0.75), 0 8px 20px #000;
      margin-right: 8px;
    }}
    .slam-white {{
      display: inline-block; color: #ffffff;
      paint-order: stroke fill; -webkit-text-stroke: 9px #000;
      text-shadow: 0 8px 22px #000;
    }}
    .intro-tier-strip {{
      margin-top: 26px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap; justify-content: center;
    }}
    .it-pill {{
      font-size: 24px; font-weight: 900; padding: 7px 22px; border-radius: 10px;
      border: 2.5px solid #111827; box-shadow: 0 6px 0 #000;
    }}
    .intro-deck {{
      position: relative; width: {920 if is_landscape else 960}px; height: {240 if is_landscape else 280}px; margin-top: {26 if is_landscape else 46}px;
    }}
    .deck-card {{
      position: absolute; left: 50%; top: 14px; width: {146 if is_landscape else 160}px; height: {184 if is_landscape else 206}px;
      margin-left: {-73 if is_landscape else -80}px; background: #ffffff; border-radius: 14px;
      border: 3px solid #111827; padding: 8px 8px 6px;
      box-shadow: 0 18px 36px rgba(0,0,0,0.72);
      display: flex; flex-direction: column; align-items: center; opacity: 0;
    }}
    .deck-card img {{
      width: 100%; height: {126 if is_landscape else 144}px; object-fit: contain; background: #f8fafc; border-radius: 8px;
    }}
    .dc-name {{
      margin-top: 6px; font-size: 16px; font-weight: 900; color: #111827;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;
    }}
    .dc-qmark {{
      position: absolute; top: -12px; right: -10px; width: 32px; height: 32px;
      border-radius: 50%; background: #ef4444; color: #fff; border: 2.5px solid #111;
      font-size: 19px; font-weight: 900; display: flex; align-items: center; justify-content: center;
    }}
    .flash-wipe {{
      position: absolute; inset: 0; background: #ffffff; z-index: 28; opacity: 0; pointer-events: none;
    }}

    .top-bar {{
      position: absolute; top: {14 if is_landscape else 26}px; left: 34px; right: 34px; z-index: 15;
      display: flex; justify-content: space-between; align-items: center; opacity: 0;
    }}
    .topic-badge {{
      font-size: {24 if is_landscape else 30}px; font-weight: 900; color: #fde047; letter-spacing: 2px;
    }}
    .disclaimer {{ font-size: {16 if is_landscape else 18}px; color: rgba(255,255,255,0.68); font-weight: 600; }}

    /* 5-Row Tier-List Table */
    .tier-table {{
      position: absolute; left: {table_left}px; top: {table_top}px; width: {table_w}px; height: {table_h}px;
      z-index: 10; border: 2px solid #1f242d; background: #c5c9d0;
      display: flex; flex-direction: column;
      box-shadow: 0 20px 50px rgba(0,0,0,0.65); opacity: 0;
    }}
    .tier-row {{
      height: {row_h}px; display: flex; border-bottom: 2px solid #232730;
    }}
    .tier-row:last-child {{ border-bottom: none; }}
    .tier-label {{
      width: {label_w}px; flex-shrink: 0; display: flex; align-items: center; justify-content: center;
      font-size: {32 if is_landscape else 34}px; font-weight: 900; border-right: 2px solid #232730; letter-spacing: 1px;
    }}
    .tier-cells {{ flex: 1; background: #c8ccd3; position: relative; }}

    /* Active Item Showcase Card */
    .show-card {{
      position: absolute; left: {show_left}px; top: {show_top}px; width: {show_w}px; height: {show_h}px;
      background: #ffffff; border-radius: 18px; padding: 20px;
      box-shadow: 0 24px 60px rgba(0,0,0,0.72); z-index: 12; opacity: 0;
      display: flex; flex-direction: column;
    }}
    .show-img-wrap {{
      position: relative; flex: 1; border-radius: 12px; overflow: hidden; background: #f7f7f7;
    }}
    .show-img-wrap img {{ width: 100%; height: 100%; object-fit: contain; }}
    .show-kcal-pill {{
      position: absolute; top: 14px; right: 14px;
      background: rgba(15, 18, 26, 0.86); color: #fde047;
      font-size: 22px; font-weight: 800; padding: 7px 18px; border-radius: 99px;
    }}
    .show-title {{
      margin-top: 14px; text-align: center; font-size: {36 if is_landscape else 44}px; font-weight: 900; color: #111827;
    }}

    /* Persistent Flying Thumbnail Chips */
    .fly-chip {{
      position: absolute; left: {chip_start_x}px; top: {chip_start_y}px; width: {chip_w}px; height: {chip_h}px;
      background: #ffffff; border-radius: 10px; border: 2px solid #111827;
      overflow: hidden; z-index: 22; opacity: 0;
      box-shadow: 0 6px 16px rgba(0,0,0,0.35);
      display: flex; flex-direction: column;
    }}
    .fly-chip img {{ width: 100%; height: {chip_img_h}px; object-fit: cover; }}
    .fly-chip span {{
      height: {chip_h - chip_img_h - 2}px; font-size: 13px; font-weight: 800; color: #111;
      text-align: center; line-height: {chip_h - chip_img_h - 2}px; background: #f3f4f6;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 0 2px;
    }}

    /* Outro Highlight Banner */
    .outro-panel {{
      position: absolute; left: {show_left}px; top: {show_top}px; width: {show_w}px; height: {show_h}px;
      border-radius: 18px; background: linear-gradient(155deg, #161d2b, #0e131d);
      border: 2px solid rgba(250, 204, 21, 0.55); padding: 40px;
      z-index: 14; opacity: 0; display: flex; flex-direction: column; justify-content: center; gap: 20px;
    }}
    .outro-h {{ font-size: {38 if is_landscape else 46}px; font-weight: 900; color: #fde047; }}
    .outro-p {{ font-size: {25 if is_landscape else 32}px; line-height: 1.6; color: #e5e7eb; font-weight: 600; }}

    /* Bottom Douyin Subtitle */
    .sub-bar {{
      position: absolute; bottom: {sub_bottom}px; left: 40px; right: 40px; text-align: center; z-index: 30;
    }}
    .douyin-sub {{
      display: inline-block; font-size: {sub_fs}px; font-weight: 900; color: #fff;
      line-height: 1.35; paint-order: stroke fill; -webkit-text-stroke: 7px #000;
      text-shadow: 0 4px 14px rgba(0,0,0,0.9);
    }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="tier-list" data-start="0" data-duration="{total_dur}" data-width="{width}" data-height="{height}">
    <div id="stageWrap">
      <canvas id="bgLines" width="{width}" height="{height}" data-layout-ignore></canvas>

      <div class="intro-slam" id="introSlam">
        <div class="intro-kicker" id="introKicker">{tl_labels["introKicker"]}</div>
        <div class="slam-headline">
          <span class="slam-red" id="slamRed">{intro_hl}</span><span class="slam-white" id="slamWhite">{intro_rest}</span>
        </div>
        <div class="intro-tier-strip">
          {"".join(intro_tier_pills)}
        </div>
        <div class="intro-deck">
          {"".join(intro_deck_html)}
        </div>
      </div>

      <div class="flash-wipe" id="flashWipe" data-layout-ignore></div>

      <div class="top-bar" id="topBar">
        <div class="topic-badge">{spec["title"]}</div>
        <div class="disclaimer">{tl_labels["disclaimer"]}</div>
      </div>

      <div class="tier-table" id="tierTable">
        {"".join(rows_html)}
      </div>

      {"".join(showcase_html)}
      {"".join(chips_html)}

      <div class="outro-panel" id="outroPanel">
        <div class="outro-h">{tl_labels["outroHeader"]}</div>
        <div class="outro-p">{tl_labels["outroRule"]}</div>
        {render_cta_bar_html(spec, default_prompt="点赞收藏，下次直接避雷", compact=True)}
      </div>

      <div class="sub-bar"><div class="douyin-sub" id="subText">{tier_sub_cues[0]["text"] if tier_sub_cues else hook_sub}</div></div>
    </div>
    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const OUTRO_START = {outro_start};
    const ITEMS = {items_json};
    const N_PREV = {n_prev};
    const SUB_CUES = {json.dumps(tier_sub_cues, ensure_ascii=False)};

    const canvas = document.getElementById('bgLines');
    const ctx = canvas.getContext('2d');
    const W = {width}, H = {height};
    function drawBg(t) {{
      ctx.fillStyle = '#090b10';
      ctx.fillRect(0, 0, W, H);

      if (t < INTRO_END) {{
        // High-energy anime diagonal rain streaks + radial speed lines + shockwave ring!
        const cx = {cx_bg}, cy = {cy_bg};
        for (let i = 0; i < 54; i++) {{
          const ang = (i / 54) * Math.PI * 2;
          const pulse = ((t * 4.2 + i * 0.19) % 1);
          const r1 = 150 + pulse * 140;
          const r2 = Math.hypot(W, H) * 0.72;
          const alpha = (0.10 + (1 - pulse) * 0.36).toFixed(3);
          ctx.strokeStyle = i % 3 === 0 ? `rgba(239,68,68,${{alpha}})` : `rgba(255,255,255,${{alpha}})`;
          ctx.lineWidth = 1.2 + (i % 3) * 1.1;
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1);
          ctx.lineTo(cx + Math.cos(ang) * r2, cy + Math.sin(ang) * r2);
          ctx.stroke();
        }}
        // Diagonal anime rain slashes
        ctx.strokeStyle = 'rgba(255,255,255,0.28)';
        ctx.lineWidth = 2;
        for (let i = 0; i < 42; i++) {{
          const px = ((i * 97 + t * 520) % (W + 280)) - 140;
          const py = ((i * 61 + t * 680) % (H + 180)) - 90;
          ctx.beginPath();
          ctx.moveTo(px, py);
          ctx.lineTo(px - 34, py + 48);
          ctx.stroke();
        }}
        // Impact shockwave ring on title slam (0.18s .. 0.95s)
        if (t >= 0.18 && t <= 1.05) {{
          const p = (t - 0.18) / 0.87;
          ctx.strokeStyle = `rgba(253,224,71,${{((1 - p) * 0.65).toFixed(3)}})`;
          ctx.lineWidth = 6 * (1 - p) + 1;
          ctx.beginPath();
          ctx.arc(cx, cy - 80, 60 + p * 540, 0, Math.PI * 2);
          ctx.stroke();
        }}
      }} else {{
        ctx.strokeStyle = 'rgba(255,255,255,0.06)';
        ctx.lineWidth = 1.5;
        for (let i = -4; i < 20; i++) {{
          const offset = (t * 45) % 90;
          const x = i * 90 + offset;
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x - 260, H); ctx.stroke();
        }}
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});

    // Opening Slam VFX Sequence (0 .. INTRO_END) — Frame-0 rule: main headline visible immediately at t=0.00s
    tl.fromTo('#introKicker', {{ y: -8, opacity: 1, scale: 0.96 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.18, ease: 'back.out(1.8)' }}, 0);
    tl.fromTo('#slamRed', {{ scale: 1.08, opacity: 1, x: 0 }}, {{ scale: 1, opacity: 1, x: 0, duration: 0.18, ease: 'power4.out' }}, 0);
    tl.fromTo('#slamWhite', {{ scale: 1.08, opacity: 1, x: 0 }}, {{ scale: 1, opacity: 1, x: 0, duration: 0.20, ease: 'back.out(1.6)' }}, 0);

    // Camera impact micro-shake when headline slams
    tl.to('#stageWrap', {{ x: -7, y: 5, duration: 0.04 }}, 0.16)
      .to('#stageWrap', {{ x: 6, y: -5, duration: 0.04 }}, 0.20)
      .to('#stageWrap', {{ x: -4, y: 3, duration: 0.04 }}, 0.24)
      .to('#stageWrap', {{ x: 0, y: 0, duration: 0.04 }}, 0.28);

    // 5 Tier pills cascade pop
    for (let i = 0; i < 5; i++) {{
      tl.fromTo('#itp-' + i, {{ scale: 0, y: 18, opacity: 0 }}, {{ scale: 1, y: 0, opacity: 1, duration: 0.18, ease: 'back.out(2.0)' }}, 0.24 + i * 0.045);
    }}

    // Fanned preview deck deal-out
    for (let i = 0; i < N_PREV; i++) {{
      const el = document.getElementById('dc-' + i);
      const ox = parseFloat(el.getAttribute('data-ox'));
      const oy = parseFloat(el.getAttribute('data-oy'));
      const rot = parseFloat(el.getAttribute('data-rot'));
      tl.fromTo('#dc-' + i,
        {{ x: 0, y: 110, rotation: 0, scale: 0.58, opacity: 0 }},
        {{ x: ox, y: oy, rotation: rot, scale: 1, opacity: 1, duration: 0.26, ease: 'back.out(1.55)' }},
        0.38 + i * 0.045
      );
    }}

    // Flash-zoom transition from Intro into 5-Row Tier-List Table
    const wipeT = Math.max(0.85, INTRO_END - 0.28);
    tl.to('#introSlam', {{ scale: 1.28, opacity: 0, duration: 0.22, ease: 'power2.in' }}, wipeT);
    tl.fromTo('#flashWipe', {{ opacity: 0 }}, {{ opacity: 0.52, duration: 0.08, yoyo: true, repeat: 1 }}, wipeT + 0.06);
    tl.to('#topBar', {{ opacity: 1, duration: 0.18 }}, wipeT + 0.10);
    tl.to('#tierTable', {{ opacity: 1, duration: 0.16 }}, wipeT + 0.08);
    for (let r = 0; r < 5; r++) {{
      tl.fromTo('#trow-' + r, {{ x: -55, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.20, ease: 'power3.out' }}, wipeT + 0.08 + r * 0.035);
    }}

    // Main Item Showcases & Flying Thumbnails
    ITEMS.forEach((im) => {{
      const showSel = '#show-' + im.idx;
      const chipSel = '#chip-' + im.idx;
      const chipEl = document.querySelector(chipSel);
      const tx = parseFloat(chipEl.getAttribute('data-tx'));
      const ty = parseFloat(chipEl.getAttribute('data-ty'));

      tl.fromTo(showSel, {{ opacity: 0, scale: 0.90, x: 30 }}, {{ opacity: 1, scale: 1, x: 0, duration: 0.30, ease: 'back.out(1.4)' }}, im.start);
      tl.to(showSel, {{ opacity: 0, scale: 0.85, duration: 0.24 }}, im.flyAt + 0.06);

      tl.fromTo(chipSel,
        {{ opacity: 0, left: {chip_start_x}, top: {chip_start_y}, scale: 1.8 }},
        {{ opacity: 1, left: tx, top: ty, scale: 1.0, duration: 0.42, ease: 'back.out(1.35)' }},
        im.flyAt
      );
    }});

    tl.fromTo('#outroPanel', {{ opacity: 0, x: 24 }}, {{ opacity: 1, x: 0, duration: 0.38, ease: 'power2.out' }}, OUTRO_START);
    {render_cta_gsap_js("OUTRO_START")}

    const subEl = document.getElementById('subText');
    function syncTierFrame(c) {{
      drawBg(c);
      let curSub = SUB_CUES.length ? SUB_CUES[0].text : '';
      for (const cue of SUB_CUES) {{
        if (c >= cue.start && c < cue.end) {{
          curSub = cue.text;
          break;
        }}
        if (c >= cue.end) curSub = cue.text;
      }}
      subEl.textContent = curSub;
    }}
    tl.eventCallback('onUpdate', () => syncTierFrame(tl.time()));
    window.__timelines = {{ 'tier-list': tl }};
    window.__seek = function(t) {{
      const c = Math.max(0, Math.min(t, TOTAL));
      tl.time(c);
      syncTierFrame(c);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    return {"project": str(project_dir), "duration": total_dur, "items": len(items_meta)}


def compile_red_black_cards(
    spec: dict,
    spec_dir: Path,
    project_dir: Path,
    synthesize_fn,
    probe_fn,
    copy_asset_fn,
    sfx_dir: Path,
    bgm_track: Path,
) -> dict:
    """Compile D2: Minimalist Studio White Red-vs-Black Flashcards (default 1080x1440 3:4 portrait; optional 1:1 / 9:16)."""
    aspect = str(spec.get("aspect", "3:4")).strip()
    rb_w, rb_h = {"3:4": (1080, 1440), "9:16": (1080, 1920), "1:1": (1080, 1080)}.get(
        aspect, (1080, 1440)
    )
    voice_dir = project_dir / "audio_parts"
    texts = [spec["hookSpoken"]] + [it["spoken"] for it in spec["items"]] + [spec["outroSpoken"]]
    wavs = synthesize_fn(
        texts,
        voice_dir,
        spec.get("ttsMode", "auto"),
        spec.get("ttsRate"),
        voice_gender=spec.get("voiceGender", "male"),
    )

    hook_wav, item_wavs, outro_wav = wavs[0], wavs[1:-1], wavs[-1]
    audio_clips = []
    sfx_cues = []

    hook_dur = probe_fn(hook_wav)
    intro_end = round(max(1.65, hook_dur + 0.32), 3)
    audio_clips.append({"wav": str(hook_wav), "start": 0.08})
    # Rich intro SFX: highlighter pop -> card fan clicks -> dual verdict rubber stamps -> paper flip into card 1
    sfx_cues.append({"file": str(sfx_dir / "sfx-pop.wav"), "time": 0.04, "vol": 0.38})
    sfx_cues.append({"file": str(sfx_dir / "scrapbook-click.wav"), "time": 0.34, "vol": 0.34})
    sfx_cues.append({"file": str(sfx_dir / "scrapbook-click.wav"), "time": 0.48, "vol": 0.34})
    sfx_cues.append({"file": str(sfx_dir / "sfx-ding.wav"), "time": 0.68, "vol": 0.38})
    sfx_cues.append({"file": str(sfx_dir / "sfx-whoosh.wav"), "time": 0.92, "vol": 0.38})
    sfx_cues.append(
        {
            "file": str(sfx_dir / "scrapbook-paper-turn.wav"),
            "time": max(1.05, round(intro_end - 0.22, 3)),
            "vol": 0.42,
        }
    )
    t = intro_end

    rb = labels(
        spec,
        {
            "docTitle": "红黑榜图鉴",
            "goodStamp": "🟢 红榜 · 放心选",
            "badStamp": "🔴 黑榜 · 建议避雷",
            "goodPill": "🟢 红榜推荐",
            "badPill": "🔴 黑榜避雷",
            "goodVerdict": "✓ 闭眼入",
            "badVerdict": "✕ 快避雷",
            "summaryTitle": "红黑榜 · 一张图存好",
            "goodColumn": "🟢 红榜（值得选）",
            "badColumn": "🔴 黑榜（建议避开）",
            "introTopTag": "🔥 必存图鉴 · 红黑双榜对照",
            "introRedLabel": "红榜推荐",
            "introBlackLabel": "黑榜避雷",
            "introBottomLine": "照着选不踩坑！",
            "hookPrefix": "当我同时整理了",
            "hookJoin": "和",
        },
    )
    items_meta = []
    allow_tc = bool(spec.get("allowTextCards"))
    for idx, (it, wpath) in enumerate(zip(spec["items"], item_wavs)):
        img_rel = resolve_image(
            copy_asset_fn, spec_dir, project_dir, it, idx, allow_text_cards=allow_tc
        )
        dur = probe_fn(wpath)
        s_start = round(t, 3)
        s_end = round(s_start + dur + 0.32, 3)
        is_good = it.get("listType", "red") == "red"
        audio_clips.append({"wav": str(wpath), "start": round(s_start + 0.08, 3)})
        sfx_cues.append(
            {
                "file": str(sfx_dir / ("sfx-ding.wav" if is_good else "sfx-whoosh.wav")),
                "time": round(s_start + 0.02, 3),
                "vol": 0.36,
            }
        )
        items_meta.append(
            {
                "idx": idx,
                "name": it["name"],
                "listType": it.get("listType", "red"),
                "kcal": item_meta(it),
                "benefit": item_desc(it),
                "image": img_rel,
                "start": s_start,
                "end": s_end,
            }
        )
        t = s_end

    outro_dur = probe_fn(outro_wav)
    outro_start = round(t, 3)
    total_dur = round(outro_start + outro_dur + 0.85, 2)
    audio_clips.append({"wav": str(outro_wav), "start": round(outro_start + 0.10, 3)})
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-ding.wav"), "time": round(outro_start + 0.04, 3), "vol": 0.38}
    )

    mix_diet_audio(
        bgm_track,
        total_dur,
        float(spec.get("bgmVolume", 0.20)),
        audio_clips,
        sfx_cues,
        project_dir / "assets/audio.wav",
        voice_dir,
    )

    cards_html = []
    for im in items_meta:
        is_good = im["listType"] == "red"
        stamp_cls = "stamp good" if is_good else "stamp bad"
        stamp_txt = rb["goodStamp"] if is_good else rb["badStamp"]
        cards_html.append(f"""
    <div class="flash-card" id="fc-{im["idx"]}">
      <div class="fc-top">
        <span class="kcal-tag">{im["kcal"]}</span>
        <span class="{stamp_cls}">{stamp_txt}</span>
      </div>
      <div class="fc-img-box" id="fci-{im["idx"]}">
        <img src="{im["image"]}" alt="{im["name"]}" />
      </div>
      <div class="fc-name">{im["name"]}</div>
      <div class="fc-desc">{im["benefit"]}</div>
    </div>""")

    # Build 4-card dual-list fanned preview dynamically from spec items (2 red-list + 2 black-list)
    reds = [im for im in items_meta if im["listType"] == "red"]
    blacks = [im for im in items_meta if im["listType"] != "red"]
    fan_slots = [
        (reds[0] if len(reds) > 0 else items_meta[0], True, 8, 64, -8.0),
        (reds[1] if len(reds) > 1 else items_meta[0], True, 218, 22, -2.5),
        (blacks[0] if len(blacks) > 0 else items_meta[-1], False, 474, 22, 2.5),
        (blacks[1] if len(blacks) > 1 else items_meta[-1], False, 684, 64, 8.0),
    ]
    fan_html = []
    for f_idx, (fim, is_g, fx, fy, frot) in enumerate(fan_slots):
        cls_tone = "good" if is_g else "bad"
        pill_txt = rb["goodPill"] if is_g else rb["badPill"]
        fan_html.append(f"""
        <div class="fan-card {cls_tone}" id="fanc-{f_idx}" data-fx="{fx}" data-fy="{fy}" data-rot="{frot}">
          <div class="fan-badge {cls_tone}">{pill_txt}</div>
          <div class="fan-img"><img src="{fim["image"]}" alt="{fim["name"]}" /></div>
          <div class="fan-name">{fim["name"]}</div>
          <div class="fan-kcal">{fim["kcal"]}</div>
        </div>""")

    def _sum_pill(im: dict, cls: str, mark: str) -> str:
        tail = f"（{im['kcal']}）" if im["kcal"] else ""
        return f'<div class="sum-pill {cls}">{mark} {im["name"]}{tail}</div>'

    good_list = "".join(_sum_pill(im, "good", "✓") for im in items_meta if im["listType"] == "red")
    bad_list = "".join(_sum_pill(im, "bad", "✕") for im in items_meta if im["listType"] != "red")
    items_json = json.dumps(items_meta, ensure_ascii=False)

    intro_top_tag = rb["introTopTag"]
    intro_red_label = rb["introRedLabel"]
    intro_black_label = rb["introBlackLabel"]
    intro_bottom_line = rb["introBottomLine"]

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{rb["docTitle"]}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {rb_w}px; height: {rb_h}px; overflow: hidden; background: #f7f7f7;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{ position: relative; width: {rb_w}px; height: {rb_h}px; overflow: hidden; background: #f7f7f7; }}

    /* Kinetic Dual-Deck Studio Opening */
    .intro-card {{
      position: absolute; inset: 0; z-index: 15; padding: 52px 64px;
      background: #f7f7f7; overflow: hidden;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
    }}
    #introCanvas {{
      position: absolute; inset: 0; width: {rb_w}px; height: {rb_h}px; z-index: 0; pointer-events: none;
    }}
    .intro-kicker-pill {{
      position: relative; z-index: 2;
      font-size: 25px; font-weight: 900; color: #18181b;
      background: #ffffff; border: 2.5px solid #18181b;
      padding: 8px 28px; border-radius: 99px;
      box-shadow: 0 6px 0 #18181b; margin-bottom: 24px;
    }}
    .hook-lines {{
      position: relative; z-index: 2; text-align: center;
      font-size: 46px; font-weight: 900; line-height: 1.52; color: #18181b;
    }}
    .hl-wrap {{
      position: relative; display: inline-block; padding: 0 14px; margin: 0 4px;
    }}
    .hl-bar {{
      position: absolute; left: 0; right: 0; top: 6px; bottom: 4px;
      border-radius: 12px; z-index: -1; transform-origin: left center; transform: scaleX(0);
    }}
    .hl-bar.green {{ background: #bbf7d0; border: 2px solid #22c55e; }}
    .hl-bar.red {{ background: #fecaca; border: 2px solid #ef4444; }}
    .hl-txt.green {{ color: #14532d; }}
    .hl-txt.red {{ color: #7f1d1d; }}

    .fan-stage {{
      position: relative; z-index: 2; width: 924px; height: 500px; margin-top: 34px;
    }}
    .fan-card {{
      position: absolute; width: 232px; height: 318px;
      background: #ffffff; border-radius: 24px; padding: 14px;
      display: flex; flex-direction: column; align-items: center;
      box-shadow: 0 20px 44px rgba(15, 23, 42, 0.12); opacity: 0;
    }}
    .fan-card.good {{ border: 3.5px solid #22c55e; }}
    .fan-card.bad {{ border: 3.5px solid #ef4444; }}
    .fan-badge {{
      font-size: 18px; font-weight: 900; padding: 4px 14px; border-radius: 99px; margin-bottom: 10px;
    }}
    .fan-badge.good {{ background: #dcfce7; color: #15803d; }}
    .fan-badge.bad {{ background: #fee2e2; color: #b91c1c; }}
    .fan-img {{
      width: 176px; height: 176px; border-radius: 18px; overflow: hidden; background: #f8fafc;
    }}
    .fan-img img {{ width: 100%; height: 100%; object-fit: cover; }}
    .fan-name {{ margin-top: 10px; font-size: 24px; font-weight: 900; color: #111827; }}
    .fan-kcal {{ margin-top: 4px; font-size: 14.5px; font-weight: 700; color: #6b7280; white-space: nowrap; }}

    .vs-orb {{
      position: absolute; left: 416px; top: 138px; width: 92px; height: 92px;
      border-radius: 50%; background: #18181b; color: #fde047;
      border: 4px solid #ffffff; box-shadow: 0 14px 32px rgba(0,0,0,0.28);
      display: flex; align-items: center; justify-content: center;
      font-size: 36px; font-weight: 900; letter-spacing: 1px; z-index: 6; opacity: 0;
    }}
    .verdict-stamp {{
      position: absolute; top: 366px; padding: 10px 26px; border-radius: 14px;
      font-size: 28px; font-weight: 900; letter-spacing: 2px; z-index: 8; opacity: 0;
      background: rgba(255,255,255,0.94);
    }}
    .verdict-stamp.good {{
      left: 78px; color: #15803d; border: 4px solid #16a34a;
      box-shadow: 0 10px 26px rgba(22,163,74,0.22);
    }}
    .verdict-stamp.bad {{
      right: 78px; color: #b91c1c; border: 4px solid #dc2626;
      box-shadow: 0 10px 26px rgba(220,38,38,0.22);
    }}
    .scan-laser {{
      position: absolute; left: 16px; right: 16px; top: 30px; height: 5px;
      border-radius: 99px;
      background: linear-gradient(90deg, transparent 0%, #22c55e 28%, #fde047 50%, #ef4444 72%, transparent 100%);
      box-shadow: 0 0 22px rgba(239,68,68,0.55), 0 0 22px rgba(34,197,94,0.55);
      z-index: 9; opacity: 0; pointer-events: none;
    }}

    /* Minimalist Studio White Flashcard */
    .flash-card {{
      position: absolute; inset: 0; z-index: 10; padding: 56px 72px;
      background: #f7f7f7; display: flex; flex-direction: column; align-items: center; justify-content: center; opacity: 0;
    }}
    .fc-top {{
      width: 100%; display: flex; justify-content: space-between; align-items: center;
    }}
    .kcal-tag {{
      font-size: 26px; font-weight: 800; color: #374151;
      background: #e5e7eb; padding: 8px 22px; border-radius: 99px;
    }}
    .stamp {{
      font-size: 26px; font-weight: 900; padding: 8px 24px; border-radius: 99px;
    }}
    .stamp.good {{ background: #dcfce7; color: #15803d; border: 2px solid #86efac; }}
    .stamp.bad {{ background: #fee2e2; color: #b91c1c; border: 2px solid #fca5a5; }}

    .fc-img-box {{
      width: 560px; height: 560px; margin: 26px 0 18px; border-radius: 32px; overflow: hidden;
      background: #f7f7f7; display: flex; align-items: center; justify-content: center;
    }}
    .fc-img-box img {{ width: 100%; height: 100%; object-fit: cover; }}
    .fc-name {{ font-size: 68px; font-weight: 900; color: #111827; letter-spacing: 3px; }}
    .fc-desc {{ margin-top: 14px; font-size: 32px; font-weight: 600; color: #4b5563; text-align: center; max-width: 880px; }}

    /* Summary Dual-Column Card */
    .sum-card {{
      position: absolute; inset: 0; z-index: 20; padding: 68px 64px;
      background: #f7f7f7; opacity: 0; display: flex; flex-direction: column; justify-content: center;
    }}
    .sum-title {{ font-size: 48px; font-weight: 900; text-align: center; color: #111827; margin-bottom: 36px; }}
    .sum-cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 32px; }}
    .sum-col {{ background: #ffffff; border-radius: 24px; padding: 28px; box-shadow: 0 12px 32px rgba(0,0,0,0.06); display: flex; flex-direction: column; gap: 16px; }}
    .sum-col h3 {{ font-size: 32px; font-weight: 900; margin-bottom: 6px; }}
    .sum-pill {{ font-size: 26px; font-weight: 700; padding: 14px 18px; border-radius: 14px; }}
    .sum-pill.good {{ background: #f0fdf4; color: #166534; }}
    .sum-pill.bad {{ background: #fef2f2; color: #991b1b; }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="red-black-cards" data-start="0" data-duration="{total_dur}" data-width="{rb_w}" data-height="{rb_h}">
    <div class="intro-card" id="introCard">
      <canvas id="introCanvas" width="{rb_w}" height="{rb_h}" data-layout-ignore></canvas>
      <div class="intro-kicker-pill" id="rbKicker">{intro_top_tag}</div>
      <div class="hook-lines" id="rbHook">
        {rb["hookPrefix"]}<br>
        <span class="hl-wrap"><span class="hl-bar green" id="hlGreen"></span><span class="hl-txt green">🟢 {intro_red_label}</span></span>
        {rb["hookJoin"]}
        <span class="hl-wrap"><span class="hl-bar red" id="hlRed"></span><span class="hl-txt red">🔴 {intro_black_label}</span></span><br>
        <span id="rbSubLine">{intro_bottom_line}</span>
      </div>

      <div class="fan-stage">
        {"".join(fan_html)}
        <div class="vs-orb" id="rbVs">VS</div>
        <div class="verdict-stamp good" id="stampGood">{rb["goodVerdict"]}</div>
        <div class="verdict-stamp bad" id="stampBad">{rb["badVerdict"]}</div>
        <div class="scan-laser" id="scanLaser"></div>
      </div>
    </div>

    {"".join(cards_html)}

    <div class="sum-card" id="sumCard">
      <div class="sum-title">{rb["summaryTitle"]}</div>
      <div class="sum-cols">
        <div class="sum-col"><h3 style="color:#15803d;">{rb["goodColumn"]}</h3>{good_list}</div>
        <div class="sum-col"><h3 style="color:#b91c1c;">{rb["badColumn"]}</h3>{bad_list}</div>
      </div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，红黑榜随时对照", compact=True)}
    </div>

    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const OUTRO_START = {outro_start};
    const ITEMS = {items_json};

    const ic = document.getElementById('introCanvas');
    const ictx = ic.getContext('2d');
    function drawIntroStudio(t) {{
      if (t > INTRO_END + 0.1) return;
      ictx.clearRect(0, 0, 1080, 1080);

      // Dual soft studio aura (left emerald vs right crimson)
      const gLeft = ictx.createRadialGradient(240, 640, 20, 240, 640, 440);
      gLeft.addColorStop(0, 'rgba(34, 197, 94, 0.15)');
      gLeft.addColorStop(1, 'rgba(34, 197, 94, 0)');
      ictx.fillStyle = gLeft;
      ictx.fillRect(0, 0, 1080, 1080);

      const gRight = ictx.createRadialGradient(840, 640, 20, 840, 640, 440);
      gRight.addColorStop(0, 'rgba(239, 68, 68, 0.15)');
      gRight.addColorStop(1, 'rgba(239, 68, 68, 0)');
      ictx.fillStyle = gRight;
      ictx.fillRect(0, 0, 1080, 1080);

      // Clean editorial studio dot-matrix grid
      ictx.fillStyle = 'rgba(24, 24, 27, 0.08)';
      for (let x = 36; x < 1080; x += 48) {{
        for (let y = 36; y < 1080; y += 48) {{
          ictx.beginPath();
          ictx.arc(x, y, 1.8, 0, Math.PI * 2);
          ictx.fill();
        }}
      }}

      // Stamp shockwaves at t=0.68s (green) and t=0.92s (red)
      if (t >= 0.68 && t <= 1.25) {{
        const p = (t - 0.68) / 0.57;
        ictx.strokeStyle = `rgba(22,163,74,${{((1 - p) * 0.55).toFixed(3)}})`;
        ictx.lineWidth = 5 * (1 - p) + 1;
        ictx.beginPath();
        ictx.arc(260, 770, 40 + p * 240, 0, Math.PI * 2);
        ictx.stroke();
      }}
      if (t >= 0.92 && t <= 1.50) {{
        const p = (t - 0.92) / 0.58;
        ictx.strokeStyle = `rgba(220,38,38,${{((1 - p) * 0.55).toFixed(3)}})`;
        ictx.lineWidth = 5 * (1 - p) + 1;
        ictx.beginPath();
        ictx.arc(820, 770, 40 + p * 240, 0, Math.PI * 2);
        ictx.stroke();
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});

    // Intro choreography — Frame-0 rule: kicker & hook visible immediately at t=0.00s
    tl.fromTo('#rbKicker', {{ y: -6, scale: 0.96, opacity: 1 }}, {{ y: 0, scale: 1, opacity: 1, duration: 0.18, ease: 'back.out(1.8)' }}, 0);
    tl.fromTo('#rbHook', {{ y: 6, opacity: 1 }}, {{ y: 0, opacity: 1, duration: 0.18, ease: 'power2.out' }}, 0);
    tl.to('#hlGreen', {{ scaleX: 1, duration: 0.22, ease: 'power3.out' }}, 0.22);
    tl.to('#hlRed', {{ scaleX: 1, duration: 0.22, ease: 'power3.out' }}, 0.42);

    for (let i = 0; i < 4; i++) {{
      const fc = document.getElementById('fanc-' + i);
      const fx = parseFloat(fc.getAttribute('data-fx'));
      const fy = parseFloat(fc.getAttribute('data-fy'));
      const rot = parseFloat(fc.getAttribute('data-rot'));
      tl.fromTo('#fanc-' + i,
        {{ left: 346, top: 180, rotation: 0, scale: 0.54, opacity: 0 }},
        {{ left: fx, top: fy, rotation: rot, scale: 1, opacity: 1, duration: 0.26, ease: 'back.out(1.55)' }},
        0.28 + i * 0.065
      );
    }}
    tl.fromTo('#rbVs', {{ scale: 0, rotation: -45, opacity: 0 }}, {{ scale: 1, rotation: 0, opacity: 1, duration: 0.22, ease: 'back.out(2.1)' }}, 0.56);

    // Dual rubber stamps slam down
    tl.fromTo('#stampGood', {{ scale: 2.2, rotation: -18, opacity: 0 }}, {{ scale: 1, rotation: -5, opacity: 1, duration: 0.18, ease: 'back.out(1.7)' }}, 0.68);
    tl.fromTo('#stampBad', {{ scale: 2.2, rotation: 18, opacity: 0 }}, {{ scale: 1, rotation: 5, opacity: 1, duration: 0.18, ease: 'back.out(1.7)' }}, 0.92);

    // Laser scan sweep before cutting into Card 1
    const scanStart = Math.min(1.12, Math.max(0.85, INTRO_END - 0.55));
    tl.fromTo('#scanLaser', {{ top: 20, opacity: 0.95 }}, {{ top: 350, opacity: 0, duration: 0.42, ease: 'power1.inOut' }}, scanStart);
    tl.to('#introCard', {{ scale: 0.94, opacity: 0, duration: 0.18, ease: 'power2.in' }}, INTRO_END - 0.18);

    ITEMS.forEach((im) => {{
      const card = '#fc-' + im.idx;
      const img = '#fci-' + im.idx;
      tl.fromTo(card, {{ opacity: 0 }}, {{ opacity: 1, duration: 0.20 }}, im.start);
      tl.fromTo(img, {{ scale: 0.88, y: 18 }}, {{ scale: 1.0, y: 0, duration: 0.36, ease: 'back.out(1.4)' }}, im.start);
      tl.to(card, {{ opacity: 0, duration: 0.18 }}, im.end - 0.16);
    }});

    tl.fromTo('#sumCard', {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.35 }}, OUTRO_START);
    {render_cta_gsap_js("OUTRO_START")}

    tl.eventCallback('onUpdate', () => drawIntroStudio(tl.time()));
    window.__timelines = {{ 'red-black-cards': tl }};
    window.__seek = function(t) {{
      const c = Math.max(0, Math.min(t, TOTAL));
      tl.time(c);
      drawIntroStudio(c);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    return {"project": str(project_dir), "duration": total_dur, "items": len(items_meta)}


def _extract_gram_tag(weight_str: str) -> str:
    m = re.search(r"(\d+\s*[gG克]+)", str(weight_str))
    return f"（{m.group(1).replace(' ', '')}）" if m else ""


def _extract_short_ratio(badge_str: str) -> str:
    m = re.search(
        r"(分量相差\s*[\d.]+\s*倍|饱腹时长差\s*[\d.]+\s*小时|相差\s*[\d.]+\s*倍)", str(badge_str)
    )
    if m:
        return m.group(1).replace(" ", "")
    # Fallback: strip everything before '·' if present
    parts = [p.strip() for p in str(badge_str).split("·") if p.strip()]
    return parts[-1].rstrip("！!") if parts else str(badge_str)


def compile_equal_kcal_pk(
    spec: dict,
    spec_dir: Path,
    project_dir: Path,
    synthesize_fn,
    probe_fn,
    copy_asset_fn,
    sfx_dir: Path,
    bgm_track: Path,
) -> dict:
    """Compile D3: Authentic Overhead Tabletop Equal-Calorie PK (default 1080x1440 3:4 portrait; optional 9:16)."""
    aspect = str(spec.get("aspect", "3:4")).strip()
    pk_w, pk_h = {"3:4": (1080, 1440), "9:16": (1080, 1920)}.get(aspect, (1080, 1440))
    pk_tall = pk_h >= 1800
    voice_dir = project_dir / "audio_parts"
    texts = [spec["hookSpoken"]] + [r["spoken"] for r in spec["rounds"]] + [spec["outroSpoken"]]
    wavs = synthesize_fn(
        texts,
        voice_dir,
        spec.get("ttsMode", "auto"),
        spec.get("ttsRate"),
        voice_gender=spec.get("voiceGender", "male"),
    )

    hook_wav, round_wavs, outro_wav = wavs[0], wavs[1:-1], wavs[-1]
    audio_clips = []
    sfx_cues = []

    hook_dur = probe_fn(hook_wav)
    intro_end = round(max(1.65, hook_dur + 0.32), 3)
    audio_clips.append({"wav": str(hook_wav), "start": 0.08})
    # Natural tabletop & CapCut variety SFX (shutter/tape -> sticker pop -> left saucer slide -> right platter thud)
    sfx_cues.append({"file": str(sfx_dir / "sfx-whoosh.wav"), "time": 0.02, "vol": 0.40})
    sfx_cues.append({"file": str(sfx_dir / "sfx-pop.wav"), "time": 0.12, "vol": 0.38})
    sfx_cues.append({"file": str(sfx_dir / "scrapbook-click.wav"), "time": 0.32, "vol": 0.36})
    sfx_cues.append({"file": str(sfx_dir / "sfx-ding.wav"), "time": 0.88, "vol": 0.40})
    t = intro_end

    pk = labels(
        spec,
        {
            "docTitle": "等量对比 · 你会怎么选",
            "bracketTop": "同样的预算",
            "bracketBottom": "你会怎么选",
            "outroHeadline": "会选比多花更重要！",
            "hookCaption": "同样的投入，差距却这么大！",
            "outroCaption": "看懂这组对比，下次直接选对！",
            "defaultUnit": "",
        },
    )
    pk_hook_sub = spoken_subtitle(
        spec, spec["hookSpoken"], spec.get("hookSub") or pk["hookCaption"]
    )
    pk_sub_segments = [(pk_hook_sub, 0.06, round(0.06 + hook_dur, 3), intro_end)]
    rounds_meta = []
    allow_tc = bool(spec.get("allowTextCards"))
    for idx, (r, wpath) in enumerate(zip(spec["rounds"], round_wavs)):
        left_img = resolve_image(
            copy_asset_fn,
            spec_dir,
            project_dir,
            r,
            idx * 2,
            key="leftImage",
            label_key="leftName",
            allow_text_cards=allow_tc,
        )
        right_img = resolve_image(
            copy_asset_fn,
            spec_dir,
            project_dir,
            r,
            idx * 2 + 1,
            key="rightImage",
            label_key="rightName",
            allow_text_cards=allow_tc,
        )
        dur = probe_fn(wpath)
        s_start = round(t, 3)
        s_end = round(s_start + dur + 0.34, 3)
        v_start = round(s_start + 0.08, 3)
        audio_clips.append({"wav": str(wpath), "start": v_start})
        if idx == 0:
            # Round 0 plates entered during hook; trigger chalk callout pop
            sfx_cues.append(
                {
                    "file": str(sfx_dir / "sfx-pop.wav"),
                    "time": round(s_start + 0.18, 3),
                    "vol": 0.34,
                }
            )
        else:
            # Subsequent rounds slide fresh plates onto the table
            sfx_cues.append(
                {
                    "file": str(sfx_dir / "sfx-whoosh.wav"),
                    "time": round(s_start - 0.18, 3),
                    "vol": 0.40,
                }
            )
            sfx_cues.append(
                {
                    "file": str(sfx_dir / "scrapbook-click.wav"),
                    "time": round(s_start + 0.12, 3),
                    "vol": 0.36,
                }
            )
            sfx_cues.append(
                {
                    "file": str(sfx_dir / "sfx-ding.wav"),
                    "time": round(s_start + 0.62, 3),
                    "vol": 0.40,
                }
            )

        kcal_clean = str(r.get("budgetLabel") or r.get("kcalLabel") or "").replace(" ", "")
        lead = re.match(r"^\D*", kcal_clean).group(0)
        round_sub = spoken_subtitle(spec, r["spoken"], r.get("sub"))
        pk_sub_segments.append((round_sub, s_start, round(v_start + dur, 3), s_end))
        rounds_meta.append(
            {
                "idx": idx,
                "kcalNum": _extract_first_int(kcal_clean, 200),
                "kcalUnit": re.sub(r"^\D*\d+", "", kcal_clean) or pk["defaultUnit"],
                "kcalPrefix": lead,
                "leftLabel": f"{r['leftName']}{_extract_gram_tag(r.get('leftWeight', ''))}",
                "leftImage": left_img,
                "rightLabel": f"{r['rightName']}{_extract_gram_tag(r.get('rightWeight', ''))}",
                "rightImage": right_img,
                "shortRatio": _extract_short_ratio(r.get("ratioBadge", "")),
                "sub": round_sub,
                "start": s_start,
                "end": s_end,
            }
        )
        t = s_end

    outro_dur = probe_fn(outro_wav)
    outro_start = round(t, 3)
    total_dur = round(outro_start + outro_dur + 0.90, 2)
    outro_v_start = round(outro_start + 0.10, 3)
    audio_clips.append({"wav": str(outro_wav), "start": outro_v_start})
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-ding.wav"), "time": round(outro_start + 0.05, 3), "vol": 0.36}
    )
    pk_outro_sub = spoken_subtitle(
        spec, spec["outroSpoken"], spec.get("outroSub") or pk["outroCaption"]
    )
    pk_sub_segments.append(
        (pk_outro_sub, outro_start, round(outro_v_start + outro_dur, 3), total_dur)
    )
    pk_sub_cues = build_subtitle_cues(pk_sub_segments, max_chars=20)

    mix_diet_audio(
        bgm_track,
        total_dur,
        float(spec.get("bgmVolume", 0.20)),
        audio_clips,
        sfx_cues,
        project_dir / "assets/audio.wav",
        voice_dir,
    )

    r0 = rounds_meta[0]
    rounds_html = []
    for rm in rounds_meta:
        i = rm["idx"]
        rounds_html.append(f"""
      <div class="round-layer" id="rl-{i}">
        <!-- Left small portion plate sitting directly on stone desk -->
        <div class="desk-plate left" id="pl-l-{i}">
          <div class="ceramic-disc small">
            <img src="{rm["leftImage"]}" alt="{rm["leftLabel"]}" />
            <div class="ceramic-feather"></div>
          </div>
          <!-- Hand-drawn dashed chalk ring highlighting tiny center food -->
          <svg class="chalk-ring" id="cring-{i}" viewBox="0 0 220 220" fill="none">
            <circle cx="110" cy="110" r="76" stroke="#ef4444" stroke-width="5" stroke-linecap="round" stroke-dasharray="16 14" />
          </svg>
          <div class="plain-caption">{rm["leftLabel"]}</div>
        </div>

        <!-- Right huge overflowing platter hugging the center dashed line -->
        <div class="desk-plate right" id="pl-r-{i}">
          <div class="ceramic-disc large">
            <img src="{rm["rightImage"]}" alt="{rm["rightLabel"]}" />
            <div class="ceramic-feather"></div>
          </div>
          <!-- Hand-drawn CapCut yellow comic burst ticks -->
          <svg class="comic-rays" id="crays-{i}" viewBox="0 0 140 140" fill="none">
            <path d="M24 96 L64 56" stroke="#facc15" stroke-width="9" stroke-linecap="round" />
            <path d="M24 96 L64 56" stroke="#18181b" stroke-width="3" stroke-linecap="round" />
            <path d="M52 114 L98 86" stroke="#facc15" stroke-width="9" stroke-linecap="round" />
            <path d="M12 68 L44 22" stroke="#facc15" stroke-width="9" stroke-linecap="round" />
          </svg>
          <div class="plain-caption">{rm["rightLabel"]}</div>
        </div>

        <!-- Single minimal CapCut outlined callout across center line during comparison -->
        <div class="chalk-diff" id="cdiff-{i}">{rm["shortRatio"]}</div>
      </div>""")

    rounds_json = json.dumps(rounds_meta, ensure_ascii=False)
    hook_caption = pk_sub_cues[0]["text"] if pk_sub_cues else pk_hook_sub

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{pk["docTitle"]}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {pk_w}px; height: {pk_h}px; overflow: hidden; background: #e8e5dd;
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{
      position: relative; width: {pk_w}px; height: {pk_h}px; overflow: hidden;
      background: #e8e5dd;
    }}
    #tableCamera {{
      position: absolute; inset: 0; width: {pk_w}px; height: {pk_h}px;
      background:
        radial-gradient(ellipse 95% 75% at 50% 48%, rgba(255,255,255,0.14) 0%, rgba(0,0,0,0) 62%, rgba(38,32,24,0.08) 100%),
        #e8e5dd;
      transform-origin: 50% 48%;
    }}

    /* Crisp White Vertical Dashed Line */
    .center-dash {{
      position: absolute; top: 0; height: {pk_h}px; left: 538px; width: 0;
      border-left: 5px dashed rgba(255, 255, 255, 0.94);
      filter: drop-shadow(0 1px 3px rgba(0, 0, 0, 0.16));
      z-index: 6; pointer-events: none;
    }}

    /* Top Left & Right Pure Bold Calorie Numbers (No boxes, no pills!) */
    .top-kcal-row {{
      position: absolute; top: {188 if pk_tall else 96}px; left: 0; right: 0; z-index: 16;
      display: grid; grid-template-columns: 1fr 1fr; text-align: center;
      pointer-events: none;
    }}
    .kcal-plain {{
      font-size: 62px; font-weight: 900; color: #141414;
      letter-spacing: 0.5px; font-variant-numeric: tabular-nums;
    }}

    /* Authentic Douyin Variety Yellow-Bracket Outlined Sticker straddling center line */
    .variety-sticker {{
      position: absolute; top: {286 if pk_tall else 182}px; left: 50%; transform: translateX(-50%);
      z-index: 18; display: flex; align-items: center; gap: 6px;
      pointer-events: none; white-space: nowrap;
    }}
    .v-bracket {{
      font-size: 98px; font-weight: 900; line-height: 1; color: #facc15;
      paint-order: stroke fill; -webkit-text-stroke: 6px #27272a;
      filter: drop-shadow(0 4px 8px rgba(0,0,0,0.14));
    }}
    .v-lines {{
      text-align: center; font-size: 56px; font-weight: 900; line-height: 1.13;
      color: #ffffff; letter-spacing: 2px;
      paint-order: stroke fill; -webkit-text-stroke: 11px #18181b;
      filter: drop-shadow(0 5px 0 #eab308) drop-shadow(0 8px 16px rgba(0,0,0,0.15));
    }}

    /* Overhead Tabletop Plates Layer */
    .round-layer {{
      position: absolute; inset: 0; z-index: 10; pointer-events: none; opacity: 0;
    }}
    .desk-plate {{
      position: absolute; display: flex; flex-direction: column; align-items: center;
    }}
    /* Left small plate vs Right large overflowing platter right next to center line */
    .desk-plate.left {{
      left: 58px; top: {695 if pk_tall else 515}px; width: 424px;
    }}
    .desk-plate.right {{
      left: 544px; top: {632 if pk_tall else 460}px; width: 526px;
    }}
    .ceramic-disc {{
      position: relative; border-radius: 50%; overflow: hidden;
    }}
    .ceramic-disc.small {{ width: 416px; height: 416px; }}
    .ceramic-disc.large {{ width: 526px; height: 526px; }}
    .ceramic-disc img {{
      width: 100%; height: 100%; object-fit: cover; display: block;
    }}
    /* Seamless radial feather into #e8e5dd stone tabletop (zero square or border edge) */
    .ceramic-feather {{
      position: absolute; inset: 0; border-radius: 50%; pointer-events: none;
      background: radial-gradient(circle closest-side, rgba(232,229,221,0) 79%, #e8e5dd 99%);
    }}

    .chalk-ring {{
      position: absolute; left: 50%; top: 98px; width: 220px; height: 220px;
      margin-left: -110px; pointer-events: none; opacity: 0;
    }}
    .comic-rays {{
      position: absolute; right: 12px; top: -18px; width: 120px; height: 120px;
      pointer-events: none; opacity: 0;
    }}

    .plain-caption {{
      margin-top: 18px; font-size: 32px; font-weight: 800; color: #27272a;
      letter-spacing: 0.5px; text-align: center;
    }}

    /* Minimal CapCut Outlined Callout Text (No SaaS pill box!) */
    .chalk-diff {{
      position: absolute; top: {538 if pk_tall else 390}px; left: 50%; transform: translateX(-50%) rotate(-2deg);
      font-size: 44px; font-weight: 900; color: #fef08a; white-space: nowrap;
      paint-order: stroke fill; -webkit-text-stroke: 9px #18181b;
      filter: drop-shadow(0 6px 14px rgba(0,0,0,0.18));
      z-index: 19; opacity: 0;
    }}

    /* Clean Douyin Bottom Spoken Subtitle */
    .sub-wrap {{
      position: absolute; bottom: {168 if pk_tall else 86}px; left: 56px; right: 56px;
      text-align: center; z-index: 25; pointer-events: none;
    }}
    .douyin-sub {{
      display: inline-block; font-size: 45px; font-weight: 900; color: #ffffff;
      line-height: 1.38; letter-spacing: 1px;
      paint-order: stroke fill; -webkit-text-stroke: 8px #141414;
      filter: drop-shadow(0 5px 14px rgba(0,0,0,0.38));
    }}

    /* Subtle Warm Tabletop Outro Veil */
    .outro-veil {{
      position: absolute; inset: 0; z-index: 22;
      background: rgba(232, 229, 221, 0.86);
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 80px; text-align: center; opacity: 0; pointer-events: none;
    }}
    .outro-headline {{
      font-size: 74px; font-weight: 900; color: #ffffff; letter-spacing: 2px;
      paint-order: stroke fill; -webkit-text-stroke: 12px #18181b;
      filter: drop-shadow(0 7px 0 #facc15) drop-shadow(0 14px 24px rgba(0,0,0,0.18));
    }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="equal-kcal-pk" data-start="0" data-duration="{total_dur}" data-width="{pk_w}" data-height="{pk_h}">
    <div id="tableCamera">
      <div class="center-dash" id="centerDash" data-layout-ignore></div>

      <div class="top-kcal-row" id="topKcalRow">
        <div class="kcal-plain" id="kcalLeft">{r0["kcalPrefix"]}{r0["kcalNum"]}{r0["kcalUnit"]}</div>
        <div class="kcal-plain" id="kcalRight">{r0["kcalPrefix"]}{r0["kcalNum"]}{r0["kcalUnit"]}</div>
      </div>

      <div class="variety-sticker" id="varietySticker">
        <span class="v-bracket">（</span>
        <div class="v-lines">{pk["bracketTop"]}<br>{pk["bracketBottom"]}</div>
        <span class="v-bracket">）</span>
      </div>

      {"".join(rounds_html)}
    </div>

    <div class="outro-veil" id="outroVeil" style="flex-direction:column;gap:22px;">
      <div class="outro-headline">{pk["outroHeadline"]}</div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，下次选对不踩坑", compact=True)}
    </div>

    <div class="sub-wrap"><div class="douyin-sub" id="pkSubText">{hook_caption}</div></div>
    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const OUTRO_START = {outro_start};
    const ROUNDS = {rounds_json};
    const SUB_CUES = {json.dumps(pk_sub_cues, ensure_ascii=False)};

    const kcalLeftEl = document.getElementById('kcalLeft');
    const kcalRightEl = document.getElementById('kcalRight');
    const subEl = document.getElementById('pkSubText');

    const tl = gsap.timeline({{ paused: true }});
    const kcalCounter = {{ val: 0, unit: ROUNDS[0].kcalUnit, prefix: ROUNDS[0].kcalPrefix }};
    function renderKcal() {{
      const txt = (kcalCounter.prefix || '') + Math.round(kcalCounter.val) + kcalCounter.unit;
      kcalLeftEl.textContent = txt;
      kcalRightEl.textContent = txt;
    }}

    // 1. Opening CapCut Camera Pull-Back + Dashed Line Wipe + Variety Sticker Bounce
    tl.fromTo('#tableCamera', {{ scale: 1.15 }}, {{ scale: 1.0, duration: 0.38, ease: 'power3.out' }}, 0.0);
    tl.fromTo('#centerDash', {{ height: 0 }}, {{ height: 1920, duration: 0.28, ease: 'power2.out' }}, 0.02);
    tl.fromTo('#topKcalRow', {{ y: -24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.20, ease: 'power2.out' }}, 0.04);
    tl.fromTo(kcalCounter, {{ val: 0 }}, {{
      val: ROUNDS[0].kcalNum, duration: 0.38, ease: 'power3.out', onUpdate: renderKcal
    }}, 0.06);
    tl.fromTo('#varietySticker',
      {{ scale: 0.32, rotation: -6, opacity: 0 }},
      {{ scale: 1.0, rotation: 0, opacity: 1, duration: 0.26, ease: 'back.out(1.85)' }},
      0.10
    );

    // 2. Hook Tabletop Action: Round 0 plates slide physically onto the stone desk within 1.2s!
    tl.set('#rl-0', {{ opacity: 1 }}, 0.24);
    tl.fromTo('#pl-l-0',
      {{ x: -420, y: 50, rotation: -12, opacity: 0 }},
      {{ x: 0, y: 0, rotation: 0, opacity: 1, duration: 0.32, ease: 'power3.out' }},
      0.28
    );
    tl.fromTo('#cring-0',
      {{ scale: 1.35, rotation: -40, opacity: 0 }},
      {{ scale: 1.0, rotation: 0, opacity: 0.92, duration: 0.24, ease: 'back.out(1.6)' }},
      0.54
    );

    // Right overflowing platter lands with satisfying tabletop micro-bounce + comic burst rays
    tl.fromTo('#pl-r-0',
      {{ x: 460, y: 60, rotation: 10, opacity: 0 }},
      {{ x: 0, y: 0, rotation: 0, opacity: 1, duration: 0.34, ease: 'back.out(1.22)' }},
      0.84
    );
    tl.to('#tableCamera', {{ y: 7, duration: 0.045 }}, 1.06)
      .to('#tableCamera', {{ y: -4, duration: 0.045 }}, 1.105)
      .to('#tableCamera', {{ y: 0, duration: 0.05 }}, 1.15);
    tl.fromTo('#crays-0',
      {{ scale: 0.3, opacity: 0 }},
      {{ scale: 1.0, opacity: 1, duration: 0.22, ease: 'back.out(2.0)' }},
      1.04
    );

    // 3. Round-by-Round Progression on the same continuous stone tabletop
    ROUNDS.forEach((rm, idx) => {{
      const rl = '#rl-' + idx;
      const plL = '#pl-l-' + idx;
      const plR = '#pl-r-' + idx;
      const diff = '#cdiff-' + idx;

      if (idx === 0) {{
        // Subtle push-in + outlined ratio callout pop during Round 0 detail narration
        tl.to('#tableCamera', {{ scale: 1.035, duration: rm.end - rm.start - 0.3, ease: 'sine.inOut' }}, rm.start);
        tl.fromTo(diff,
          {{ scale: 0.4, opacity: 0 }},
          {{ scale: 1.0, opacity: 1, duration: 0.32, ease: 'back.out(1.8)' }},
          rm.start + 0.22
        );
      }} else {{
        // Roll top calorie number to new round's target & pulse variety sticker
        tl.to(kcalCounter, {{
          val: rm.kcalNum, duration: 0.48, ease: 'power2.out',
          onStart: () => {{ kcalCounter.unit = rm.kcalUnit; kcalCounter.prefix = rm.kcalPrefix; }},
          onUpdate: renderKcal
        }}, rm.start - 0.10);
        tl.to('#varietySticker', {{ scale: 1.08, duration: 0.14, yoyo: true, repeat: 1 }}, rm.start - 0.05);

        tl.set(rl, {{ opacity: 1 }}, rm.start - 0.05);
        tl.fromTo(plL,
          {{ x: -440, rotation: -10, opacity: 0 }},
          {{ x: 0, rotation: 0, opacity: 1, duration: 0.44, ease: 'power3.out' }},
          rm.start + 0.04
        );
        tl.fromTo('#cring-' + idx,
          {{ scale: 1.3, opacity: 0 }},
          {{ scale: 1.0, opacity: 0.9, duration: 0.30, ease: 'back.out(1.6)' }},
          rm.start + 0.38
        );
        tl.fromTo(plR,
          {{ x: 460, rotation: 10, opacity: 0 }},
          {{ x: 0, rotation: 0, opacity: 1, duration: 0.48, ease: 'back.out(1.25)' }},
          rm.start + 0.56
        );
        tl.fromTo('#crays-' + idx,
          {{ scale: 0.3, opacity: 0 }},
          {{ scale: 1.0, opacity: 1, duration: 0.28, ease: 'back.out(2.0)' }},
          rm.start + 0.84
        );
        tl.fromTo(diff,
          {{ scale: 0.4, opacity: 0 }},
          {{ scale: 1.0, opacity: 1, duration: 0.32, ease: 'back.out(1.8)' }},
          rm.start + 1.05
        );
      }}

      // Slide plates cleanly off left & right at end of round (except final round stays under outro veil)
      if (idx < ROUNDS.length - 1) {{
        tl.to(plL, {{ x: -520, opacity: 0, duration: 0.28, ease: 'power2.in' }}, rm.end - 0.26);
        tl.to(plR, {{ x: 560, opacity: 0, duration: 0.28, ease: 'power2.in' }}, rm.end - 0.26);
        tl.to(diff, {{ opacity: 0, duration: 0.18 }}, rm.end - 0.28);
        tl.set(rl, {{ opacity: 0 }}, rm.end + 0.03);
        tl.to('#tableCamera', {{ scale: 1.0, duration: 0.25 }}, rm.end - 0.25);
      }}
    }});

    // 4. Clean Warm Outro Veil + Reusable CTA Bar
    tl.fromTo('#outroVeil', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.34 }}, OUTRO_START);
    {render_cta_gsap_js("OUTRO_START")}

    function syncPkState(c) {{
      // Deterministic calorie number fallback on arbitrary seek
      let activeRound = ROUNDS[0];
      for (const rm of ROUNDS) {{
        if (c >= rm.start - 0.10) activeRound = rm;
      }}
      if (c >= 0.75 && (c < ROUNDS[1]?.start - 0.12 || c > (ROUNDS[1]?.start || 999) + 0.42)) {{
        const txt = (activeRound.kcalPrefix || '') + activeRound.kcalNum + activeRound.kcalUnit;
        kcalLeftEl.textContent = txt;
        kcalRightEl.textContent = txt;
      }}
      // Spoken subtitle sync (verbatim with narration)
      let curSub = SUB_CUES.length ? SUB_CUES[0].text : '';
      for (const cue of SUB_CUES) {{
        if (c >= cue.start && c < cue.end) {{
          curSub = cue.text;
          break;
        }}
        if (c >= cue.end) curSub = cue.text;
      }}
      subEl.textContent = curSub;
    }}

    tl.eventCallback('onUpdate', () => syncPkState(tl.time()));
    window.__timelines = {{ 'equal-kcal-pk': tl }};
    window.__seek = function(t) {{
      const c = Math.max(0, Math.min(t, TOTAL));
      tl.time(c);
      syncPkState(c);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    return {"project": str(project_dir), "duration": total_dur, "items": len(rounds_meta)}
