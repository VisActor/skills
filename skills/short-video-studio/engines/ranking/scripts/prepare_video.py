#!/usr/bin/env python3
# ruff: noqa: E402
"""Compile a structured diet / food-calorie ranking JSON spec into a HyperFrames HTML project."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parents[1]
STUDIO_SCRIPTS = SKILL_ROOT.parents[1] / "scripts"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.path.insert(0, str(STUDIO_SCRIPTS))
from generic_fields import (
    build_subtitle_cues,
    fmt_value,
    item_equivalent,
    item_value,
    resolve_image,
    spoken_subtitle,
)  # noqa: E402
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js  # noqa: E402
from studio_voice import (
    resolve_studio_backend,
    synthesize_local_mlx_low_chat,
    synthesize_remote_low_chat,
    synthesize_studio_edge,
)

SFX_DIR = SKILL_ROOT / "assets/audio"
BGM_TRACK = (
    SKILL_ROOT.parents[1] / "assets/music/tracks/cold-funk.mp3"
)  # shared studio music library
SEED_PKG = SKILL_ROOT / "templates/html-project/package.json"


def probe_duration(media_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(media_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


def resolve_edge_tts_cmd() -> list[str] | None:
    found = shutil.which("edge-tts")
    if found:
        return [found]
    for candidate in (
        Path.cwd() / ".cache/video-storytelling-audio-venv/bin/edge-tts",
        SKILL_ROOT.parents[1] / ".cache/video-storytelling-audio-venv/bin/edge-tts",
        SKILL_ROOT.parents[3] / ".cache/video-storytelling-audio-venv/bin/edge-tts",
    ):
        if candidate.is_file():
            return [str(candidate)]
    if (
        subprocess.run(
            [sys.executable, "-m", "edge_tts", "--version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    ):
        return [sys.executable, "-m", "edge_tts"]
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "edge-tts"],
            check=True,
            timeout=35,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if (
            subprocess.run(
                [sys.executable, "-m", "edge_tts", "--version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        ):
            return [sys.executable, "-m", "edge_tts"]
    except Exception:
        pass
    return None


def make_silent_timing_wav(spoken: str, target: Path) -> None:
    dur = max(2.2, round(len(spoken) * 0.21, 2))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{dur:.2f}",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(target),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def synthesize_lines(
    texts: list[str],
    voice_dir: Path,
    tts_mode: str,
    rate: str | None = None,
    voice_gender: str = "male",
) -> list[Path]:
    voice_dir.mkdir(parents=True, exist_ok=True)
    spoken_list = [text.replace("\n", "").strip() for text in texts]
    backend = resolve_studio_backend(tts_mode, voice_gender=voice_gender)

    if backend == "none":
        out_paths: list[Path] = []
        for idx, spoken in enumerate(spoken_list):
            target = voice_dir / f"line-{idx:03d}.wav"
            make_silent_timing_wav(spoken, target)
            out_paths.append(target)
        return out_paths

    if backend == "qwen-mlx":
        return synthesize_local_mlx_low_chat(
            spoken_list,
            voice_dir,
            speed=1.08,
            filename_prefix="line",
            sample_rate=44100,
            channels=2,
            codec="pcm_s16le",
            trim_silence=True,
        )

    if backend == "remote":
        return synthesize_remote_low_chat(
            spoken_list,
            voice_dir,
            speed=1.08,
            seed=53,
            allow_edge_fallback=(tts_mode == "auto"),
            filename_prefix="line",
            sample_rate=44100,
            channels=2,
            codec="pcm_s16le",
            trim_silence=True,
        )

    # Official 2-voice Edge TTS: female -> en-US-AvaMultilingualNeural (+10%, +0Hz), male -> zh-CN-YunxiNeural (+8%, +0Hz)
    return synthesize_studio_edge(
        spoken_list,
        voice_dir,
        voice_gender=voice_gender,
        rate=rate,
        filename_prefix="line",
        sample_rate=44100,
        channels=2,
        codec="pcm_s16le",
        trim_silence=True,
        write_receipt=True,
    )


def build_bgm(duration: float, volume: float, out_wav: Path) -> None:
    fade_out_start = max(0.5, duration - 1.8)
    fc = (
        f"[0:a]atrim=start=12:duration={duration:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates=44100:channel_layouts=stereo,"
        f"lowpass=f=4500,volume={volume:.3f},"
        f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start:.3f}:d=1.8[out]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(BGM_TRACK),
            "-filter_complex",
            fc,
            "-map",
            "[out]",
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


def copy_asset(spec_dir: Path, rel_path: str, project_dir: Path) -> str:
    src = Path(rel_path)
    if not src.is_absolute():
        src = (spec_dir / rel_path).resolve()
    dest = project_dir / "assets" / src.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_file() and src.resolve() != dest.resolve():
        shutil.copyfile(src, dest)
    return f"assets/{src.name}"


def finalize_project_files(spec_path: Path, project_dir: Path, install_deps: bool) -> None:
    shutil.copyfile(SEED_PKG, project_dir / "package.json")
    shutil.copyfile(spec_path, project_dir / "spec.json")
    bundled_gsap = SKILL_ROOT / "assets/lib/gsap.min.js"
    if bundled_gsap.is_file():
        (project_dir / "lib").mkdir(exist_ok=True)
        shutil.copyfile(bundled_gsap, project_dir / "lib/gsap.min.js")
    if install_deps:
        npm = shutil.which("npm")
        if npm:
            try:
                subprocess.run(
                    [npm, "install", "--no-audit", "--no-fund"],
                    cwd=project_dir,
                    check=True,
                    timeout=180,
                )
                gsap = project_dir / "node_modules/gsap/dist/gsap.min.js"
                if gsap.is_file():
                    (project_dir / "lib").mkdir(exist_ok=True)
                    shutil.copyfile(gsap, project_dir / "lib/gsap.min.js")
            except Exception:
                pass


def compile_project(
    spec_path: Path, project_dir: Path, tts_mode: str = "auto", install_deps: bool = False
) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["ttsMode"] = tts_mode
    spec_dir = spec_path.resolve().parent
    project_dir = project_dir.resolve()
    (project_dir / "assets").mkdir(parents=True, exist_ok=True)

    mechanism = spec.get("mechanism", "calorie-ranking")
    if mechanism == "tier-list":
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        from diet_mechanisms import compile_tier_list

        res = compile_tier_list(
            spec,
            spec_dir,
            project_dir,
            synthesize_lines,
            probe_duration,
            copy_asset,
            SFX_DIR,
            BGM_TRACK,
        )
        finalize_project_files(spec_path, project_dir, install_deps)
        return res
    if mechanism == "red-black-cards":
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        from diet_mechanisms import compile_red_black_cards

        res = compile_red_black_cards(
            spec,
            spec_dir,
            project_dir,
            synthesize_lines,
            probe_duration,
            copy_asset,
            SFX_DIR,
            BGM_TRACK,
        )
        finalize_project_files(spec_path, project_dir, install_deps)
        return res
    if mechanism == "equal-kcal-pk":
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        from diet_mechanisms import compile_equal_kcal_pk

        res = compile_equal_kcal_pk(
            spec,
            spec_dir,
            project_dir,
            synthesize_lines,
            probe_duration,
            copy_asset,
            SFX_DIR,
            BGM_TRACK,
        )
        finalize_project_files(spec_path, project_dir, install_deps)
        return res

    voice_dir = project_dir / "audio_parts"

    aspect = str(spec.get("aspect", "3:4")).strip()
    aspect_dims = {
        "3:4": (1080, 1440),
        "9:16": (1080, 1920),
        "16:9": (1280, 720),
        "1:1": (1080, 1080),
    }
    width, height = aspect_dims.get(aspect, (1080, 1440))
    unit_label = spec.get("unitLabel", spec.get("unit", ""))
    short_unit = spec.get("shortUnit", unit_label.split("/")[0].strip() if unit_label else "")
    max_kcal = float(
        spec.get("maxValue", spec.get("maxKcal", max(item_value(it) for it in spec["items"]) * 1.1))
    )
    rate = spec.get("ttsRate")
    bgm_vol = float(spec.get("bgmVolume", 0.22))

    voice_gender = spec.get("voiceGender", "male")
    texts = [spec["hookSpoken"]] + [it["spoken"] for it in spec["items"]] + [spec["outroSpoken"]]
    wavs = synthesize_lines(
        texts, voice_dir, tts_mode=tts_mode, rate=rate, voice_gender=voice_gender
    )
    hook_wav, item_wavs, outro_wav = wavs[0], wavs[1:-1], wavs[-1]

    sfx_cues = []
    audio_clips = []
    hook_dur = probe_duration(hook_wav)
    intro_end = round(max(1.65, hook_dur + 0.32), 3)
    audio_clips.append({"wav": str(hook_wav), "start": 0.08})
    sfx_cues.append({"file": str(SFX_DIR / "sfx-whoosh.wav"), "time": 0.03, "vol": 0.55})
    t = intro_end

    hook_sub = spoken_subtitle(spec, spec["hookSpoken"], spec.get("hookSub"))
    sub_segments = [(hook_sub, 0.08, round(0.08 + hook_dur, 3), intro_end)]

    segments = []
    allow_tc = bool(spec.get("allowTextCards"))
    for idx, (item, wav_path) in enumerate(zip(spec["items"], item_wavs)):
        img_rel = resolve_image(
            copy_asset,
            spec_dir,
            project_dir,
            item,
            idx,
            w=width,
            h=height,
            allow_text_cards=allow_tc,
        )
        dur = probe_duration(wav_path)
        bumper_start = round(t, 3)
        bumper_dur = 0.58 if item["rank"] > 1 else 0.72
        bumper_end = round(bumper_start + bumper_dur, 3)
        card_start = bumper_end
        card_end = round(card_start + dur + 0.32, 3)

        sfx_cues.append(
            {
                "file": str(SFX_DIR / "sfx-whoosh.wav"),
                "time": round(bumper_start + 0.03, 3),
                "vol": 0.48,
            }
        )
        if item["rank"] == 1:
            sfx_cues.append(
                {
                    "file": str(SFX_DIR / "sfx-ding.wav"),
                    "time": round(card_start + 0.05, 3),
                    "vol": 0.42,
                }
            )
        else:
            sfx_cues.append(
                {
                    "file": str(SFX_DIR / "sfx-pop.wav"),
                    "time": round(card_start + 0.03, 3),
                    "vol": 0.38,
                }
            )
        v_start = round(card_start + 0.04, 3)
        audio_clips.append({"wav": str(wav_path), "start": v_start})
        item_sub = spoken_subtitle(spec, item["spoken"], item.get("sub"))
        sub_segments.append((item_sub, card_start, round(v_start + dur, 3), card_end))

        segments.append(
            {
                "idx": idx,
                "rank": item["rank"],
                "name": item["name"],
                "kcal": item.get("valueLabel") or fmt_value(item_value(item)),
                "kcalNum": item_value(item),
                "riceEq": item_equivalent(item),
                "badge": item.get("badge", ""),
                "color": item.get("color", "#ffe033"),
                "image": img_rel,
                "sub": item_sub,
                "bumperStart": bumper_start,
                "bumperEnd": bumper_end,
                "cardStart": card_start,
                "cardEnd": card_end,
            }
        )
        t = card_end

    outro_dur = probe_duration(outro_wav)
    outro_start = round(t, 3)
    total_dur = round(outro_start + max(3.0, outro_dur + 0.85), 2)
    outro_v_start = round(outro_start + 0.10, 3)
    audio_clips.append({"wav": str(outro_wav), "start": outro_v_start})
    sfx_cues.append(
        {"file": str(SFX_DIR / "sfx-ding.wav"), "time": round(outro_start + 0.05, 3), "vol": 0.35}
    )
    outro_sub = spoken_subtitle(spec, spec["outroSpoken"], spec.get("outroSub"))
    sub_segments.append((outro_sub, outro_start, round(outro_v_start + outro_dur, 3), total_dur))
    tunnel_sub_cues = build_subtitle_cues(sub_segments, max_chars=20 if height > width else 26)

    bgm_wav = voice_dir / "bgm.wav"
    build_bgm(total_dur, bgm_vol, bgm_wav)

    master_wav = project_dir / "assets/audio.wav"
    inputs = ["-i", str(bgm_wav)]
    filter_parts = ["[0:a]aformat=sample_rates=44100:channel_layouts=stereo[bg]"]
    mix_labels = ["[bg]"]
    in_idx = 1
    for clip in audio_clips:
        inputs += ["-i", clip["wav"]]
        ms = int(round(clip["start"] * 1000))
        lbl = f"[v{in_idx}]"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=1.22,adelay={ms}|{ms}{lbl}"
        )
        mix_labels.append(lbl)
        in_idx += 1
    for cue in sfx_cues:
        inputs += ["-i", cue["file"]]
        ms = int(round(cue["time"] * 1000))
        lbl = f"[s{in_idx}]"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={cue['vol']},adelay={ms}|{ms}{lbl}"
        )
        mix_labels.append(lbl)
        in_idx += 1

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[mix]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[mix]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(master_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    food_cards_html = []
    for seg in segments:
        food_cards_html.append(f"""
    <div class="food-scene" id="food-{seg["idx"]}">
      <img class="food-photo" id="photo-{seg["idx"]}" src="{seg["image"]}" alt="{seg["name"]}" />
      <div class="food-scrim" data-layout-ignore></div>
      <div class="sv-callout-cluster" id="hud-{seg["idx"]}">
        <div class="sv-top-row">
          <div class="sv-rank-ribbon" style="background:{seg["color"]};"><span>NO.{seg["rank"]}</span></div>
          <div class="sv-item-name">{seg["name"]}</div>
        </div>
        <div class="sv-metric-row">
          <span class="sv-stat-hero sv-kcal-num" style="color:{seg["color"]};">{seg["kcal"]}</span>
          <span class="sv-unit-sticker">{unit_label}</span>
        </div>
        <div class="sv-tags-row">
          {f'<span class="sv-tape-tag alt">{seg["riceEq"]}</span>' if seg["riceEq"] else ""}
          {f'<span class="sv-tape-tag">{seg["badge"]}</span>' if seg["badge"] else ""}
        </div>
      </div>
    </div>""")

    summary_rows = []
    for seg in sorted(segments, key=lambda s: s["rank"]):
        bar_pct = max(8, min(100, round(seg["kcalNum"] / max_kcal * 100)))
        row_cls = "lb-row champion" if seg["rank"] == 1 else "lb-row"
        summary_rows.append(f"""
        <div class="{row_cls}" id="lb-r{seg["rank"]}">
          <div class="lb-rank" style="background:{seg["color"]}; color:#09090b;">NO.{seg["rank"]}</div>
          <div class="lb-thumb"><img src="{seg["image"]}" alt="{seg["name"]}" /></div>
          <div class="lb-info">
            <div class="lb-name">{seg["name"]} <span class="lb-tag">{seg["badge"]}</span></div>
            <div class="lb-bar-bg"><div class="lb-bar-val" id="lb-bar-{seg["rank"]}" data-target="{bar_pct}" style="background:{seg["color"]};"></div></div>
          </div>
          <div class="lb-kcal" style="color:{seg["color"]};">{seg["kcal"]} <small>{short_unit}</small></div>
        </div>""")

    segments_json = json.dumps(segments, ensure_ascii=False)
    ranks_ordered = [s["rank"] for s in sorted(segments, key=lambda s: s["rank"])]
    ranks_json = json.dumps(ranks_ordered)

    is_portrait = height > width
    title1_px = 76 if is_portrait else 96
    title2_px = 86 if is_portrait else 106
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{spec["titleTop"]}{spec["titleBottom"]}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px; height: {height}px; overflow: hidden; background: #000;
      font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; background: #000; }}
    #tunnelCanvas {{ position: absolute; inset: 0; width: {width}px; height: {height}px; z-index: 1; }}
    .disclaimer {{ position: absolute; top: 18px; right: 22px; z-index: 40; font-size: 18px; font-weight: 700; color: rgba(255,255,255,0.88); text-shadow: 0 2px 6px #000; }}
    .intro-layer {{ position: absolute; inset: 0; z-index: 10; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 0 48px; pointer-events: none; }}
    .intro-title {{ text-align: center; line-height: 1.15; font-weight: 900; letter-spacing: 3px; filter: drop-shadow(0 10px 24px rgba(0,0,0,0.92)); }}
    .intro-line-1 {{ font-size: {title1_px}px; color: #ffe033; -webkit-text-stroke: 6px #000; paint-order: stroke fill; text-shadow: 0 6px 20px rgba(0,0,0,0.95); }}
    .intro-line-2 {{ font-size: {title2_px}px; color: #ffffff; -webkit-text-stroke: 6px #000; paint-order: stroke fill; text-shadow: 0 6px 20px rgba(0,0,0,0.95); margin-top: 8px; }}
    .rank-bumper {{ position: absolute; inset: 0; z-index: 15; display: flex; flex-direction: column; align-items: center; justify-content: center; opacity: 0; pointer-events: none; }}
    .rank-num {{ font-size: 240px; font-weight: 900; line-height: 1; color: #ffe033; -webkit-text-stroke: 10px #000; paint-order: stroke fill; text-shadow: 0 0 42px rgba(255,224,51,0.55), 0 14px 36px #000; }}
    .rank-sublabel {{ margin-top: 6px; font-size: 30px; font-weight: 800; letter-spacing: 8px; color: rgba(255,255,255,0.9); }}
    .food-scene {{ position: absolute; inset: 0; z-index: 20; opacity: 0; overflow: hidden; background: #0a0a0c; }}
    .food-photo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; will-change: transform; }}
    .food-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.56) 0%, rgba(0,0,0,0.06) 36%, rgba(0,0,0,0.12) 64%, rgba(0,0,0,0.78) 100%), radial-gradient(ellipse 68% 36% at 24% 14%, rgba(0,0,0,0.52) 0%, transparent 72%); }}
    {SHORTVIDEO_FX_CSS}
    .sv-callout-cluster {{ position: absolute; top: {72 if is_portrait else 38}px; left: 38px; right: 38px; display: flex; flex-direction: column; align-items: flex-start; gap: 14px; pointer-events: none; }}
    .sv-top-row {{ display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }}
    .sv-rank-ribbon {{ font-size: {30 if is_portrait else 26}px; }}
    .sv-item-name {{ font-size: {56 if is_portrait else 48}px; font-weight: 900; color: #ffffff; letter-spacing: 2px; paint-order: stroke fill; -webkit-text-stroke: 9px #111318; filter: drop-shadow(0 5px 0 #111318) drop-shadow(0 10px 22px rgba(0,0,0,0.72)); }}
    .sv-metric-row {{ display: flex; align-items: flex-end; gap: 14px; margin-top: 2px; }}
    .sv-kcal-num {{ font-size: {108 if is_portrait else 88}px; letter-spacing: -1px; }}
    .sv-unit-sticker {{ font-size: {26 if is_portrait else 22}px; font-weight: 900; color: #111318; background: #ffffff; border: 3px solid #111318; box-shadow: 4px 4px 0 #111318; padding: 4px 14px; margin-bottom: 12px; transform: skewX(-8deg); }}
    .sv-tags-row {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 2px; }}
    .sv-tape-tag {{ font-size: {24 if is_portrait else 20}px; }}
    .sub-wrap {{ position: absolute; bottom: {116 if is_portrait else 36}px; left: 48px; right: 48px; text-align: center; z-index: 30; }}
    .douyin-sub {{ display: inline-block; font-size: {44 if is_portrait else 42}px; font-weight: 900; line-height: 1.36; color: #fff; letter-spacing: 1.5px; -webkit-text-stroke: 8px #0b0d12; paint-order: stroke fill; filter: drop-shadow(0 5px 14px rgba(0,0,0,0.92)); }}
    .outro-scene {{ position: absolute; inset: 0; z-index: 25; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 36px 76px 76px; background: rgba(6,7,10,0.88); opacity: 0; }}
    .lb-header {{ font-size: 38px; font-weight: 900; color: #ffe033; letter-spacing: 3px; margin-bottom: 20px; }}
    .lb-list {{ width: 100%; max-width: 1040px; display: flex; flex-direction: column; gap: 12px; }}
    .lb-row {{ display: flex; align-items: center; gap: 18px; padding: 12px 20px; border-radius: 14px; background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.12); opacity: 0; }}
    .lb-row.champion {{ background: rgba(255,224,51,0.14); border: 1.5px solid rgba(255,224,51,0.65); }}
    .lb-rank {{ width: 76px; text-align: center; font-size: 20px; font-weight: 900; padding: 6px 0; border-radius: 8px; flex-shrink: 0; }}
    .lb-thumb {{ width: 82px; height: 52px; border-radius: 8px; overflow: hidden; flex-shrink: 0; }}
    .lb-thumb img {{ width: 100%; height: 100%; object-fit: cover; }}
    .lb-info {{ flex: 1; }}
    .lb-name {{ font-size: 24px; font-weight: 800; color: #fff; display: flex; align-items: center; gap: 12px; }}
    .lb-tag {{ font-size: 15px; font-weight: 600; color: rgba(255,255,255,0.68); }}
    .lb-bar-bg {{ margin-top: 8px; width: 100%; height: 8px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; }}
    .lb-bar-val {{ height: 100%; width: 0%; border-radius: 99px; }}
    .lb-kcal {{ width: 148px; text-align: right; font-size: 32px; font-weight: 900; font-variant-numeric: tabular-nums; flex-shrink: 0; }}
    .lb-kcal small {{ font-size: 16px; opacity: 0.8; }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="diet-film" data-start="0" data-duration="{total_dur}" data-width="{width}" data-height="{height}">
    <canvas id="tunnelCanvas" width="{width}" height="{height}" data-layout-ignore></canvas>
    <div class="disclaimer" data-layout-ignore>{spec.get("disclaimer", "")}</div>
    <div class="intro-layer" id="introLayer">
      <div class="intro-title" id="introTitle">
        <div class="intro-line-1">{spec["titleTop"]}</div>
        <div class="intro-line-2">{spec["titleBottom"]}</div>
      </div>
    </div>
    <div class="rank-bumper" id="rankBumper">
      <div class="rank-num" id="rankNum">5</div>
      <div class="rank-sublabel" id="rankLabel">RANKING</div>
    </div>
{"".join(food_cards_html)}
    <div class="outro-scene" id="outroScene">
      <div class="lb-header">{spec.get("outroHeader", "TOP 榜单总览")}</div>
      <div class="lb-list">{"".join(summary_rows)}</div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，榜单随时翻看", compact=True)}
    </div>
    <div class="sub-wrap" id="tunnelSubWrap"><div class="douyin-sub" id="tunnelSubText">{tunnel_sub_cues[0]["text"] if tunnel_sub_cues else hook_sub}</div></div>
    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>
  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const OUTRO_START = {outro_start};
    const SEGMENTS = {segments_json};
    const RANKS = {ranks_json};
    const SUB_CUES = {json.dumps(tunnel_sub_cues, ensure_ascii=False)};
    const W = {width}, H = {height};

    const canvas = document.getElementById('tunnelCanvas');
    const ctx = canvas.getContext('2d');
    function drawTunnel(t) {{
      const cx = W / 2, cy = H / 2;
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
      ctx.strokeStyle = 'rgba(255,255,255,0.28)'; ctx.lineWidth = 1.2;
      for (let i = 0; i <= 20; i++) {{
        const x = (i / 20) * W;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x, 0); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x, H); ctx.stroke();
      }}
      for (let i = 0; i < 14; i++) {{
        const phase = ((i / 14) + (t * 1.85) % 1) % 1;
        const p = Math.pow(phase, 2.35);
        const dy = p * (H / 2);
        ctx.strokeStyle = `rgba(255,255,255,${{(0.08 + p * 0.42).toFixed(3)}})`;
        ctx.lineWidth = 1 + p * 1.4;
        ctx.beginPath(); ctx.moveTo(0, cy - dy); ctx.lineTo(W, cy - dy); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, cy + dy); ctx.lineTo(W, cy + dy); ctx.stroke();
      }}
      for (let i = 0; i < 46; i++) {{
        const side = i % 2 === 0 ? -1 : 1;
        const angle = (side === 1 ? 0 : Math.PI) + (((i * 37) % 100) / 100 - 0.5) * 1.05;
        const pulse = ((t * 4.5 + i * 0.31) % 1);
        const r1 = 230 + pulse * 140, r2 = Math.max(W, H);
        ctx.strokeStyle = `rgba(255,255,255,${{(0.22 + (1 - pulse) * 0.65).toFixed(3)}})`;
        ctx.lineWidth = 1.2 + (i % 3) * 1.1;
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(angle) * r1, cy + Math.sin(angle) * r1); ctx.lineTo(cx + Math.cos(angle) * r2, cy + Math.sin(angle) * r2); ctx.stroke();
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});
    // Frame-0 rule: intro title immediately visible at t=0.00s
    tl.fromTo('#introTitle', {{ scale: 0.94, opacity: 1 }}, {{ scale: 1.0, opacity: 1, duration: 0.42, ease: 'back.out(1.6)' }}, 0);
    tl.to('#introLayer', {{ opacity: 0, scale: 1.12, duration: 0.28 }}, INTRO_END - 0.25);

    SEGMENTS.forEach((seg, i) => {{
      const bStart = seg.bumperStart, bEnd = seg.bumperEnd, cStart = seg.cardStart, cEnd = seg.cardEnd, cDur = cEnd - cStart;
      tl.fromTo('#rankBumper', {{ opacity: 0, scale: 0.35 }}, {{ opacity: 1, scale: 1.06, duration: 0.32, ease: 'back.out(1.7)' }}, bStart);
      tl.to('#rankBumper', {{ opacity: 0, scale: 1.45, duration: 0.22 }}, bEnd - 0.20);
      const foodSel = '#food-' + seg.idx, photoSel = '#photo-' + seg.idx, hudSel = '#hud-' + seg.idx;
      tl.fromTo(foodSel, {{ opacity: 0 }}, {{ opacity: 1, duration: 0.24 }}, cStart);
      tl.fromTo(photoSel, {{ scale: i % 2 === 0 ? 1.04 : 1.14, x: i % 2 === 0 ? -16 : 16 }}, {{ scale: i % 2 === 0 ? 1.15 : 1.04, x: i % 2 === 0 ? 16 : -14, duration: cDur, ease: 'none' }}, cStart);
      tl.fromTo(hudSel, {{ x: -46, scale: 0.88, opacity: 0 }}, {{ x: 0, scale: 1, opacity: 1, duration: 0.34, ease: 'back.out(1.5)' }}, cStart + 0.08);
      tl.to(foodSel, {{ opacity: 0, duration: 0.20 }}, cEnd - 0.18);
    }});

    tl.fromTo('#outroScene', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.38 }}, OUTRO_START);
    RANKS.forEach((rank, idx) => {{
      const rowSel = '#lb-r' + rank, barSel = '#lb-bar-' + rank;
      const target = document.querySelector(barSel).getAttribute('data-target') + '%';
      tl.fromTo(rowSel, {{ x: -36, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.34 }}, OUTRO_START + 0.15 + idx * 0.11);
      tl.fromTo(barSel, {{ width: '0%' }}, {{ width: target, duration: 0.55 }}, OUTRO_START + 0.30 + idx * 0.11);
    }});
    {render_cta_gsap_js("OUTRO_START + 0.25")}

    const rankNumEl = document.getElementById('rankNum');
    const rankLabelEl = document.getElementById('rankLabel');
    const tunnelSubWrap = document.getElementById('tunnelSubWrap');
    const tunnelSubEl = document.getElementById('tunnelSubText');
    function syncDietTunnel(clamped) {{
      drawTunnel(clamped);
      for (const seg of SEGMENTS) {{
        if (clamped >= seg.bumperStart - 0.02 && clamped <= seg.bumperEnd + 0.05) {{
          rankNumEl.textContent = String(seg.rank);
          rankLabelEl.textContent = seg.rank === 1 ? 'CHAMPION · NO.1' : `TOP ${{seg.rank}} RANKING`;
          break;
        }}
      }}
      let activeSub = '';
      for (let i = 0; i < SUB_CUES.length; i++) {{
        const cue = SUB_CUES[i];
        if (clamped >= cue.start && (clamped < cue.end || (i === SUB_CUES.length - 1 && clamped <= cue.end + 0.05))) {{
          activeSub = cue.text;
          break;
        }}
      }}
      if (activeSub) {{
        tunnelSubEl.textContent = activeSub;
        tunnelSubWrap.style.opacity = '1';
      }} else {{
        tunnelSubWrap.style.opacity = '0';
      }}
    }}
    tl.eventCallback('onUpdate', () => syncDietTunnel(tl.time()));
    window.__timelines = {{ 'diet-film': tl }};
    window.__seek = function(t) {{
      const clamped = Math.max(0, Math.min(t, TOTAL));
      tl.time(clamped);
      syncDietTunnel(clamped);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
    finalize_project_files(spec_path, project_dir, install_deps)

    return {"project": str(project_dir), "duration": total_dur, "items": len(segments)}


def render_project_mp4(project_dir: Path) -> Path:
    project_dir = project_dir.resolve()
    out_mp4 = project_dir / "film.mp4"
    hf_bin = project_dir / "node_modules/.bin/hyperframes"
    if hf_bin.exists():
        try:
            subprocess.run(
                [
                    str(hf_bin),
                    "render",
                    "--workers=1",
                    "--experimental-fast-capture",
                    "--output",
                    str(out_mp4),
                    str(project_dir),
                ],
                cwd=project_dir,
                check=True,
            )
            if out_mp4.is_file() and out_mp4.stat().st_size > 10_000:
                return out_mp4
        except Exception:
            pass
    sys.path.insert(0, str(SKILL_ROOT / "scripts"))
    from playwright_render import render_with_playwright

    return render_with_playwright(project_dir, out_mp4)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Path to diet / calorie ranking JSON spec")
    parser.add_argument(
        "--out", type=Path, required=True, help="Output HyperFrames project directory"
    )
    parser.add_argument("--tts", choices=("auto", "edge", "remote", "none"), default="auto")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()

    result = compile_project(args.spec, args.out, tts_mode=args.tts, install_deps=args.install)
    if args.render:
        result["mp4"] = str(render_project_mp4(args.out))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
