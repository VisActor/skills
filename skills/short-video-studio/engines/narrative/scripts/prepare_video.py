#!/usr/bin/env python3
# ruff: noqa: E402
"""Compile a structured philosophy / psychology growth video JSON spec into a HyperFrames HTML project."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parents[1]
STUDIO_SCRIPTS = SKILL_ROOT.parents[1] / "scripts"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.path.insert(0, str(STUDIO_SCRIPTS))
from shortvideo_fx import SHORTVIDEO_FX_CSS, render_cta_bar_html, render_cta_gsap_js
from studio_voice import (
    resolve_studio_backend,
    synthesize_local_mlx_low_chat,
    synthesize_remote_low_chat,
    synthesize_studio_edge,
)
from synthesize_bgm import synthesize as synthesize_score

SFX_DIR = SKILL_ROOT / "assets/audio"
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
    data = json.loads(proc.stdout)
    return float(data["format"]["duration"])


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


def synthesize_texts(
    texts: list[str],
    voice_dir: Path,
    tts_mode: str,
    rate: str | None = None,
    voice: str | None = None,
    voice_gender: str = "male",
) -> list[Path]:
    return synthesize_lines(
        [{"spoken": t} for t in texts],
        voice_dir,
        tts_mode,
        rate,
        voice=voice,
        voice_gender=voice_gender,
    )


def synthesize_lines(
    lines: list[dict],
    voice_dir: Path,
    tts_mode: str,
    rate: str | None = None,
    voice: str | None = None,
    voice_gender: str = "female",
) -> list[Path]:
    voice_dir.mkdir(parents=True, exist_ok=True)
    spoken_list = []
    for idx, item in enumerate(lines):
        raw_spoken = str(item.get("spoken") or "").replace("\n", "").strip()
        if not raw_spoken and item.get("html"):
            raw_spoken = re.sub(r"<[^>]+>", "", str(item["html"])).replace("\n", "").strip()
        if not raw_spoken:
            raise ValueError(f"narrative line {idx} is missing spoken narration text")
        spoken_list.append(raw_spoken)
    backend = resolve_studio_backend(tts_mode, voice_gender=voice_gender)

    if backend == "none":
        print(
            "WARNING: --tts none produces a SILENT video without voiceover narration!",
            file=sys.stderr,
            flush=True,
        )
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

    # Official 2-voice Edge TTS: female -> en-US-AvaMultilingualNeural (+0%, +0Hz), male -> zh-CN-YunxiNeural (-2%, +0Hz)
    return synthesize_studio_edge(
        spoken_list,
        voice_dir,
        voice_gender=voice_gender,
        voice=voice,
        rate=rate,
        filename_prefix="line",
        sample_rate=44100,
        channels=2,
        codec="pcm_s16le",
        trim_silence=True,
        write_receipt=True,
    )


def build_score(bpm: int) -> dict:
    return {
        "version": 1,
        "reason": "Contemplative A-minor neoclassical piano arpeggio with warm string pad and cello bass",
        "bpm": bpm,
        "bars": 8,
        "seed": 42,
        "events": [
            {
                "instrument": "pad",
                "beat": 0,
                "beats": 8,
                "velocity": 0.42,
                "notes": [57, 60, 64, 71],
            },
            {"instrument": "bass", "beat": 0, "beats": 7.5, "velocity": 0.48, "notes": [45]},
            {"instrument": "pluck", "beat": 0, "beats": 2.0, "velocity": 0.72, "notes": [69]},
            {"instrument": "pluck", "beat": 1.5, "beats": 2.0, "velocity": 0.62, "notes": [72]},
            {"instrument": "pluck", "beat": 3.0, "beats": 2.5, "velocity": 0.76, "notes": [76]},
            {"instrument": "pluck", "beat": 5.0, "beats": 2.0, "velocity": 0.64, "notes": [71]},
            {"instrument": "pluck", "beat": 6.5, "beats": 1.5, "velocity": 0.58, "notes": [69]},
            {
                "instrument": "pad",
                "beat": 8,
                "beats": 8,
                "velocity": 0.42,
                "notes": [53, 57, 60, 64],
            },
            {"instrument": "bass", "beat": 8, "beats": 7.5, "velocity": 0.48, "notes": [41]},
            {"instrument": "pluck", "beat": 8, "beats": 2.0, "velocity": 0.70, "notes": [69]},
            {"instrument": "pluck", "beat": 9.5, "beats": 2.0, "velocity": 0.62, "notes": [72]},
            {"instrument": "pluck", "beat": 11.0, "beats": 2.5, "velocity": 0.74, "notes": [74]},
            {"instrument": "pluck", "beat": 13.0, "beats": 2.0, "velocity": 0.64, "notes": [72]},
            {"instrument": "pluck", "beat": 14.5, "beats": 1.5, "velocity": 0.56, "notes": [69]},
            {
                "instrument": "pad",
                "beat": 16,
                "beats": 8,
                "velocity": 0.40,
                "notes": [55, 60, 64, 71],
            },
            {"instrument": "bass", "beat": 16, "beats": 7.5, "velocity": 0.46, "notes": [48]},
            {"instrument": "pluck", "beat": 16, "beats": 2.0, "velocity": 0.72, "notes": [72]},
            {"instrument": "pluck", "beat": 17.5, "beats": 2.0, "velocity": 0.65, "notes": [76]},
            {"instrument": "pluck", "beat": 19.0, "beats": 2.5, "velocity": 0.78, "notes": [79]},
            {"instrument": "pluck", "beat": 21.0, "beats": 2.0, "velocity": 0.66, "notes": [76]},
            {"instrument": "pluck", "beat": 22.5, "beats": 1.5, "velocity": 0.58, "notes": [74]},
            {
                "instrument": "pad",
                "beat": 24,
                "beats": 8,
                "velocity": 0.40,
                "notes": [52, 59, 62, 67],
            },
            {"instrument": "bass", "beat": 24, "beats": 7.5, "velocity": 0.48, "notes": [40]},
            {"instrument": "pluck", "beat": 24, "beats": 2.0, "velocity": 0.70, "notes": [71]},
            {"instrument": "pluck", "beat": 25.5, "beats": 2.0, "velocity": 0.62, "notes": [74]},
            {"instrument": "pluck", "beat": 27.0, "beats": 2.5, "velocity": 0.74, "notes": [76]},
            {"instrument": "pluck", "beat": 29.0, "beats": 3.0, "velocity": 0.62, "notes": [71]},
        ],
    }


def render_bgm(duration: float, bpm: int, out_wav: Path, work_dir: Path) -> None:
    score_json = work_dir / "score.json"
    raw_wav = work_dir / "bgm_raw.wav"
    score_json.write_text(
        json.dumps(build_score(bpm), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    synthesize_score(score_json, raw_wav, duration)
    fade_out_start = max(0.5, duration - 1.6)
    fc = (
        f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,"
        f"aecho=0.8:0.75:65|140:0.35|0.22,"
        f"lowpass=f=3200,highpass=f=55,"
        f"volume=0.34,afade=t=in:st=0:d=0.9,afade=t=out:st={fade_out_start:.3f}:d=1.6[out]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_wav),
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


def _aligned_caption_html(spoken: str, raw_html: str | None) -> str:
    """Keep rich <span class='hl'> markup when its plain text matches spoken; else mirror spoken verbatim."""
    spoken_clean = re.sub(r"\s+", " ", str(spoken or "").replace("\n", "")).strip()
    if not raw_html:
        return html_lib.escape(spoken_clean)
    plain_html = re.sub(r"<[^>]+>", "", str(raw_html))
    def norm(s):
        return re.sub(r"[\s，。！？!?；;、：:,.\"'“”‘’·—\-（）()【】\[\]]+", "", s).lower()
    if norm(plain_html) == norm(spoken_clean):
        return str(raw_html)
    # Auto-insert a clean visual line break near a midpoint comma/pause for long lines
    if len(spoken_clean) > 15:
        mid = len(spoken_clean) // 2
        best = None
        for m in re.finditer(r"[，。！？；：、,]", spoken_clean):
            pos = m.end()
            if 5 <= pos <= len(spoken_clean) - 4:
                if best is None or abs(pos - mid) < abs(best - mid):
                    best = pos
        if best is not None:
            return (
                html_lib.escape(spoken_clean[:best]) + "<br>" + html_lib.escape(spoken_clean[best:])
            )
    return html_lib.escape(spoken_clean)


def compile_project(
    spec_path: Path, project_dir: Path, tts_mode: str = "auto", install_deps: bool = False
) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["ttsMode"] = tts_mode
    spec_dir = spec_path.resolve().parent
    project_dir = project_dir.resolve()
    (project_dir / "assets").mkdir(parents=True, exist_ok=True)

    mechanism = spec.get("mechanism", "philosophy-term")
    bgm_track = (
        SKILL_ROOT.parents[1] / "assets/music/tracks/cold-funk.mp3"
    )  # shared studio music library
    if mechanism == "wechat-eq":
        from growth_mechanisms import compile_wechat_eq

        res = compile_wechat_eq(
            spec,
            spec_dir,
            project_dir,
            synthesize_texts,
            probe_duration,
            copy_asset,
            SFX_DIR,
            bgm_track,
        )
        finalize_project_files(spec_path, project_dir, install_deps)
        return res
    if mechanism == "mbti-ranking":
        from growth_mechanisms import compile_mbti_ranking

        res = compile_mbti_ranking(
            spec,
            spec_dir,
            project_dir,
            synthesize_texts,
            probe_duration,
            copy_asset,
            SFX_DIR,
            bgm_track,
        )
        finalize_project_files(spec_path, project_dir, install_deps)
        return res

    voice_dir = project_dir / "audio_parts"

    portraits = spec.get("portraits", {})
    p_focus = copy_asset(spec_dir, portraits["focus"], project_dir)
    p_left = copy_asset(spec_dir, portraits.get("left", portraits["focus"]), project_dir)
    p_right = copy_asset(spec_dir, portraits.get("right", portraits["focus"]), project_dir)

    rate = spec.get("ttsRate")
    bpm = int(spec.get("bgmBpm", 88))
    voice_gender = spec.get("voiceGender", "female")
    wav_paths = synthesize_lines(
        spec["lines"], voice_dir, tts_mode=tts_mode, rate=rate, voice_gender=voice_gender
    )

    timeline = []
    t = 0.08
    sfx_cues = [{"file": str(SFX_DIR / "sfx-whoosh.wav"), "time": 0.04, "vol": 0.30}]
    pulse_times = [0.85]
    sfx_map = {
        "ding": ("sfx-ding.wav", 0.28),
        "pop": ("sfx-pop.wav", 0.30),
        "whoosh": ("sfx-whoosh.wav", 0.32),
    }

    for idx, (item, wav_path) in enumerate(zip(spec["lines"], wav_paths)):
        dur = probe_duration(wav_path)
        start = t
        end = start + dur
        timeline.append(
            {
                "index": idx,
                "start": round(start, 3),
                "end": round(end, 3),
                "dur": round(dur, 3),
                "wav": str(wav_path),
                "html": _aligned_caption_html(item["spoken"], item.get("html"))
                if spec.get("syncSubtitlesWithSpoken", True)
                else (item.get("html") or html_lib.escape(item["spoken"])),
                "isIntro": bool(item.get("isIntro")),
                "diagram": item.get("diagram", "none"),
                "isOutro": bool(item.get("isOutro")),
            }
        )
        sfx_key = item.get("sfx")
        if sfx_key in sfx_map:
            fname, vol = sfx_map[sfx_key]
            cue_t = 1.25 if idx == 0 else round(start + 0.06, 3)
            sfx_cues.append({"file": str(SFX_DIR / fname), "time": cue_t, "vol": vol})
        if item.get("pulse") and idx > 0:
            pulse_times.append(round(start + 0.12, 3))

        # Comfortable natural breath pauses between sentences (avoids rushed / breathless delivery)
        gap = 0.28 if idx == 0 else (0.26 if idx < len(spec["lines"]) - 2 else 0.34)
        t = end + gap

    intro_end = round(timeline[0]["end"] + 0.16, 3)
    sfx_cues.append(
        {
            "file": str(SFX_DIR / "scrapbook-paper-turn.wav"),
            "time": round(max(0.1, intro_end - 0.08), 3),
            "vol": 0.38,
        }
    )
    sfx_cues.append(
        {
            "file": str(SFX_DIR / "sfx-whoosh.wav"),
            "time": round(timeline[-1]["start"] - 0.06, 3),
            "vol": 0.34,
        }
    )
    total_dur = round(t + 0.75, 2)

    bgm_wav = voice_dir / "bgm.wav"
    render_bgm(total_dur, bpm, bgm_wav, voice_dir)

    master_wav = project_dir / "assets/audio.wav"
    inputs = ["-i", str(bgm_wav)]
    filter_parts = ["[0:a]aformat=sample_rates=44100:channel_layouts=stereo[bg]"]
    mix_labels = ["[bg]"]
    in_idx = 1
    for seg in timeline:
        inputs += ["-i", seg["wav"]]
        ms = int(round(seg["start"] * 1000))
        lbl = f"[v{in_idx}]"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=1.18,adelay={ms}|{ms}{lbl}"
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

    diags = spec.get("diagrams", {})
    prop = diags.get(
        "proposition",
        {
            "leftCn": "存在",
            "leftEn": "Existence",
            "relation": "先于 · 决定",
            "rightCn": "本质",
            "rightEn": "Essence",
            "motto": spec.get("termForeign", ""),
        },
    )
    contrast = diags.get(
        "contrast",
        {
            "leftTitle": "器物",
            "leftFormula": "先有定义 → 后有实体",
            "leftTag": "本质先定",
            "rightTitle": "主体",
            "rightFormula": "先入世界 → 后塑自我",
            "rightTag": "存在在先",
        },
    )
    const_nodes = diags.get("constellation", {}).get(
        "nodes", ["起点", "行动选择", "持续承担", "最终自我"]
    )
    while len(const_nodes) < 4:
        const_nodes.append("")
    next_ep = spec.get("nextEpisode", {"no": "NO.02", "term": "荒诞", "en": "NEXT CONCEPT"})

    captions_html = "\n".join(
        f'      <div class="caption-line" id="cap-{seg["index"]}">{seg["html"]}</div>'
        for seg in timeline
        if not seg["isIntro"] and not seg["isOutro"]
    )
    timeline_json = json.dumps(timeline, ensure_ascii=False)
    pulses_json = json.dumps(pulse_times)

    aspect = str(spec.get("aspect", "3:4")).strip()
    ph_w, ph_h = {"3:4": (1080, 1440), "9:16": (1080, 1920)}.get(aspect, (1080, 1440))
    ph_tall = ph_h >= 1800

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{spec["term"]} — {spec.get("episodeTag", "")}</title>
  <script src="lib/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {ph_w}px; height: {ph_h}px; overflow: hidden; background: #060608;
      font-family: "Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", Georgia, serif;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{
      position: relative; width: {ph_w}px; height: {ph_h}px; overflow: hidden;
      background: radial-gradient(ellipse 90% 62% at 50% 34%, #1d1b18 0%, #0b0b0e 58%, #040406 100%);
    }}
    .bg-texture {{
      position: absolute; inset: 0; opacity: 0.45; pointer-events: none;
      background-image:
        repeating-linear-gradient(-34deg, rgba(255,255,255,0.032) 0px, rgba(255,255,255,0.032) 2px, rgba(0,0,0,0.26) 2px, rgba(0,0,0,0.26) 9px, rgba(255,255,255,0.015) 9px, rgba(255,255,255,0.015) 14px),
        repeating-linear-gradient(-28deg, rgba(255,255,255,0.025) 0px, rgba(0,0,0,0.35) 18px, rgba(255,255,255,0.02) 32px);
      filter: contrast(1.4);
    }}
    #vfxCanvas {{ position: absolute; inset: 0; width: {ph_w}px; height: {ph_h}px; z-index: 4; pointer-events: none; }}
    .bg-vignette {{ position: absolute; inset: 0; z-index: 5; background: radial-gradient(circle at 50% 42%, transparent 34%, rgba(0,0,0,0.76) 100%); pointer-events: none; }}
    .halo-stage {{ position: absolute; top: {100 if ph_tall else 48}px; left: {140 if ph_tall else 200}px; width: {800 if ph_tall else 680}px; height: {800 if ph_tall else 680}px; z-index: 6; opacity: 0; pointer-events: none; }}
    .halo-stage svg {{ width: 100%; height: 100%; overflow: visible; }}
    .top-header {{
      position: absolute; top: {86 if ph_tall else 44}px; left: 72px; right: 72px; z-index: 18;
      display: flex; align-items: center; justify-content: space-between;
      border-bottom: 1px solid rgba(240, 226, 123, 0.22); padding-bottom: 12px; opacity: 0;
    }}
    .top-tag {{ font-size: 24px; letter-spacing: 6px; color: rgba(240, 226, 123, 0.86); font-weight: 600; }}
    .top-code {{ font-family: Georgia, serif; font-size: 20px; letter-spacing: 3px; color: rgba(245, 242, 235, 0.48); }}
    .intro-card {{
      position: absolute; inset: 0; z-index: 35;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 0 80px; text-align: center;
      background: radial-gradient(ellipse 75% 50% at 50% 46%, rgba(34, 30, 22, 0.78) 0%, rgba(6, 6, 8, 0.96) 76%);
    }}
    .intro-ring-svg {{ position: absolute; width: 780px; height: 780px; top: 50%; left: 50%; transform: translate(-50%, -50%); opacity: 0.55; pointer-events: none; }}
    .intro-kicker {{ font-size: 34px; letter-spacing: 10px; color: rgba(240, 226, 123, 0.92); font-weight: 600; opacity: 0; }}
    .intro-rule {{ width: 0px; height: 1.5px; margin: 30px auto; background: linear-gradient(90deg, transparent, #f0e27b, transparent); box-shadow: 0 0 16px rgba(240, 226, 123, 0.65); }}
    .intro-lead {{ font-size: 38px; letter-spacing: 6px; color: rgba(245, 242, 235, 0.82); margin-bottom: 26px; opacity: 0; }}
    .intro-term {{ font-size: 104px; font-weight: 700; letter-spacing: 12px; color: #f6e785; text-shadow: 0 10px 36px rgba(0,0,0,0.95), 0 0 48px rgba(240,226,123,0.38); opacity: 0; }}
    .intro-fr {{ margin-top: 24px; font-family: Georgia, serif; font-style: italic; font-size: 32px; letter-spacing: 2.5px; color: rgba(245, 242, 235, 0.64); opacity: 0; }}
    .flash-overlay {{ position: absolute; inset: 0; z-index: 38; background: radial-gradient(circle at 50% 45%, rgba(255,244,184,0.55), rgba(240,226,123,0.12) 55%, transparent 80%); opacity: 0; pointer-events: none; }}
    .carousel-stage {{ position: absolute; top: {185 if ph_tall else 112}px; left: 0; width: 1080px; height: {625 if ph_tall else 470}px; z-index: 12; overflow: hidden; opacity: 0; }}
    .carousel-track {{ position: absolute; top: 12px; left: 0; display: flex; align-items: center; gap: 88px; will-change: transform; }}
    .portrait-card {{ position: relative; width: {470 if ph_tall else 370}px; height: {600 if ph_tall else 450}px; flex-shrink: 0; overflow: hidden; background: #111; box-shadow: 0 30px 80px rgba(0,0,0,0.88), 0 0 0 1px rgba(240,226,123,0.22); }}
    .portrait-card img {{ width: 100%; height: 100%; object-fit: cover; object-position: center 16%; filter: grayscale(100%) contrast(1.08) brightness(0.96); will-change: transform; }}
    .portrait-card.side {{ width: {340 if ph_tall else 270}px; height: {435 if ph_tall else 330}px; opacity: 0.40; filter: brightness(0.65); }}
    .corner {{ position: absolute; width: 26px; height: 26px; border-color: rgba(240, 226, 123, 0.85); border-style: solid; z-index: 5; pointer-events: none; }}
    .corner.tl {{ top: 12px; left: 12px; border-width: 2px 0 0 2px; }}
    .corner.tr {{ top: 12px; right: 12px; border-width: 2px 2px 0 0; }}
    .corner.bl {{ bottom: 12px; left: 12px; border-width: 0 0 2px 2px; }}
    .corner.br {{ bottom: 12px; right: 12px; border-width: 0 2px 2px 0; }}
    .meta-bar {{ position: absolute; top: {832 if ph_tall else 592}px; left: 0; width: 100%; z-index: 15; text-align: center; opacity: 0; }}
    .meta-name {{ font-size: 27px; letter-spacing: 5px; color: rgba(245, 242, 235, 0.62); }}
    .diagram-stage {{ position: absolute; top: {905 if ph_tall else 646}px; left: 68px; width: 944px; height: {335 if ph_tall else 305}px; z-index: 20; pointer-events: none; }}
    .diag-panel {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; opacity: 0; }}
    .prop-box-row {{ display: flex; align-items: center; gap: 28px; }}
    .prop-node {{ padding: 20px 36px; border: 1.5px solid rgba(240, 226, 123, 0.65); background: rgba(20, 18, 14, 0.78); box-shadow: 0 0 32px rgba(240, 226, 123, 0.14); text-align: center; border-radius: 6px; }}
    .prop-node .cn {{ font-size: 42px; font-weight: 700; color: #f0e27b; letter-spacing: 6px; }}
    .prop-node .en {{ font-family: Georgia, serif; font-style: italic; font-size: 20px; color: rgba(245,242,235,0.62); margin-top: 6px; letter-spacing: 2px; }}
    .prop-arrow {{ display: flex; flex-direction: column; align-items: center; gap: 6px; }}
    .prop-arrow-label {{ font-size: 20px; letter-spacing: 4px; color: rgba(240, 226, 123, 0.85); }}
    .prop-motto {{ margin-top: 24px; font-family: Georgia, serif; font-style: italic; font-size: 28px; letter-spacing: 2px; color: rgba(240, 226, 123, 0.80); }}
    .split-grid {{ width: 100%; display: grid; grid-template-columns: 1fr 1fr; gap: 28px; }}
    .split-card {{ padding: 22px 26px; border-radius: 10px; background: rgba(14,15,20,0.82); border: 1px solid rgba(255,255,255,0.15); display: flex; flex-direction: column; align-items: center; text-align: center; opacity: 0; }}
    .split-card.human {{ background: rgba(28,24,15,0.85); border: 1.5px solid rgba(240,226,123,0.62); box-shadow: 0 0 32px rgba(240,226,123,0.16); }}
    .split-title {{ font-size: 28px; font-weight: 700; letter-spacing: 4px; color: #d1d5db; margin-top: 10px; }}
    .split-card.human .split-title {{ color: #f0e27b; }}
    .split-formula {{ margin-top: 10px; font-size: 23px; letter-spacing: 2px; color: rgba(245,242,235,0.78); }}
    .split-tag {{ margin-top: 12px; font-size: 18px; letter-spacing: 3px; padding: 4px 14px; border-radius: 99px; background: rgba(255,255,255,0.08); color: #9ca3af; }}
    .split-card.human .split-tag {{ background: rgba(240,226,123,0.18); color: #f6e785; }}
    .constellation-box {{ width: 100%; padding: 20px 24px; border-radius: 12px; background: rgba(16,15,12,0.76); border: 1px solid rgba(240,226,123,0.30); }}
    .caption-zone {{ position: absolute; top: {1285 if ph_tall else 985}px; left: 64px; width: 952px; height: {250 if ph_tall else 235}px; z-index: 25; display: flex; align-items: center; justify-content: center; }}
    .caption-line {{ position: absolute; width: 100%; text-align: center; font-size: {54 if ph_tall else 48}px; line-height: 1.50; letter-spacing: 3px; font-weight: 600; color: #f5f2eb; text-shadow: 0 4px 22px rgba(0,0,0,0.95), 0 1px 4px #000; opacity: 0; }}
    .caption-line .hl {{ color: #f6e785; text-shadow: 0 0 26px rgba(240,226,123,0.42), 0 4px 18px rgba(0,0,0,0.95); border-bottom: 2px solid rgba(240,226,123,0.55); padding-bottom: 3px; }}
    .outro-card {{ position: absolute; inset: 0; z-index: 32; display: flex; flex-direction: column; align-items: center; justify-content: center; background: radial-gradient(ellipse 85% 60% at 50% 48%, rgba(24,20,14,0.99) 0%, #050507 78%); opacity: 0; pointer-events: none; }}
    .outro-kicker {{ font-size: 28px; letter-spacing: 10px; color: rgba(240,226,123,0.78); margin-bottom: 28px; }}
    .outro-svg-wrap {{ width: 340px; height: 220px; margin-bottom: 28px; }}
    .outro-lead {{ font-size: 40px; letter-spacing: 6px; color: rgba(245,242,235,0.85); margin-bottom: 18px; }}
    .outro-next-term {{ font-size: 118px; font-weight: 700; letter-spacing: 18px; color: #f6e785; text-shadow: 0 0 52px rgba(240,226,123,0.45), 0 10px 30px #000; }}
    .outro-en {{ margin-top: 20px; font-family: Georgia, serif; font-size: 24px; letter-spacing: 6px; color: rgba(245,242,235,0.52); }}
    .bottom-hud {{ position: absolute; bottom: {108 if ph_tall else 56}px; left: 50%; transform: translateX(-50%); z-index: 40; display: flex; flex-direction: column; align-items: center; gap: 12px; }}
    .progress-wrap {{ width: 320px; height: 2.5px; background: rgba(255,255,255,0.14); overflow: hidden; border-radius: 99px; }}
    .progress-fill {{ width: 0%; height: 100%; background: linear-gradient(90deg, #b89b3c, #f6e785); }}
    .timecode {{ font-family: "Courier New", Georgia, monospace; font-size: 20px; letter-spacing: 4px; color: rgba(240,226,123,0.55); }}
    {SHORTVIDEO_FX_CSS}
  </style>
</head>
<body>
  <div id="root" data-composition-id="growth-film" data-start="0" data-duration="{total_dur}" data-width="{ph_w}" data-height="{ph_h}">
    <div class="bg-texture" data-layout-ignore></div>
    <canvas id="vfxCanvas" width="{ph_w}" height="{ph_h}" data-layout-ignore></canvas>
    <div class="bg-vignette" data-layout-ignore></div>

    <div class="halo-stage" id="haloStage" data-layout-ignore>
      <svg viewBox="0 0 800 800">
        <g id="haloOuter" transform="translate(400,400)">
          <circle r="370" fill="none" stroke="rgba(240,226,123,0.18)" stroke-width="1" stroke-dasharray="6 10" />
          <circle r="342" fill="none" stroke="rgba(240,226,123,0.12)" stroke-width="1" />
          <circle cx="0" cy="-342" r="4" fill="#f0e27b" opacity="0.7" />
        </g>
        <g id="haloInner" transform="translate(400,400)">
          <circle r="305" fill="none" stroke="rgba(240,226,123,0.22)" stroke-width="1.2" stroke-dasharray="28 14 4 14" />
          <polygon points="0,-290 251,145 -251,145" fill="none" stroke="rgba(240,226,123,0.07)" stroke-width="1" />
          <polygon points="0,290 251,-145 -251,-145" fill="none" stroke="rgba(240,226,123,0.07)" stroke-width="1" />
        </g>
      </svg>
    </div>

    <div class="intro-card" id="introCard">
      <svg class="intro-ring-svg" viewBox="0 0 800 800" data-layout-ignore>
        <g id="introAstrolabe" transform="translate(400,400)">
          <circle r="340" fill="none" stroke="rgba(240,226,123,0.22)" stroke-width="1.2" stroke-dasharray="8 12" />
          <circle r="290" fill="none" stroke="rgba(240,226,123,0.30)" stroke-width="1" />
        </g>
      </svg>
      <div class="intro-kicker" id="introKicker">{spec.get("episodeTag", "")}</div>
      <div class="intro-rule" id="introRule"></div>
      <div class="intro-lead" id="introLead">{spec.get("introLead", "今天我们要聊的是")}</div>
      <div class="intro-term" id="introTerm">{spec["term"]}</div>
      <div class="intro-fr" id="introFr">{spec.get("termForeign", "")}</div>
    </div>

    <div class="flash-overlay" id="flashOverlay" data-layout-ignore></div>

    <div class="top-header" id="topHeader">
      <span class="top-tag">{spec.get("episodeTag", "")}</span>
      <span class="top-code">{spec.get("eraCode", "")}</span>
    </div>

    <div class="carousel-stage" id="carouselStage">
      <div class="carousel-track" id="carouselTrack">
        <div class="portrait-card side" id="cardLeft"><img src="{p_left}" alt="Left" /></div>
        <div class="portrait-card focus" id="cardFocus">
          <div class="corner tl"></div><div class="corner tr"></div><div class="corner bl"></div><div class="corner br"></div>
          <img id="focusImg" src="{p_focus}" alt="Focus" />
        </div>
        <div class="portrait-card side" id="cardRight"><img src="{p_right}" alt="Right" /></div>
      </div>
    </div>

    <div class="meta-bar" id="metaBar">
      <div class="meta-name">{spec.get("thinker", "")} · {spec.get("thinkerYears", "")}</div>
    </div>

    <div class="diagram-stage" data-layout-ignore>
      <div class="diag-panel" id="diagProp">
        <div class="prop-box-row">
          <div class="prop-node"><div class="cn">{prop["leftCn"]}</div><div class="en">{prop["leftEn"]}</div></div>
          <div class="prop-arrow">
            <div class="prop-arrow-label">{prop["relation"]}</div>
            <svg width="150" height="28" viewBox="0 0 150 28">
              <line id="propArrowLine" x1="4" y1="14" x2="134" y2="14" stroke="#f6e785" stroke-width="3" stroke-dasharray="140" stroke-dashoffset="140" />
              <polygon points="130,5 146,14 130,23" fill="#f6e785" />
            </svg>
          </div>
          <div class="prop-node"><div class="cn">{prop["rightCn"]}</div><div class="en">{prop["rightEn"]}</div></div>
        </div>
        <div class="prop-motto">{prop.get("motto", "")}</div>
      </div>

      <div class="diag-panel" id="diagContrast">
        <div class="split-grid">
          <div class="split-card" id="splitLeft">
            <div class="split-title">{contrast["leftTitle"]}</div>
            <div class="split-formula">{contrast["leftFormula"]}</div>
            <div class="split-tag">{contrast["leftTag"]}</div>
          </div>
          <div class="split-card human" id="splitRight">
            <div class="split-title">{contrast["rightTitle"]}</div>
            <div class="split-formula">{contrast["rightFormula"]}</div>
            <div class="split-tag">{contrast["rightTag"]}</div>
          </div>
        </div>
      </div>

      <div class="diag-panel" id="diagConstellation">
        <div class="constellation-box">
          <svg width="890" height="230" viewBox="0 0 890 230">
            <path id="constPath" d="M 95,120 L 315,72 L 545,142 L 785,88" fill="none" stroke="#f6e785" stroke-width="3" stroke-dasharray="760" stroke-dashoffset="760" />
            <path d="M 95,120 L 290,175 M 315,72 L 520,42 M 545,142 L 760,182" fill="none" stroke="rgba(240,226,123,0.22)" stroke-width="1.5" stroke-dasharray="6 6" />
            <g id="cNode1" opacity="0"><circle cx="95" cy="120" r="13" fill="#181610" stroke="#f6e785" stroke-width="3" /><text x="95" y="164" fill="#e5e7eb" font-size="24" text-anchor="middle">{const_nodes[0]}</text></g>
            <g id="cNode2" opacity="0"><circle cx="315" cy="72" r="13" fill="#181610" stroke="#f6e785" stroke-width="3" /><text x="315" y="38" fill="#f6e785" font-size="24" text-anchor="middle">{const_nodes[1]}</text></g>
            <g id="cNode3" opacity="0"><circle cx="545" cy="142" r="13" fill="#181610" stroke="#f6e785" stroke-width="3" /><text x="545" y="188" fill="#f6e785" font-size="24" text-anchor="middle">{const_nodes[2]}</text></g>
            <g id="cNode4" opacity="0"><circle cx="785" cy="88" r="20" fill="#f6e785" /><text x="785" y="146" fill="#ffffff" font-weight="bold" font-size="27" text-anchor="middle">{const_nodes[3]}</text></g>
          </svg>
        </div>
      </div>
    </div>

    <div class="caption-zone">
{captions_html}
    </div>

    <div class="outro-card" id="outroCard">
      <div class="outro-kicker">NEXT EPISODE · {next_ep["no"]}</div>
      <div class="outro-svg-wrap" data-layout-ignore>
        <svg viewBox="0 0 340 220" width="340" height="220">
          <line id="sisSlope" x1="20" y1="195" x2="310" y2="45" stroke="rgba(240,226,123,0.65)" stroke-width="2.5" stroke-dasharray="340" stroke-dashoffset="340" />
          <circle id="sisBoulder" cx="215" cy="70" r="28" fill="rgba(246,231,133,0.14)" stroke="#f6e785" stroke-width="2.5" opacity="0" />
          <g id="sisFigure" stroke="#f5f2eb" stroke-width="2.6" stroke-linecap="round" fill="none" opacity="0">
            <circle cx="166" cy="96" r="7" />
            <path d="M168,104 L152,134 L134,158 M152,134 L172,146 L178,128 M168,106 L192,88" />
          </g>
        </svg>
      </div>
      <div class="outro-lead">{spec.get("outroLead", "下一期我们讲")}</div>
      <div class="outro-next-term" id="outroTerm">{next_ep["term"]}</div>
      <div class="outro-en">{next_ep.get("en", "")}</div>
      {render_cta_bar_html(spec, default_prompt="点赞收藏，下期继续拆解", compact=True)}
    </div>

    <div class="bottom-hud" data-layout-ignore>
      <div class="progress-wrap"><div class="progress-fill" id="progressFill"></div></div>
      <div class="timecode" id="timecodeEl">00:00 / 00:{int(round(total_dur)):02d}</div>
    </div>

    <audio src="assets/audio.wav" data-start="0" data-duration="{total_dur}"></audio>
  </div>

  <script>
    const TOTAL = {total_dur};
    const INTRO_END = {intro_end};
    const TIMELINE = {timeline_json};
    const PULSES = {pulses_json};

    const canvas = document.getElementById('vfxCanvas');
    const ctx = canvas.getContext('2d');
    const W = {ph_w}, H = {ph_h};
    const MOTES = Array.from({{ length: 76 }}, (_, i) => ({{
      x0: ((i * 173 + 41) % 1000) / 1000 * W,
      y0: ((i * 293 + 97) % 1000) / 1000 * H,
      r: 1.2 + (i % 5) * 0.85,
      vy: 26 + (i % 7) * 9,
      vx: ((i % 9) - 4) * 4.5,
      phase: (i * 0.77) % (Math.PI * 2),
      alpha: 0.22 + (i % 6) * 0.11,
    }}));

    function drawVfx(t) {{
      ctx.clearRect(0, 0, W, H);
      const sway = Math.sin(t * 0.55) * 35;
      const rayGrad = ctx.createLinearGradient(120 + sway, 0, 820 + sway, 1450);
      rayGrad.addColorStop(0, 'rgba(246, 231, 133, 0.085)');
      rayGrad.addColorStop(0.55, 'rgba(240, 226, 123, 0.032)');
      rayGrad.addColorStop(1, 'rgba(0, 0, 0, 0)');
      ctx.fillStyle = rayGrad;
      ctx.beginPath(); ctx.moveTo(-80, 0); ctx.lineTo(540 + sway, 0); ctx.lineTo(1080, 1520); ctx.lineTo(180, 1520); ctx.closePath(); ctx.fill();

      for (const pt of PULSES) {{
        const dt = t - pt;
        if (dt >= 0 && dt <= 1.65) {{
          const p = dt / 1.65;
          const ease = 1 - Math.pow(1 - p, 2.4);
          const alpha = (1 - p) * 0.42;
          ctx.strokeStyle = `rgba(246, 231, 133, ${{alpha.toFixed(3)}})`;
          ctx.lineWidth = 2.5 * (1 - p * 0.6);
          ctx.beginPath(); ctx.arc(W / 2, H * 0.48, 60 + ease * 680, 0, Math.PI * 2); ctx.stroke();
        }}
      }}
      for (const m of MOTES) {{
        const x = (m.x0 + m.vx * t + Math.sin(t * 1.1 + m.phase) * 18 + W * 4) % W;
        const y = (m.y0 - m.vy * t + H * 8) % H;
        const a = m.alpha * (0.55 + 0.45 * Math.sin(t * 2.6 + m.phase));
        ctx.fillStyle = `rgba(246, 231, 133, ${{a.toFixed(3)}})`;
        ctx.beginPath(); ctx.arc(x, y, m.r, 0, Math.PI * 2); ctx.fill();
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});
    // Frame-0 rule: intro title & kicker are immediately visible at t=0.00s (no blank first frame!)
    tl.fromTo('#introKicker', {{ opacity: 1, y: 0 }}, {{ opacity: 1, y: 0, duration: 0.18 }}, 0);
    tl.fromTo('#introRule', {{ width: 220 }}, {{ width: 320, duration: 0.32, ease: 'power2.out' }}, 0);
    tl.fromTo('#introLead', {{ opacity: 1, y: 0 }}, {{ opacity: 1, y: 0, duration: 0.18 }}, 0);
    tl.fromTo('#introTerm', {{ opacity: 1, scale: 0.95 }}, {{ opacity: 1, scale: 1.0, duration: 0.32, ease: 'back.out(1.4)' }}, 0);
    tl.fromTo('#introFr', {{ opacity: 0.85, y: 4 }}, {{ opacity: 1, y: 0, duration: 0.28, ease: 'power2.out' }}, 0);
    tl.fromTo('#flashOverlay', {{ opacity: 0 }}, {{ opacity: 0.85, duration: 0.14 }}, INTRO_END - 0.18);
    tl.to('#flashOverlay', {{ opacity: 0, duration: 0.32 }}, INTRO_END - 0.04);
    tl.to('#introCard', {{ opacity: 0, duration: 0.28 }}, INTRO_END - 0.18);

    tl.to('#carouselStage', {{ opacity: 1, duration: 0.4 }}, INTRO_END - 0.18);
    tl.to('#haloStage', {{ opacity: 1, duration: 0.9 }}, INTRO_END + 0.3);
    tl.fromTo('#carouselTrack', {{ x: {390 if ph_tall else 420} }}, {{ x: {-123 if ph_tall else -3}, duration: 1.9, ease: 'power3.inOut' }}, INTRO_END - 0.18);
    tl.fromTo('#cardFocus', {{ scale: 0.85, opacity: 0.65 }}, {{ scale: 1.0, opacity: 1.0, duration: 1.6 }}, INTRO_END + 0.10);
    tl.to(['#cardLeft', '#cardRight'], {{ opacity: 0.0, duration: 0.75 }}, INTRO_END + 1.35);
    tl.fromTo('#focusImg', {{ scale: 1.0, y: 0 }}, {{ scale: 1.08, y: -14, duration: TOTAL - INTRO_END, ease: 'none' }}, INTRO_END);
    tl.to('#topHeader', {{ opacity: 1, duration: 0.6 }}, INTRO_END + 0.1);
    tl.to('#metaBar', {{ opacity: 1, duration: 0.6 }}, INTRO_END + 1.2);
    tl.to('#progressFill', {{ width: '100%', duration: TOTAL, ease: 'none' }}, 0);

    TIMELINE.forEach((seg, idx) => {{
      const nextStart = TIMELINE[idx + 1] ? TIMELINE[idx + 1].start : TOTAL;
      if (seg.diagram === 'proposition') {{
        tl.fromTo('#diagProp', {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.38 }}, seg.start);
        tl.to('#propArrowLine', {{ strokeDashoffset: 0, duration: 0.65 }}, seg.start + 0.22);
        tl.to('#diagProp', {{ opacity: 0, duration: 0.25 }}, nextStart - 0.12);
      }} else if (seg.diagram === 'contrast-left') {{
        tl.to('#diagContrast', {{ opacity: 1, duration: 0.2 }}, seg.start);
        tl.fromTo('#splitLeft', {{ opacity: 0, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.42 }}, seg.start + 0.06);
      }} else if (seg.diagram === 'contrast-right') {{
        tl.fromTo('#splitRight', {{ opacity: 0, x: 24 }}, {{ opacity: 1, x: 0, duration: 0.45 }}, seg.start + 0.05);
        tl.to('#splitLeft', {{ opacity: 0.52, duration: 0.35 }}, seg.start + 0.10);
        tl.to('#diagContrast', {{ opacity: 0, duration: 0.25 }}, nextStart - 0.12);
      }} else if (seg.diagram === 'constellation-1') {{
        tl.fromTo('#diagConstellation', {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.35 }}, seg.start);
        tl.to('#cNode1', {{ opacity: 1, duration: 0.25 }}, seg.start + 0.08);
        tl.to('#cNode2', {{ opacity: 1, duration: 0.28 }}, seg.start + 0.45);
        tl.to('#constPath', {{ strokeDashoffset: 380, duration: 0.9 }}, seg.start + 0.20);
      }} else if (seg.diagram === 'constellation-2') {{
        tl.to('#cNode3', {{ opacity: 1, duration: 0.28 }}, seg.start + 0.10);
        tl.to('#constPath', {{ strokeDashoffset: 0, duration: 0.85 }}, seg.start + 0.15);
        tl.to('#cNode4', {{ opacity: 1, duration: 0.42 }}, seg.start + 0.70);
        tl.to('#diagConstellation', {{ opacity: 0, duration: 0.25 }}, nextStart - 0.10);
      }}
      if (!seg.isIntro && !seg.isOutro) {{
        const sel = '#cap-' + seg.index;
        tl.fromTo(sel, {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.28 }}, seg.start);
        tl.to(sel, {{ opacity: 0, y: -10, duration: 0.22 }}, seg.end + 0.06);
      }}
      if (seg.isOutro) {{
        tl.to(['#carouselStage', '#metaBar', '#haloStage', '#topHeader'], {{ opacity: 0, duration: 0.22 }}, seg.start - 0.12);
        tl.fromTo('#outroCard', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.24 }}, seg.start - 0.06);
        tl.to('#sisSlope', {{ strokeDashoffset: 0, duration: 0.42 }}, seg.start + 0.02);
        tl.to('#sisBoulder', {{ opacity: 1, duration: 0.26 }}, seg.start + 0.14);
        tl.to('#sisFigure', {{ opacity: 1, duration: 0.26 }}, seg.start + 0.20);
        tl.fromTo('#outroTerm', {{ opacity: 0, scale: 0.88 }}, {{ opacity: 1, scale: 1.0, duration: 0.30, ease: 'back.out(1.4)' }}, seg.start + 0.08);
        {render_cta_gsap_js("seg.start + 0.12")}
      }}
    }});

    const haloOuter = document.getElementById('haloOuter');
    const haloInner = document.getElementById('haloInner');
    const introAstrolabe = document.getElementById('introAstrolabe');
    const timecodeEl = document.getElementById('timecodeEl');
    const totalSecInt = Math.round(TOTAL);

    function syncGrowthFrame(clamped) {{
      drawVfx(clamped);
      haloOuter.setAttribute('transform', `translate(400,400) rotate(${{(clamped * 8.5).toFixed(2)}})`);
      haloInner.setAttribute('transform', `translate(400,400) rotate(${{(-clamped * 12.0).toFixed(2)}})`);
      introAstrolabe.setAttribute('transform', `translate(400,400) rotate(${{(clamped * 14).toFixed(2)}})`);
      const curSec = Math.min(totalSecInt, Math.floor(clamped));
      timecodeEl.textContent = `00:${{String(curSec).padStart(2, '0')}} / 00:${{String(totalSecInt).padStart(2, '0')}}`;
    }}
    tl.eventCallback('onUpdate', () => syncGrowthFrame(tl.time()));
    window.__timelines = {{ 'growth-film': tl }};
    window.__seek = function(t) {{
      const clamped = Math.max(0, Math.min(t, TOTAL));
      tl.time(clamped);
      syncGrowthFrame(clamped);
    }};
    window.__seek(0);
  </script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(html, encoding="utf-8")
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

    return {"project": str(project_dir), "duration": total_dur, "segments": len(timeline)}


def render_project_mp4(project_dir: Path) -> Path:
    project_dir = project_dir.resolve()
    out_mp4 = project_dir / "film.mp4"
    hf_bin = project_dir / "node_modules/.bin/hyperframes"
    if hf_bin.exists():
        try:
            subprocess.run(
                [str(hf_bin), "render", "--output", str(out_mp4), str(project_dir)],
                cwd=project_dir,
                check=True,
            )
            if out_mp4.is_file() and out_mp4.stat().st_size > 10_000:
                return out_mp4
        except Exception:
            pass
    from playwright_render import render_with_playwright

    return render_with_playwright(project_dir, out_mp4)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Path to philosophy / psychology video JSON spec")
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
