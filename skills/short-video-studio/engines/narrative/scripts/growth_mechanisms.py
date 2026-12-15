#!/usr/bin/env python3
# ruff: noqa: E402
"""Additional pure-template HTML mechanisms for narrative growth videos:
- wechat-eq (P1: Simulated WeChat High-EQ Reply & Subtext Analysis)
- mbti-ranking (P3: MBTI Personality Countdown Podium + 16-Type Pyramid)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

_STUDIO_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(_STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js

# Official 16Personalities iconic geometric character slugs & 4-family palette
MBTI_ICONIC_MAP = {
    "INTJ": ("intj-architect", "#88619a", "#f3ecf7"),
    "INTP": ("intp-logician", "#88619a", "#f3ecf7"),
    "ENTJ": ("entj-commander", "#88619a", "#f3ecf7"),
    "ENTP": ("entp-debater", "#88619a", "#f3ecf7"),
    "INFJ": ("infj-advocate", "#33a474", "#eaf7f1"),
    "INFP": ("infp-mediator", "#33a474", "#eaf7f1"),
    "ENFJ": ("enfj-protagonist", "#33a474", "#eaf7f1"),
    "ENFP": ("enfp-campaigner", "#33a474", "#eaf7f1"),
    "ISTJ": ("istj-logistician", "#4298b4", "#eaf5f9"),
    "ISFJ": ("isfj-defender", "#4298b4", "#eaf5f9"),
    "ESTJ": ("estj-executive", "#4298b4", "#eaf5f9"),
    "ESFJ": ("esfj-consul", "#4298b4", "#eaf5f9"),
    "ISTP": ("istp-virtuoso", "#e4ae3a", "#fdf7e7"),
    "ISFP": ("isfp-adventurer", "#e4ae3a", "#fdf7e7"),
    "ESTP": ("estp-entrepreneur", "#e4ae3a", "#fdf7e7"),
    "ESFP": ("esfp-entertainer", "#e4ae3a", "#fdf7e7"),
}


def _fetch_mbti_avatar(code_raw: str, project_dir: Path) -> tuple[str, str]:
    """Auto-fetch the iconic 16Personalities geometric avatar SVG/PNG for any MBTI code.

    Returns (project_relative_path, card_bg_hex). Falls back cleanly to ("", "") if offline or non-MBTI.
    """
    m = re.search(
        r"\b(INTJ|INTP|ENTJ|ENTP|INFJ|INFP|ENFJ|ENFP|ISTJ|ISFJ|ESTJ|ESFJ|ISTP|ISFP|ESTP|ESFP)\b",
        str(code_raw or "").upper(),
    )
    if not m:
        return "", ""
    code = m.group(1)
    slug, _accent, bg_tint = MBTI_ICONIC_MAP[code]
    assets_dir = project_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "png"):
        dest = assets_dir / f"mbti-{code.lower()}.{ext}"
        if dest.is_file() and dest.stat().st_size > 1000:
            return f"assets/{dest.name}", bg_tint
    for ext in ("svg", "png"):
        url = (
            f"https://www.16personalities.com/static/images/personality-types/avatars/{slug}.{ext}"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            if len(data) > 1000:
                dest = assets_dir / f"mbti-{code.lower()}.{ext}"
                dest.write_bytes(data)
                return f"assets/{dest.name}", bg_tint
        except Exception:
            continue
    return "", bg_tint


def mix_bgm_and_voice(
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
        f"lowpass=f=4200,volume={bgm_vol:.3f},"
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


def compile_wechat_eq(
    spec: dict,
    spec_dir: Path,
    project_dir: Path,
    synthesize_fn,
    probe_fn,
    copy_asset_fn,
    sfx_dir: Path,
    bgm_track: Path,
) -> dict:
    """Compile P1: Simulated WeChat High-EQ Reply & Subtext Analysis (960x1280 3:4)."""
    voice_dir = project_dir / "audio_parts"
    raw_sticker = spec.get("incomingSticker")
    sticker_path = (spec_dir / raw_sticker).resolve() if raw_sticker else None
    sticker_rel = (
        copy_asset_fn(spec_dir, raw_sticker, project_dir)
        if (sticker_path and sticker_path.is_file())
        else ""
    )
    stage_top = 430 if sticker_rel else 225
    banner_top = 455 if sticker_rel else 260

    spoken_list = (
        [spec["hookSpoken"]] + [r["spoken"] for r in spec["rounds"]] + [spec["outroSpoken"]]
    )
    wavs = synthesize_fn(
        spoken_list,
        voice_dir,
        spec.get("ttsMode", "auto"),
        spec.get("ttsRate"),
        voice=None,
        voice_gender=spec.get("voiceGender", "male"),
    )

    hook_wav, round_wavs, outro_wav = wavs[0], wavs[1:-1], wavs[-1]
    audio_clips = []
    sfx_cues = []

    t = 0.08
    hook_dur = probe_fn(hook_wav)
    audio_clips.append({"wav": str(hook_wav), "start": t})
    sfx_cues.append({"file": str(sfx_dir / "sfx-pop.wav"), "time": 0.05, "vol": 0.45})
    if sticker_rel:
        sfx_cues.append({"file": str(sfx_dir / "scrapbook-click.wav"), "time": 0.26, "vol": 0.38})
    intro_end = round(t + hook_dur + 0.30, 3)
    t = intro_end

    rounds_meta = []
    for idx, (r, wpath) in enumerate(zip(spec["rounds"], round_wavs)):
        dur = probe_fn(wpath)
        r_start = round(t, 3)
        r_end = round(r_start + dur + 0.34, 3)
        audio_clips.append({"wav": str(wpath), "start": round(r_start + 0.10, 3)})
        sfx_cues.append(
            {"file": str(sfx_dir / "sfx-pop.wav"), "time": round(r_start + 0.02, 3), "vol": 0.42}
        )
        sfx_cues.append(
            {
                "file": str(
                    sfx_dir / "sfx-ding.wav"
                    if r.get("tone") != "bad"
                    else sfx_dir / "scrapbook-click.wav"
                ),
                "time": round(r_start + 0.36, 3),
                "vol": 0.34,
            }
        )
        rounds_meta.append(
            {
                "idx": idx,
                "badge": r["badge"],
                "tone": r.get("tone", "good"),
                "reply": r["reply"],
                "theirReaction": r.get("theirReaction", ""),
                "subtext": r.get("subtext", ""),
                "score": r.get("score", "+30"),
                "start": r_start,
                "end": r_end,
            }
        )
        t = r_end

    outro_dur = probe_fn(outro_wav)
    outro_start = round(t, 3)
    total_dur = round(outro_start + outro_dur + 0.85, 2)
    audio_clips.append({"wav": str(outro_wav), "start": round(outro_start + 0.12, 3)})
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-ding.wav"), "time": round(outro_start + 0.04, 3), "vol": 0.38}
    )

    mix_bgm_and_voice(
        bgm_track,
        total_dur,
        float(spec.get("bgmVolume", 0.18)),
        audio_clips,
        sfx_cues,
        project_dir / "assets/audio.wav",
        voice_dir,
    )

    sticker_html = (
        f'<div class="msg-row left" id="inSticker"><div class="avatar left-av">{spec.get("contactEmoji", "🐱")}</div><div class="sticker-box"><img src="{sticker_rel}" alt="sticker" /></div></div>'
        if sticker_rel
        else ""
    )

    rounds_html = []
    for rm in rounds_meta:
        pill_cls = "type-pill bad" if rm["tone"] == "bad" else "type-pill"
        score_inline = (
            f'<span class="pill-score{" bad" if rm["tone"] == "bad" else ""}">{rm["score"]}</span>'
            if rm.get("score")
            else ""
        )
        react_html = (
            f"""
        <div class="msg-row left react-row" id="react-{rm["idx"]}">
          <div class="avatar left-av">{spec.get("contactEmoji", "🐱")}</div>
          <div class="bubble left-bub">{rm["theirReaction"]}</div>
        </div>"""
            if rm["theirReaction"]
            else ""
        )

        rounds_html.append(f"""
      <div class="round-stage" id="round-{rm["idx"]}">
        <div class="pill-wrap"><div class="{pill_cls}" id="pill-{rm["idx"]}">{rm["badge"]}{score_inline}</div></div>
        <div class="msg-row right" id="reply-{rm["idx"]}">
          <div class="bubble right-bub">{rm["reply"]}</div>
          <div class="avatar right-av">{spec.get("selfEmoji", "😎")}</div>
        </div>
        {react_html}
      </div>""")

    summary_rows = "".join(
        f'<div class="sum-item"><span>{r["badge"]}</span><strong>「{r["reply"]}」</strong><em class="{"bad" if r.get("tone") == "bad" else "good"}">{r.get("score", "+30")}</em></div>'
        for r in spec["rounds"]
    )

    rounds_json = json.dumps(rounds_meta, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{spec["contactName"]} — {spec.get("docTitle", "聊天回话拆解")}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 960px; height: 1280px; overflow: hidden; background: #ededed;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{ position: relative; width: 960px; height: 1280px; overflow: hidden; background: #ededed; }}

    /* Authentic iOS WeChat Status + Nav Bar */
    .wx-topbar {{
      height: 118px; background: #ededed; border-bottom: 1px solid #d9d9d9;
      padding: 42px 28px 14px; display: flex; align-items: center; justify-content: space-between;
      position: relative; z-index: 20;
    }}
    .wx-back {{ font-size: 34px; color: #181818; font-weight: 500; width: 80px; }}
    .wx-title-box {{ text-align: center; }}
    .wx-name {{ font-size: 32px; font-weight: 700; color: #111; }}
    .wx-typing {{ font-size: 18px; color: #576b95; margin-top: 2px; height: 22px; opacity: 0; }}
    .wx-more {{ font-size: 34px; color: #181818; width: 80px; text-align: right; letter-spacing: 3px; }}

    /* Chat Flow Container */
    .chat-area {{ position: relative; padding: 26px 28px; height: 1054px; overflow: hidden; }}
    .wx-time {{
      text-align: center; font-size: 20px; color: #999; margin-bottom: 22px;
    }}
    .msg-row {{
      display: flex; align-items: flex-start; gap: 18px; margin-bottom: 22px; opacity: 0;
    }}
    .msg-row.right {{ justify-content: flex-end; }}
    .avatar {{
      width: 74px; height: 74px; border-radius: 12px; display: flex; align-items: center; justify-content: center;
      font-size: 40px; flex-shrink: 0; box-shadow: 0 2px 6px rgba(0,0,0,0.08);
    }}
    .left-av {{ background: #fff5eb; border: 1px solid #e5e5e5; }}
    .right-av {{ background: #e8f0fe; border: 1px solid #dce6f7; }}

    .bubble {{
      position: relative; max-width: 620px; padding: 20px 26px; border-radius: 14px;
      font-size: 32px; line-height: 1.42; color: #111; font-weight: 500;
      box-shadow: 0 2px 6px rgba(0,0,0,0.04);
    }}
    .left-bub {{ background: #ffffff; }}
    .left-bub::before {{
      content: ""; position: absolute; left: -12px; top: 24px;
      border-width: 8px 12px 8px 0; border-style: solid; border-color: transparent #ffffff transparent transparent;
    }}
    .right-bub {{ background: #95ec69; }}
    .right-bub::after {{
      content: ""; position: absolute; right: -12px; top: 24px;
      border-width: 8px 0 8px 12px; border-style: solid; border-color: transparent transparent transparent #95ec69;
    }}

    .sticker-box {{
      width: 240px; height: 240px; border-radius: 16px; overflow: hidden;
      background: #fff; box-shadow: 0 6px 18px rgba(0,0,0,0.09);
    }}
    .sticker-box img {{ width: 100%; height: 100%; object-fit: cover; }}

    /* Round Stage (cycles cleanly for each reply archetype!) */
    .round-stage {{
      position: absolute; top: {stage_top}px; left: 28px; right: 28px; opacity: 0;
    }}
    .hook-banner {{
      position: absolute; top: {banner_top}px; left: 36px; right: 36px; opacity: 0;
      background: linear-gradient(135deg, #18181b 0%, #27272a 100%);
      color: #fff; border-radius: 22px; padding: 28px 32px;
      border-left: 7px solid #ffe411; box-shadow: 0 18px 42px rgba(0,0,0,0.18);
      text-align: center;
    }}
    .hook-banner-tag {{
      display: inline-block; background: #ffe411; color: #111; font-size: 22px;
      font-weight: 900; padding: 6px 18px; border-radius: 99px; margin-bottom: 14px;
    }}
    .hook-banner-q {{ font-size: 36px; font-weight: 900; line-height: 1.35; color: #fff; }}
    .hook-banner-sub {{ font-size: 23px; color: #a1a1aa; margin-top: 10px; }}
    .pill-wrap {{ text-align: center; margin: 12px 0 28px; }}
    .type-pill {{
      display: inline-flex; align-items: center; gap: 14px; background: #ffe411; color: #111;
      font-size: 34px; font-weight: 900; padding: 12px 32px; border-radius: 16px;
      border: 2.5px solid #111; box-shadow: 0 8px 20px rgba(0,0,0,0.14);
      letter-spacing: 1px;
    }}
    .type-pill.bad {{ background: #fee2e2; color: #b91c1c; border-color: #b91c1c; }}
    .pill-score {{
      font-size: 24px; font-weight: 900; padding: 3px 12px; border-radius: 99px;
      background: #111; color: #86efac; letter-spacing: 0.5px;
    }}
    .pill-score.bad {{ background: #b91c1c; color: #fff; }}

    /* Psychological Subtext Analysis Card */
    .subtext-card {{
      margin-top: 28px; padding: 24px 28px; border-radius: 18px;
      background: rgba(20, 24, 33, 0.92); color: #f9fafb;
      box-shadow: 0 16px 38px rgba(0,0,0,0.22);
      border-left: 6px solid #95ec69;
      opacity: 0;
    }}
    .subtext-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
    .subtext-kicker {{ font-size: 23px; font-weight: 800; color: #fde047; letter-spacing: 1px; }}
    .score-tag {{
      font-size: 21px; font-weight: 800; padding: 4px 14px; border-radius: 99px;
      background: rgba(149,236,105,0.2); color: #86efac; border: 1px solid rgba(149,236,105,0.5);
    }}
    .score-tag.bad {{ background: rgba(239,68,68,0.22); color: #fca5a5; border-color: rgba(239,68,68,0.5); }}
    .subtext-body {{ font-size: 26px; line-height: 1.5; color: #e5e7eb; }}

    /* Summary Cheat-Sheet Overlay */
    .outro-sheet {{
      position: absolute; inset: 118px 0 108px 0; z-index: 25;
      background: rgba(237, 237, 237, 0.97); padding: 38px 36px;
      display: flex; flex-direction: column; justify-content: center; gap: 18px; opacity: 0;
    }}
    .sum-header {{ font-size: 38px; font-weight: 900; text-align: center; color: #111; margin-bottom: 10px; }}
    .sum-item {{
      background: #fff; border-radius: 16px; padding: 20px 24px;
      display: flex; align-items: center; justify-content: space-between; gap: 14px;
      box-shadow: 0 4px 14px rgba(0,0,0,0.06); border: 1px solid #e5e7eb;
    }}
    .sum-item span {{ font-size: 22px; font-weight: 800; background: #ffe411; padding: 5px 12px; border-radius: 8px; flex-shrink: 0; }}
    .sum-item strong {{ font-size: 25px; color: #1f2937; flex: 1; }}
    .sum-item em {{ font-style: normal; font-size: 24px; font-weight: 900; }}
    .sum-item em.good {{ color: #16a34a; }}
    .sum-item em.bad {{ color: #dc2626; }}

    /* Authentic Bottom Input Bar */
    .wx-inputbar {{
      position: absolute; bottom: 0; left: 0; right: 0; height: 108px;
      background: #f7f7f7; border-top: 1px solid #dcdcdc;
      padding: 0 24px; display: flex; align-items: center; gap: 16px; z-index: 30;
    }}
    .wx-icon {{
      width: 52px; height: 52px; border-radius: 50%; border: 2.2px solid #222;
      display: flex; align-items: center; justify-content: center; font-size: 26px; color: #222; font-weight: 700;
    }}
    .wx-input {{
      flex: 1; height: 68px; background: #fff; border-radius: 10px;
      padding: 0 20px; display: flex; align-items: center; font-size: 25px; color: #666;
    }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="wechat-eq" data-start="0" data-duration="{total_dur}" data-width="960" data-height="1280">
    <div class="wx-topbar">
      <div class="wx-back">‹</div>
      <div class="wx-title-box">
        <div class="wx-name">{spec["contactName"]}</div>
        <div class="wx-typing" id="typingHint">对方正在输入...</div>
      </div>
      <div class="wx-more">···</div>
    </div>

    <div class="chat-area">
      <div class="wx-time">{spec.get("chatTime", "上午 10:42")}</div>
      <div class="msg-row left" id="inText">
        <div class="avatar left-av">{spec.get("contactEmoji", "🐱")}</div>
        <div class="bubble left-bub">{spec["incomingText"]}</div>
      </div>
      {sticker_html}

      <div class="hook-banner" id="hookBanner">
        <div class="hook-banner-tag">⚡ {len(rounds_meta)} 种回法实测</div>
        <div class="hook-banner-q">「{spec["incomingText"]}」怎么回？</div>
        <div class="hook-banner-sub">直接看不同回法的真实效果 👇</div>
      </div>

      {"".join(rounds_html)}
    </div>

    <div class="outro-sheet" id="outroSheet">
      <div class="sum-header">{spec.get("outroTitle", "回话速查卡 · 建议收藏")}</div>
      {summary_rows}
      {render_cta_bar_html(spec, default_prompt="点赞收藏，下次直接抄作业", compact=True)}
    </div>

    <div class="wx-inputbar">
      <div class="wx-icon">)))</div>
      <div class="wx-input" id="inputPreview">{spec.get("inputPlaceholder", "输入回复...")}</div>
      <div class="wx-icon">☺</div>
      <div class="wx-icon">+</div>
    </div>

    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const OUTRO_START = {outro_start};
    const ROUNDS = {rounds_json};

    const tl = gsap.timeline({{ paused: true }});
    // Frame-0 rule: incoming message & hook banner visible immediately at t=0.00s
    tl.fromTo('#inText', {{ opacity: 1, y: 0 }}, {{ opacity: 1, y: 0, duration: 0.16 }}, 0);
    if (document.getElementById('inSticker')) {{
      tl.fromTo('#inSticker', {{ opacity: 1, scale: 0.94 }}, {{ opacity: 1, scale: 1, duration: 0.22, ease: 'back.out(1.4)' }}, 0);
    }}
    tl.fromTo('#hookBanner', {{ opacity: 1, y: 0, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.24, ease: 'back.out(1.5)' }}, 0);
    tl.to('#hookBanner', {{ opacity: 0, y: -14, scale: 0.96, duration: 0.16, ease: 'power2.in' }}, Math.max(0.52, INTRO_END - 0.16));

    ROUNDS.forEach((rm) => {{
      const st = '#round-' + rm.idx;
      const pill = '#pill-' + rm.idx;
      const rep = '#reply-' + rm.idx;
      const react = '#react-' + rm.idx;

      tl.set(st, {{ opacity: 1 }}, rm.start);
      tl.fromTo(pill, {{ scale: 0.45, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.22, ease: 'back.out(1.7)' }}, rm.start + 0.02);
      tl.fromTo(rep, {{ opacity: 0, x: 24 }}, {{ opacity: 1, x: 0, duration: 0.22, ease: 'power2.out' }}, rm.start + 0.24);
      if (document.querySelector(react)) {{
        tl.to('#typingHint', {{ opacity: 1, duration: 0.10 }}, rm.start + 0.44);
        tl.to('#typingHint', {{ opacity: 0, duration: 0.10 }}, rm.start + 0.72);
        tl.fromTo(react, {{ opacity: 0, x: -18 }}, {{ opacity: 1, x: 0, duration: 0.22, ease: 'power2.out' }}, rm.start + 0.74);
      }}
      tl.to(st, {{ opacity: 0, y: -14, duration: 0.16 }}, rm.end - 0.16);
    }});

    tl.fromTo('#outroSheet', {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.28, ease: 'power2.out' }}, OUTRO_START);
    {render_cta_gsap_js("OUTRO_START")}

    const inputEl = document.getElementById('inputPreview');
    window.__timelines = {{ 'wechat-eq': tl }};
    window.__seek = function(t) {{
      const c = Math.max(0, Math.min(t, TOTAL));
      let previewText = {json.dumps(spec.get("inputPlaceholder", "输入回复..."), ensure_ascii=False)};
      for (const rm of ROUNDS) {{
        if (c >= rm.start && c < rm.start + 0.26) {{
          previewText = rm.reply;
          break;
        }}
      }}
      inputEl.textContent = previewText;
      tl.time(c);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    return {"project": str(project_dir), "duration": total_dur, "rounds": len(rounds_meta)}


def _pyramid_slices(n: int) -> list[tuple[int, int]]:
    """Row slices that grow 1, 2, 3, ... and fold a short remainder into the base row."""
    if n == 16:
        return [(0, 1), (1, 3), (3, 6), (6, 10), (10, 16)]
    sizes, k = [], 1
    while sum(sizes) < n:
        sizes.append(min(k, n - sum(sizes)))
        k += 1
    if len(sizes) > 1 and sizes[-1] < sizes[-2]:
        sizes[-2] += sizes.pop()
    out, a = [], 0
    for s in sizes:
        out.append((a, a + s))
        a += s
    return out


def compile_mbti_ranking(
    spec: dict,
    spec_dir: Path,
    project_dir: Path,
    synthesize_fn,
    probe_fn,
    copy_asset_fn,
    sfx_dir: Path,
    bgm_track: Path,
) -> dict:
    """Compile P3: MBTI Countdown Podium + 16-Personality Pyramid (default 1080x1440 3:4 portrait; optional 1:1 / 9:16)."""
    aspect = str(spec.get("aspect", "3:4")).strip()
    mb_w, mb_h = {"3:4": (1080, 1440), "9:16": (1080, 1920), "1:1": (1080, 1080)}.get(
        aspect, (1080, 1440)
    )
    voice_dir = project_dir / "audio_parts"
    spoken_list = (
        [spec["hookSpoken"]] + [it["spoken"] for it in spec["topItems"]] + [spec["pyramidSpoken"]]
    )
    wavs = synthesize_fn(
        spoken_list,
        voice_dir,
        spec.get("ttsMode", "auto"),
        spec.get("ttsRate"),
        voice=None,
        voice_gender=spec.get("voiceGender", "male"),
    )

    hook_wav, item_wavs, pyr_wav = wavs[0], wavs[1:-1], wavs[-1]
    audio_clips = []
    sfx_cues = []

    hook_dur = probe_fn(hook_wav)
    intro_end = round(max(1.65, hook_dur + 0.28), 3)
    audio_clips.append({"wav": str(hook_wav), "start": 0.08})
    sfx_cues.append({"file": str(sfx_dir / "sfx-whoosh.wav"), "time": 0.04, "vol": 0.45})
    t = intro_end

    items_meta = []
    for idx, (it, wpath) in enumerate(zip(spec["topItems"], item_wavs)):
        code_str = it.get("code") or it.get("name", "")
        avatar_raw = it.get("avatar") or it.get("image")
        avatar_rel = (
            copy_asset_fn(spec_dir, avatar_raw, project_dir)
            if avatar_raw and (spec_dir / avatar_raw).is_file()
            else ""
        )
        avatar_bg = ""
        is_iconic_mbti = False
        if not avatar_rel:
            fetched_rel, fetched_bg = _fetch_mbti_avatar(code_str, project_dir)
            if fetched_rel:
                avatar_rel = fetched_rel
                avatar_bg = fetched_bg
                is_iconic_mbti = True
        dur = probe_fn(wpath)
        s_start = round(t, 3)
        s_end = round(s_start + dur + 0.30, 3)
        audio_clips.append({"wav": str(wpath), "start": round(s_start + 0.08, 3)})
        sfx_cues.append(
            {
                "file": str(sfx_dir / ("sfx-ding.wav" if it["rank"] == 1 else "sfx-pop.wav")),
                "time": round(s_start + 0.03, 3),
                "vol": 0.42,
            }
        )
        mbti_key = str(code_str).strip().upper()[:4]
        default_col = MBTI_ICONIC_MAP[mbti_key][1] if mbti_key in MBTI_ICONIC_MAP else "#a855f7"
        items_meta.append(
            {
                "idx": idx,
                "rank": it["rank"],
                "code": code_str,
                "nickname": it.get("nickname", ""),
                "dims": it.get("dims", ""),
                "reason": it.get("reason", ""),
                "color": it.get("color", default_col),
                "glyph": str(it.get("glyph") or f"#{it['rank']}"),
                "avatar": avatar_rel,
                "avatarBg": avatar_bg,
                "isIconicMbti": is_iconic_mbti,
                "start": s_start,
                "end": s_end,
            }
        )
        t = s_end

    pyr_dur = probe_fn(pyr_wav)
    pyr_start = round(t, 3)
    total_dur = round(pyr_start + max(3.2, pyr_dur + 0.85), 2)
    audio_clips.append({"wav": str(pyr_wav), "start": round(pyr_start + 0.10, 3)})
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-whoosh.wav"), "time": round(pyr_start + 0.03, 3), "vol": 0.42}
    )
    sfx_cues.append(
        {"file": str(sfx_dir / "sfx-ding.wav"), "time": round(pyr_start + 0.45, 3), "vol": 0.40}
    )

    mix_bgm_and_voice(
        bgm_track,
        total_dur,
        float(spec.get("bgmVolume", 0.22)),
        audio_clips,
        sfx_cues,
        project_dir / "assets/audio.wav",
        voice_dir,
    )

    cards_html = []
    for im in items_meta:
        crown_html = '<div class="crown-icon">👑</div>' if im["rank"] == 1 else ""
        frame_bg = f"background:{im['avatarBg']};" if im.get("avatarBg") else ""
        img_cls = "iconic-char" if im.get("isIconicMbti") else ""
        cards_html.append(f"""
    <div class="mbti-stage" id="mbti-{im["idx"]}">
      <div class="top-question">{spec["questionTitle"]}</div>
      <div class="char-wrap" id="char-{im["idx"]}">
        {crown_html}
        <div class="char-frame" style="border-color:{im["color"]};{frame_bg}">
          {f'<img class="{img_cls}" src="{im["avatar"]}" alt="{im["code"]}" />' if im["avatar"] else f'<div class="char-mono" style="background:linear-gradient(160deg,{im["color"]},#1e1038);">{im["glyph"]}</div>'}
        </div>
      </div>
      <div class="podium-block" id="pod-{im["idx"]}">
        <div class="mbti-code">{im["code"]}</div>
        <div class="podium-step">
          <span class="pod-rank">NO.{im["rank"]}</span>
          <span class="pod-nick">{im["nickname"]}</span>
        </div>
      </div>
      <div class="reason-pill">{" · ".join(x for x in (im["dims"], im["reason"]) if x)}</div>
    </div>""")

    # Stepped pyramid for any N ranked entries (legacy 16 = 1 + 2 + 3 + 4 + 6)
    pyr_codes = [
        str(c)
        for c in (
            spec.get("pyramidOrder")
            or [im["code"] for im in sorted(items_meta, key=lambda m: m["rank"])]
        )
    ]
    tier_slices = _pyramid_slices(len(pyr_codes))
    tier_colors = ["#facc15", "#c084fc", "#38bdf8", "#34d399", "#94a3b8", "#f472b6", "#fb923c"]
    pyr_labels = {
        "introBadge": spec.get("introBadge", "排行榜"),
        "introSub": spec.get("introSub", "来看看你心里的第一名上榜了吗？"),
        "pyramidTitle": spec.get("pyramidTitle", f"{spec['questionTitle']} · 完整榜单"),
        "pyramidCta": spec.get("pyramidCta", "你最认同哪一层？评论区聊聊！"),
    }
    pyr_rows_html = []
    for t_idx, (a, b) in enumerate(tier_slices):
        cells = []
        for pos in range(a, b):
            code = pyr_codes[pos]
            crown = "👑 " if pos == 0 else ""
            row_n = b - a
            cell_w = min(154, int((1024 - 12 * (row_n - 1)) / max(1, row_n)))
            code_fs = max(
                18,
                min(
                    28, int(cell_w * 0.85 / max(2.2, len(code) * (1.0 if code.isascii() else 1.7)))
                ),
            )
            pyr_av, pyr_bg = _fetch_mbti_avatar(code, project_dir)
            av_html = (
                f'<div class="pyr-av" style="background:{pyr_bg};"><img src="{pyr_av}" alt="{code}" /></div>'
                if pyr_av
                else ""
            )
            top_col = (
                MBTI_ICONIC_MAP[code.upper()[:4]][1]
                if code.upper()[:4] in MBTI_ICONIC_MAP
                else tier_colors[t_idx % len(tier_colors)]
            )
            cells.append(f"""
            <div class="pyr-cell" style="border-top: 5px solid {top_col}; width:{cell_w}px;">
              {av_html}
              <div class="pyr-code" style="font-size:{code_fs}px;">{crown}{code}</div>
              <div class="pyr-num">#{pos + 1}</div>
            </div>""")
        pyr_rows_html.append(f'<div class="pyr-row" id="pyr-row-{t_idx}">{"".join(cells)}</div>')

    items_json = json.dumps(items_meta, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{spec["questionTitle"]}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {mb_w}px; height: {mb_h}px; overflow: hidden; background: #1a1033;
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{
      position: relative; width: {mb_w}px; height: {mb_h}px; overflow: hidden;
      background: radial-gradient(circle at 50% 42%, #4c2889 0%, #24134a 58%, #110826 100%);
    }}
    #sparkCanvas {{ position: absolute; inset: 0; width: {mb_w}px; height: {mb_h}px; z-index: 1; pointer-events: none; }}

    .top-question {{
      position: absolute; top: {72 if mb_h >= 1400 else 48}px; left: 50%; transform: translateX(-50%) rotate(-1deg);
      white-space: nowrap; font-size: 46px; font-weight: 900; color: #ffffff;
      padding: 10px 36px; border-radius: 8px;
      background: #140d28; border: 4px solid #facc15; box-shadow: 6px 6px 0 #000000aa;
      paint-order: stroke fill; -webkit-text-stroke: 5px #140d28; letter-spacing: 2px;
    }}

    /* Intro Cover */
    .intro-cover {{
      position: absolute; inset: 0; z-index: 15;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 60px; text-align: center;
    }}
    .intro-badge {{
      font-size: 28px; font-weight: 800; color: #fde047; letter-spacing: 6px; margin-bottom: 24px;
    }}
    .intro-big {{
      font-size: 74px; font-weight: 900; color: #fff; line-height: 1.22;
      text-shadow: 0 8px 30px rgba(0,0,0,0.7);
    }}
    .intro-sub {{
      margin-top: 28px; font-size: 32px; font-weight: 700; color: #e9d5ff;
      background: rgba(255,255,255,0.12); padding: 10px 30px; border-radius: 99px;
    }}

    /* Per-MBTI Podium Stage */
    .mbti-stage {{
      position: absolute; inset: 0; z-index: 10; opacity: 0;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding-top: {88 if mb_h >= 1400 else 64}px; padding-bottom: {72 if mb_h >= 1400 else 44}px;
    }}
    .char-wrap {{ position: relative; margin-bottom: -14px; z-index: 4; }}
    .crown-icon {{
      position: absolute; top: -64px; left: 50%; transform: translateX(-50%);
      font-size: 74px; filter: drop-shadow(0 6px 18px rgba(250,204,21,0.75)); z-index: 6;
    }}
    .char-frame {{
      width: 410px; height: 410px; border-radius: 36px; overflow: hidden;
      border: 5px solid #c084fc; box-shadow: 0 24px 60px rgba(0,0,0,0.65), 0 0 44px rgba(192,132,252,0.35);
      background: #2b1d52;
    }}
    .char-frame img {{ width: 100%; height: 100%; object-fit: cover; }}
    .char-frame img.iconic-char {{ object-fit: contain; padding: 18px; }}
    .char-mono {{ width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; font-size: 150px; font-weight: 900; color: #fff; letter-spacing: 2px; text-shadow: 0 8px 24px rgba(0,0,0,0.5); }}

    .podium-block {{
      width: 520px; text-align: center; z-index: 5;
    }}
    .mbti-code {{
      font-size: 104px; font-weight: 900; letter-spacing: 6px; color: #fff; line-height: 1;
      -webkit-text-stroke: 3px #1e1038;
      text-shadow: 0 10px 24px rgba(0,0,0,0.8);
    }}
    .podium-step {{
      margin-top: 8px; padding: 16px 28px; border-radius: 18px 18px 8px 8px;
      background: linear-gradient(180deg, #e9d5ff 0%, #a855f7 100%);
      color: #1e1038; display: flex; align-items: center; justify-content: center; gap: 18px;
      box-shadow: 0 14px 32px rgba(0,0,0,0.55);
    }}
    .pod-rank {{ font-size: 34px; font-weight: 900; background: #1e1038; color: #fde047; padding: 4px 16px; border-radius: 10px; }}
    .pod-nick {{ font-size: 34px; font-weight: 900; }}

    .reason-pill {{
      margin-top: 22px; font-size: 31px; font-weight: 900; color: #111318;
      background: #fef08a; border: 3.5px solid #111318; box-shadow: 6px 6px 0 #000000aa;
      padding: 10px 28px; border-radius: 6px; max-width: 940px; text-align: center;
      transform: rotate(-0.8deg);
    }}

    /* Closing 16-Personality Pyramid */
    .pyramid-scene {{
      position: absolute; inset: 0; z-index: 20; opacity: 0;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 26px 24px; background: radial-gradient(circle at 50% 45%, rgba(62,32,118,0.96), rgba(14,8,32,0.98));
    }}
    .pyr-title {{ font-size: 44px; font-weight: 900; color: #fde047; margin-bottom: 18px; letter-spacing: 3px; paint-order: stroke fill; -webkit-text-stroke: 7px #111318; filter: drop-shadow(0 5px 0 #111318); }}
    .pyr-stack {{ display: flex; flex-direction: column; align-items: center; gap: 10px; width: 100%; }}
    .pyr-row {{ display: flex; justify-content: center; gap: 10px; opacity: 0; }}
    .pyr-cell {{
      width: 154px; padding: 8px 6px 8px; border-radius: 10px;
      background: linear-gradient(180deg, rgba(255,255,255,0.18), rgba(255,255,255,0.06));
      border: 2px solid rgba(255,255,255,0.28); text-align: center;
      box-shadow: 4px 5px 0 rgba(0,0,0,0.45); display: flex; flex-direction: column; align-items: center;
    }}
    .pyr-av {{ width: 58px; height: 58px; border-radius: 10px; padding: 4px; margin-bottom: 4px; overflow: hidden; display: flex; align-items: center; justify-content: center; }}
    .pyr-av img {{ width: 100%; height: 100%; object-fit: contain; }}
    .pyr-code {{ font-size: 26px; font-weight: 900; color: #fff; letter-spacing: 1px; line-height: 1.1; }}
    .pyr-num {{ font-size: 16px; font-weight: 800; color: #fde047; margin-top: 2px; }}
    .pyr-cta {{ margin-top: 18px; font-size: 30px; font-weight: 900; color: #111318; background: #fde047; border: 3px solid #111318; box-shadow: 5px 5px 0 #000; padding: 8px 26px; transform: rotate(-1deg); }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="mbti-ranking" data-start="0" data-duration="{total_dur}" data-width="{mb_w}" data-height="{mb_h}">
    <canvas id="sparkCanvas" width="{mb_w}" height="{mb_h}" data-layout-ignore></canvas>

    <div class="intro-cover" id="introCover">
      <div class="intro-badge">{pyr_labels["introBadge"]}</div>
      <div class="intro-big" style="font-size:{max(52, min(74, int(880 / max(1, len(spec["questionTitle"])))))}px;">{spec["questionTitle"]}</div>
      <div class="intro-sub">{pyr_labels["introSub"]}</div>
    </div>

    {"".join(cards_html)}

    <div class="pyramid-scene" id="pyrScene">
      <div class="pyr-title">{pyr_labels["pyramidTitle"]}</div>
      <div class="pyr-stack">
        {"".join(pyr_rows_html)}
      </div>
      <div class="pyr-cta">{pyr_labels["pyramidCta"]}</div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，评论区报到", compact=True)}
    </div>

    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const PYR_START = {pyr_start};
    const ITEMS = {items_json};

    const canvas = document.getElementById('sparkCanvas');
    const ctx = canvas.getContext('2d');
    const SW = {mb_w}, SH = {mb_h};
    function drawSparks(t) {{
      ctx.clearRect(0, 0, SW, SH);
      // Rotating soft spotlight rays
      ctx.save();
      ctx.translate(SW / 2, SH * 0.44);
      ctx.rotate(t * 0.18);
      for (let i = 0; i < 12; i++) {{
        ctx.rotate(Math.PI / 6);
        ctx.fillStyle = 'rgba(216, 180, 254, 0.045)';
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-48, -Math.max(SW, SH) * 0.78); ctx.lineTo(48, -Math.max(SW, SH) * 0.78); ctx.closePath(); ctx.fill();
      }}
      ctx.restore();
      // Floating sparkles
      for (let i = 0; i < 56; i++) {{
        const x = ((i * 197 + t * 22) % SW);
        const y = (SH - ((i * 263 + t * 38) % SH));
        const r = 1.5 + (i % 4);
        const a = 0.25 + 0.45 * Math.sin(t * 3 + i);
        ctx.fillStyle = `rgba(253, 224, 71, ${{a.toFixed(3)}})`;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});
    // Frame-0 rule: intro cover visible immediately at t=0.00s
    tl.fromTo('#introCover', {{ scale: 0.96, opacity: 1 }}, {{ scale: 1, opacity: 1, duration: 0.34, ease: 'back.out(1.4)' }}, 0);
    tl.to('#introCover', {{ opacity: 0, scale: 1.08, duration: 0.24 }}, INTRO_END - 0.22);

    ITEMS.forEach((im) => {{
      const st = '#mbti-' + im.idx;
      const ch = '#char-' + im.idx;
      const pod = '#pod-' + im.idx;
      tl.fromTo(st, {{ opacity: 0 }}, {{ opacity: 1, duration: 0.20 }}, im.start);
      tl.fromTo(ch, {{ y: 60, scale: 0.82, opacity: 0 }}, {{ y: 0, scale: 1, opacity: 1, duration: 0.38, ease: 'back.out(1.6)' }}, im.start + 0.04);
      tl.fromTo(pod, {{ y: 40, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.34, ease: 'power3.out' }}, im.start + 0.12);
      tl.to(st, {{ opacity: 0, duration: 0.20 }}, im.end - 0.18);
    }});

    tl.fromTo('#pyrScene', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35 }}, PYR_START);
    // Light up pyramid from bottom row (4) up to crown #1 row (0)!
    [4, 3, 2, 1, 0].forEach((rIdx, step) => {{
      tl.fromTo('#pyr-row-' + rIdx, {{ y: 24, opacity: 0, scale: 0.92 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.32, ease: 'back.out(1.4)' }}, PYR_START + 0.12 + step * 0.16);
    }});
    {render_cta_gsap_js("PYR_START + 0.35")}

    window.__timelines = {{ 'mbti-ranking': tl }};
    window.__seek = function(t) {{
      const c = Math.max(0, Math.min(t, TOTAL));
      drawSparks(c);
      tl.time(c);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    return {"project": str(project_dir), "duration": total_dur, "topItems": len(items_meta)}
