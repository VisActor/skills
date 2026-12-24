#!/usr/bin/env python3
"""General-purpose Print-House 3D Magazine Flipbook Cinema Compiler (`editorial-flipbook`).

Distills authentic print-editorial aesthetics (Monocle / Kinfolk / Brutus) into a 100%
domain-agnostic, zero-HTML-clutter narrated video template:
- Built-in sunlit 96 BPM G-major Café Bossa BGM synthesizer (nylon guitar + airy Rhodes +
  soft brushed shaker; warm & uplifting, never gloomy and never goofy) or custom `--bgm`.
- Automatic `cuePhrase` audio-visual phrase-locking: animations (blueprint wipes, 3D page
  flips, studio-desk card fan) lock mathematically to the exact spoken phrase timestamp!
- Zero raw HTML cards or bubbly 999px pills: archival cotton paper, subtle analog SVG grain,
  sharp 1–3px print corners, crop marks, italic Roman numerals, edge-to-edge full-bleed
  3-column print rack, dark walnut designer desk, and serif documentary subtitles.
- 6 composable `scenes[]` primitives:
  1. `photo-masthead`  — Atmospheric full-bleed photography + Ken Burns + serif pull-quote
  2. `blueprint-morph` — Roman-numeral printed TOC where wireframe proofs wipe into real pages
  3. `flipbook`        — Real 3D `rotateY` physical magazine page-turning book + paper-turn SFX
  4. `fullbleed-wall`  — Edge-to-edge 3-column counter-scrolling print gallery + slash index
  5. `desk-fan`        — Dark studio desk with hairline quote prompt + 3 fanned physical prints
  6. `colophon-outro`  — Museum/press double-rule colophon plate + real `logoImage` + stamp CTA
"""
from __future__ import annotations

import html as html_lib
import json
import math
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

from studio_fonts import build_studio_font_assets  # noqa: E402

EDITORIAL_FLIPBOOK_MECHANISMS = ("editorial-flipbook",)

PALETTES: dict[str, dict[str, str]] = {
    "archival-linen": {
        "paper": "#f3ede2",
        "ink": "#171411",
        "muted": "#675e54",
        "accent": "#a82e24",
        "accent2": "#1e4b3c",
        "rule": "rgba(23, 20, 17, 0.20)",
        "ruleStrong": "rgba(23, 20, 17, 0.86)",
        "cardBg": "#faf6ee",
        "deskBg": "radial-gradient(circle at 50% 42%, #29231e 0%, #191512 68%, #110e0c 100%)",
        "deskAccent": "#e6b89c",
        "deskHighlight": "#f0c99a",
    },
    "gallery-ivory": {
        "paper": "#f7f5f0",
        "ink": "#141414",
        "muted": "#595959",
        "accent": "#1e40af",
        "accent2": "#0f766e",
        "rule": "rgba(20, 20, 20, 0.18)",
        "ruleStrong": "rgba(20, 20, 20, 0.86)",
        "cardBg": "#ffffff",
        "deskBg": "radial-gradient(circle at 50% 42%, #1e2430 0%, #12161f 68%, #0b0e14 100%)",
        "deskAccent": "#93c5fd",
        "deskHighlight": "#bfdbfe",
    },
    "mocha-press": {
        "paper": "#efe7da",
        "ink": "#1c1613",
        "muted": "#6e6054",
        "accent": "#b45309",
        "accent2": "#3f6212",
        "rule": "rgba(28, 22, 19, 0.20)",
        "ruleStrong": "rgba(28, 22, 19, 0.86)",
        "cardBg": "#faf5ec",
        "deskBg": "radial-gradient(circle at 50% 42%, #2b211a 0%, #1b1410 68%, #120d0a 100%)",
        "deskAccent": "#fcd34d",
        "deskHighlight": "#fde68a",
    },
}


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


def _split_subtitle_beats(text: str, v_start: float, v_dur: float) -> list[dict[str, Any]]:
    raw = [p.strip() for p in re.split(r"[。！？!?；;，,、]+", str(text or "")) if p.strip()]
    if not raw:
        return []
    merged: list[str] = []
    for seg in raw:
        if merged and len(merged[-1]) + len(seg) <= 17:
            merged[-1] += "，" + seg
        else:
            merged.append(seg)
    weights = [max(2, len(m)) for m in merged]
    tot = sum(weights)
    beats: list[dict[str, Any]] = []
    cur = v_start
    for m, w in zip(merged, weights):
        d = v_dur * (w / tot)
        beats.append({"start": round(cur, 3), "end": round(cur + d, 3), "text": m})
        cur += d
    return beats


def _phrase_frac(spoken: str, phrase: str, pre: float, vdur: float, dur: float, offset_s: float = -0.18) -> float | None:
    if not spoken or not phrase:
        return None
    idx_c = spoken.find(phrase)
    if idx_c < 0:
        return None
    t_rel = pre + vdur * (idx_c / max(1, len(spoken))) + offset_s
    return round(max(0.03, min(0.92, t_rel / max(0.1, dur))), 4)


def synthesize_sunlit_cafe_bgm(out_wav: Path, duration: float, sr: int = 48000) -> Path:
    """Synthesize a warm, sunny 96 BPM G-major café bossa acoustic guitar + Rhodes groove."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(math.ceil((duration + 1.0) * sr))
    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)

    def midi_hz(m: float) -> float:
        return 440.0 * (2.0 ** ((m - 69.0) / 12.0))

    chords = [
        (43, 38, [55, 59, 62, 66], [67, 71, 74, 71]),  # Gmaj7
        (40, 35, [52, 55, 59, 62], [66, 71, 74, 71]),  # Em9
        (36, 43, [48, 52, 55, 59], [64, 67, 71, 67]),  # Cmaj9
        (38, 45, [50, 54, 57, 62], [66, 69, 71, 69]),  # D6/9
    ]
    beat_sec = 60.0 / 96.0
    bar_sec = beat_sec * 4.0
    n_bars = int(math.ceil((duration + 1.0) / bar_sec))

    def add_nylon_pluck(start_s: float, dur_s: float, midi: float, amp: float, pan: float = 0.0) -> None:
        i0 = int(start_s * sr)
        length = int(min(dur_s + 0.4, duration + 1.0 - start_s) * sr)
        if i0 >= n_samples or length <= 16:
            return
        i1 = min(n_samples, i0 + length)
        lt = np.arange(i1 - i0, dtype=np.float64) / sr
        f = midi_hz(midi)
        env = (1.0 - np.exp(-lt / 0.008)) * np.exp(-lt / (dur_s * 0.48))
        bright = np.exp(-lt / 0.14)
        sig = amp * env * (
            0.66 * np.sin(2.0 * np.pi * f * lt)
            + 0.24 * bright * np.sin(2.0 * np.pi * f * 2.0 * lt)
            + 0.10 * bright * np.sin(2.0 * np.pi * f * 3.0 * lt)
        )
        left[i0:i1] += sig * math.sqrt(0.5 * (1.0 - pan))
        right[i0:i1] += sig * math.sqrt(0.5 * (1.0 + pan))

    def add_bright_rhodes(start_s: float, dur_s: float, midi: float, amp: float, pan: float = 0.0) -> None:
        i0 = int(start_s * sr)
        length = int(min(dur_s + 0.5, duration + 1.0 - start_s) * sr)
        if i0 >= n_samples or length <= 16:
            return
        i1 = min(n_samples, i0 + length)
        lt = np.arange(i1 - i0, dtype=np.float64) / sr
        f = midi_hz(midi)
        env = (1.0 - np.exp(-lt / 0.012)) * np.exp(-lt / (dur_s * 0.55))
        bell = np.exp(-lt / 0.08) * 0.16 * np.sin(2.0 * np.pi * f * 4.0 * lt)
        sig = amp * env * (0.76 * np.sin(2.0 * np.pi * f * lt) + 0.20 * np.sin(2.0 * np.pi * f * 2.0 * lt) + bell)
        left[i0:i1] += sig * math.sqrt(0.5 * (1.0 - pan))
        right[i0:i1] += sig * math.sqrt(0.5 * (1.0 + pan))

    def add_bossa_bass(start_s: float, dur_s: float, midi: float, amp: float) -> None:
        i0 = int(start_s * sr)
        length = int(min(dur_s + 0.25, duration + 1.0 - start_s) * sr)
        if i0 >= n_samples or length <= 16:
            return
        i1 = min(n_samples, i0 + length)
        lt = np.arange(i1 - i0, dtype=np.float64) / sr
        f = midi_hz(midi)
        env = (1.0 - np.exp(-lt / 0.022)) * np.exp(-lt / (dur_s * 0.72))
        sig = amp * env * (0.85 * np.sin(2.0 * np.pi * f * lt) + 0.15 * np.sin(2.0 * np.pi * f * 2.0 * lt))
        left[i0:i1] += sig
        right[i0:i1] += sig

    rng = np.random.default_rng(77)

    def add_shaker(start_s: float, amp: float, pan: float = 0.22) -> None:
        i0 = int(start_s * sr)
        length = int(0.055 * sr)
        if i0 >= n_samples:
            return
        i1 = min(n_samples, i0 + length)
        lt = np.arange(i1 - i0, dtype=np.float64) / sr
        env = (1.0 - np.exp(-lt / 0.004)) * np.exp(-lt / 0.018)
        noise = rng.normal(0.0, 1.0, i1 - i0)
        hp = noise - np.roll(noise, 1)
        sig = amp * env * hp
        left[i0:i1] += sig * math.sqrt(0.5 * (1.0 - pan))
        right[i0:i1] += sig * math.sqrt(0.5 * (1.0 + pan))

    for b in range(n_bars):
        b0 = b * bar_sec
        b_root, b_fifth, chord, mel = chords[b % len(chords)]
        add_bossa_bass(b0 + 0.0 * beat_sec, 1.3 * beat_sec, b_root, 0.20)
        add_bossa_bass(b0 + 1.5 * beat_sec, 0.5 * beat_sec, b_fifth, 0.13)
        add_bossa_bass(b0 + 2.0 * beat_sec, 1.3 * beat_sec, b_fifth, 0.18)
        add_bossa_bass(b0 + 3.5 * beat_sec, 0.5 * beat_sec, b_root, 0.12)

        for hit_beat, hit_amp in [(0.0, 0.115), (1.5, 0.095), (3.0, 0.105)]:
            for ni, nm in enumerate(chord):
                pan = -0.32 + (ni / max(1, len(chord) - 1)) * 0.64
                add_nylon_pluck(b0 + hit_beat * beat_sec + ni * 0.014, 1.15 * beat_sec, nm, hit_amp, pan=pan)

        add_bright_rhodes(b0 + 0.5 * beat_sec, 1.4 * beat_sec, mel[0], 0.068, pan=0.25)
        add_bright_rhodes(b0 + 2.0 * beat_sec, 1.2 * beat_sec, mel[1], 0.062, pan=-0.22)
        add_bright_rhodes(b0 + 2.5 * beat_sec, 1.5 * beat_sec, mel[2], 0.072, pan=0.18)
        if b % 2 == 1:
            add_bright_rhodes(b0 + 3.5 * beat_sec, 1.0 * beat_sec, mel[3], 0.055, pan=-0.15)

        for e in range(8):
            add_shaker(b0 + e * 0.5 * beat_sec, 0.018 if e % 2 == 0 else 0.010, pan=0.22 if e % 2 == 0 else -0.22)

    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    scale = 0.74 / peak
    stereo = np.stack([left * scale, right * scale], axis=1)
    pcm = np.clip(stereo * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def _mix_flipbook_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path | None,
    bgm_vol: float,
    voice_cues: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [_bin("ffmpeg"), "-y"]
    parts: list[str] = []
    labels: list[str] = []
    idx = 0

    if bgm_path and bgm_path.is_file():
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path)]
        fade_out = max(0.0, duration - 1.8)
        parts.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"lowpass=f=7800,volume={bgm_vol:.3f},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out:.3f}:d=1.8[bgm]"
        )
        labels.append("[bgm]")
        idx += 1
    else:
        cmd += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        labels.append("[0:a]")
        idx += 1

    for vc in voice_cues:
        wav = vc.get("wav")
        if wav and Path(wav).is_file():
            cmd += ["-i", str(wav)]
            ms = int(round(vc["voiceStart"] * 1000))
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
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def compile_editorial_flipbook(
    spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = str(spec.get("aspect", "3:4")).strip()
    dw, dh = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    width = int(spec.get("width", dw))
    height = int(spec.get("height", dh))
    fps = int(spec.get("fps", 30))

    raw_scenes = list(spec.get("scenes") or [])
    if not raw_scenes:
        raise ValueError("editorial-flipbook requires a non-empty `scenes` list.")

    # Step 1: Synthesize narration via unified studio_voice (default warm unhurried Yunxi +2%)
    spoken_indices: list[int] = []
    spoken_texts: list[str] = []
    for idx, sc in enumerate(raw_scenes):
        txt = str(sc.get("spoken") or "").strip()
        if txt:
            spoken_indices.append(idx)
            spoken_texts.append(txt)

    voice_map: dict[int, tuple[str, float]] = {}
    if spoken_texts:
        if tts_mode == "none":
            for si, txt in zip(spoken_indices, spoken_texts):
                voice_map[si] = ("", max(2.4, round(len(txt) * 0.165, 2)))
        else:
            import studio_voice  # noqa: E402

            gender = str(spec.get("voiceGender", "male")).strip().lower()
            if gender not in ("male", "female"):
                gender = "male"
            default_rate = "+2%" if gender == "male" else "+4%"
            rate = str(spec.get("voiceRate", default_rate))
            vdir = out_dir / "assets/voice"
            vdir.mkdir(parents=True, exist_ok=True)
            wav_paths = studio_voice.synthesize_studio_edge(
                spoken_texts, vdir, voice_gender=gender, rate=rate
            )
            for si, wp in zip(spoken_indices, wav_paths):
                voice_map[si] = (str(wp), round(_probe_dur(Path(wp)), 3))

    # Step 2: Phrase-locked timeline + tactile paper-turn SFX
    sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_paper = sfx_dir / "scrapbook-paper-turn.wav"
    sfx_click = sfx_dir / "scrapbook-click.wav"
    sfx_ding = sfx_dir / "sfx-ding.wav"

    scenes_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    sfx_cues: list[tuple[float, Path, float]] = []

    cursor_t = 0.0
    for idx, sc in enumerate(raw_scenes):
        stype = str(sc.get("type") or "photo-masthead").strip()
        pre_pad = float(sc.get("prePad", 0.22 if idx == 0 else 0.30))
        post_pad = float(sc.get("postPad", 0.90 if stype == "colophon-outro" else 0.38))
        default_min = {
            "photo-masthead": 6.2,
            "blueprint-morph": 8.0,
            "flipbook": 8.6,
            "fullbleed-wall": 7.4,
            "desk-fan": 7.4,
            "colophon-outro": 5.6,
        }.get(stype, 6.0)
        min_dur = float(sc.get("minDuration", default_min))

        wav_path, vdur = voice_map.get(idx, ("", 0.0))
        dur = max(min_dur, round(pre_pad + vdur + post_pad, 3)) if vdur > 0 else max(min_dur, float(sc.get("duration", default_min)))
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)

        spoken_str = str(sc.get("spoken") or "")
        if vdur > 0:
            v_start = round(start_t + pre_pad, 3)
            voice_cues.append({"sceneIdx": idx, "voiceStart": v_start, "voiceDur": vdur, "wav": wav_path})
            sub_beats.extend(_split_subtitle_beats(spoken_str, v_start, vdur))

        cues: dict[str, Any] = {}
        if stype == "blueprint-morph":
            rows = list(sc.get("rows") or [])
            wipes = []
            for ri, row in enumerate(rows):
                pf = _phrase_frac(spoken_str, str(row.get("cuePhrase") or ""), pre_pad, vdur, dur, -0.15)
                if pf is None:
                    pf = round(0.42 + ri * (0.44 / max(1, len(rows))), 4)
                wipes.append(pf)
                sfx_cues.append((start_t + dur * pf, sfx_paper, 0.34))
            cues["wipes"] = wipes
        elif stype == "flipbook":
            pages = list(sc.get("pages") or [])
            flips = []
            for pi in range(1, len(pages)):
                pf = _phrase_frac(spoken_str, str(pages[pi].get("cuePhrase") or ""), pre_pad, vdur, dur, -0.22)
                if pf is None:
                    pf = round(pi / max(2, len(pages)), 4)
                flips.append(pf)
                sfx_cues.append((start_t + dur * pf, sfx_paper, 0.48))
            cues["flips"] = flips
        elif stype == "desk-fan":
            f_type = _phrase_frac(spoken_str, str(sc.get("typePhrase") or ""), pre_pad, vdur, dur, -0.15) or 0.24
            f_fan = _phrase_frac(spoken_str, str(sc.get("fanPhrase") or ""), pre_pad, vdur, dur, -0.15) or 0.56
            cues["desk"] = [f_type, max(f_type + 0.14, f_fan)]
            sfx_cues.append((start_t + dur * f_type, sfx_click, 0.32))
            sfx_cues.append((start_t + dur * cues["desk"][1], sfx_paper, 0.42))
        elif stype == "colophon-outro":
            sfx_cues.append((start_t + 0.16, sfx_ding, 0.28))

        entry = dict(sc)
        entry["type"] = stype
        entry["start"] = start_t
        entry["end"] = end_t
        entry["duration"] = round(dur, 3)
        entry["cues"] = cues
        scenes_tl.append(entry)
        cursor_t = end_t

    total_duration = round(cursor_t, 3)

    # Step 3: Audio mixing (default sunlit 96 BPM G-major café bossa!)
    bgm_path: Path | None = None
    bgm_name = "none"
    if bgm_arg == "none":
        bgm_path = None
    elif bgm_arg not in ("auto", "default", "procedural"):
        cand = Path(bgm_arg)
        if not cand.is_absolute():
            cand = (spec_dir / cand).resolve()
        if cand.is_file():
            bgm_path = cand
            bgm_name = cand.name
    else:
        bgm_path = synthesize_sunlit_cafe_bgm(out_dir / "assets/sunlit_cafe_bgm.wav", total_duration)
        bgm_name = bgm_path.name

    bgm_vol = float(spec.get("bgmVolume", 0.25 if voice_cues else 0.42))
    _mix_flipbook_audio(out_dir / "assets/audio.wav", total_duration, bgm_path, bgm_vol, voice_cues, sfx_cues)

    # Step 4: Locked editorial fonts + palette
    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="editorial-serif")
    theme_cfg = spec.get("theme") or {}
    pal_id = str(theme_cfg.get("palette") or spec.get("palette") or "archival-linen").strip().lower()
    pal = dict(PALETTES.get(pal_id, PALETTES["archival-linen"]))
    if theme_cfg.get("accent"):
        pal["accent"] = str(theme_cfg["accent"])

    brand = spec.get("brand") or {}
    payload = {
        "duration": total_duration,
        "width": width,
        "height": height,
        "fps": fps,
        "brand": {
            "name": str(brand.get("name") or spec.get("title") or "Editorial Press"),
            "pressTag": str(brand.get("pressTag") or "EDITORIAL PRESS"),
            "logoImage": str(brand.get("logoImage") or spec.get("logoImage") or "").strip(),
            "tagline": str(brand.get("tagline") or ""),
            "cta": str(brand.get("cta") or ""),
            "footnote": str(brand.get("footnote") or ""),
        },
        "palette": pal,
        "scenes": scenes_tl,
        "subs": sub_beats,
    }

    html_str = _build_flipbook_html(spec, payload, font_css, font_loader_html)
    (out_dir / "index.html").write_text(html_str, encoding="utf-8")

    tl = {
        "mechanism": "editorial-flipbook",
        "width": width,
        "height": height,
        "fps": fps,
        "duration": total_duration,
        "bgmSource": bgm_name,
        "voiceCount": len(voice_cues),
        "sceneCount": len(scenes_tl),
        "scenes": [{"idx": i, "type": s["type"], "start": s["start"], "end": s["end"], "cues": s["cues"]} for i, s in enumerate(scenes_tl)],
    }
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    return tl


def _build_flipbook_html(
    spec: dict[str, Any],
    payload: dict[str, Any],
    font_css: str,
    font_loader_html: str,
) -> str:
    width = payload["width"]
    height = payload["height"]
    fps = payload["fps"]
    duration = payload["duration"]
    pal = payload["palette"]
    title_esc = html_lib.escape(str(spec.get("title") or payload["brand"]["name"]))
    payload_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")

    scale = min(width / 1080.0, height / 1440.0)
    ox = (width - 1080.0 * scale) / 2.0
    oy = (height - 1440.0 * scale) / 2.0

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={width},height={height},initial-scale=1" />
<title>{title_esc}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  :root {{
    --paper: {pal["paper"]};
    --ink: {pal["ink"]};
    --muted: {pal["muted"]};
    --accent: {pal["accent"]};
    --accent2: {pal["accent2"]};
    --rule: {pal["rule"]};
    --rule-strong: {pal["ruleStrong"]};
    --card-bg: {pal["cardBg"]};
  }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: var(--paper);
    font-family: var(--font-sans, "Noto Sans SC", sans-serif);
    color: var(--ink);
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}
  #stage-root {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background: var(--paper);
  }}
  #canvas-1080 {{
    position: absolute; left: {ox:.2f}px; top: {oy:.2f}px; width: 1080px; height: 1440px;
    transform: scale({scale:.6f}); transform-origin: top left; overflow: hidden;
    background: var(--paper);
  }}
  .serif {{ font-family: var(--font-serif, "Noto Serif SC", serif); text-wrap: balance; }}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", monospace); }}

  #paper-ambient {{
    position: absolute; inset: 0; pointer-events: none; z-index: 2;
    background:
      radial-gradient(circle at 18% 12%, rgba(255,253,247,0.75), transparent 52%),
      radial-gradient(circle at 84% 88%, rgba(214,199,176,0.38), transparent 58%);
  }}
  #grain-overlay {{
    position: absolute; inset: 0; pointer-events: none; z-index: 80;
    opacity: 0.042; mix-blend-mode: multiply;
  }}
  #masthead {{
    position: absolute; left: 56px; right: 56px; top: 40px; height: 42px; z-index: 50;
    display: flex; align-items: center; justify-content: space-between;
    border-top: 1.5px solid var(--rule-strong);
    border-bottom: 0.75px solid var(--rule);
  }}
  #scene-host {{ position: absolute; inset: 0; z-index: 20; }}

  /* Sharp Print-Paper 3D Book Stage */
  .mag-stage {{ perspective: 2400px; position: relative; width: 650px; height: 866px; margin: 0 auto; }}
  .mag-page-base {{
    position: absolute; inset: 0; border-radius: 1px 3px 3px 1px; overflow: hidden; background: #ffffff;
    box-shadow:
      -10px 0 22px rgba(23,20,17,0.14), 0 34px 76px rgba(23,20,17,0.22),
      4px 4px 0 0 #ece5d8, 7px 7px 0 0 #dfd6c6, 10px 10px 0 0 #d4c9b5, 16px 20px 36px rgba(23,20,17,0.16);
    border: 0.75px solid rgba(23,20,17,0.16);
  }}
  .mag-spine {{
    position: absolute; left: 0; top: 0; bottom: 0; width: 20px; z-index: 15; pointer-events: none;
    background: linear-gradient(90deg, rgba(0,0,0,0.24) 0%, rgba(255,255,255,0.20) 34%, rgba(0,0,0,0.06) 70%, transparent 100%);
  }}
  .mag-turn-leaf {{
    position: absolute; inset: 0; transform-origin: left center; transform-style: preserve-3d;
    border-radius: 1px 3px 3px 1px; overflow: hidden; background: #ffffff;
    box-shadow: 0 28px 66px rgba(23,20,17,0.28); border: 0.75px solid rgba(23,20,17,0.15);
  }}
  .mag-turn-shade {{ position: absolute; inset: 0; pointer-events: none; z-index: 12; }}

  .crop-box {{ position: relative; }}
  .crop-box::before, .crop-box::after {{
    content: ""; position: absolute; width: 10px; height: 10px; pointer-events: none;
    border-color: rgba(23,20,17,0.42); border-style: solid;
  }}
  .crop-box::before {{ left: -6px; top: -6px; border-width: 1px 0 0 1px; }}
  .crop-box::after  {{ right: -6px; bottom: -6px; border-width: 0 1px 1px 0; }}

  #sub-wrap {{
    position: absolute; left: 56px; right: 56px; bottom: 52px; z-index: 90;
    display: flex; justify-content: center; pointer-events: none;
  }}
  #sub-line {{
    display: none; max-width: 940px; padding: 8px 24px;
    background: rgba(20, 17, 15, 0.78);
    border-left: 3px solid var(--accent);
    color: #faf6ee;
    font-family: var(--font-serif, "Noto Serif SC", serif);
    font-size: 31px; font-weight: 700; line-height: 1.42;
    letter-spacing: 0.04em; text-align: center;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.22);
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <div id="paper-ambient"></div>
  <svg id="grain-overlay" width="1080" height="1440">
    <filter id="f-grain">
      <feTurbulence type="fractalNoise" baseFrequency="0.82" numOctaves="3" stitchTiles="stitch"/>
      <feColorMatrix type="saturate" values="0"/>
    </filter>
    <rect width="1080" height="1440" filter="url(#f-grain)" />
  </svg>

  <div id="masthead">
    <div id="mh-left" style="display:flex;align-items:center;gap:9px;"></div>
    <div id="mh-issue" class="mono" style="font-size:14px;font-weight:700;color:var(--accent);letter-spacing:0.14em;"></div>
  </div>

  <div id="scene-host"></div>
  <div id="sub-wrap"><div id="sub-line"></div></div>
</div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="none"></audio>

<script>
const D = {payload_json};
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const easeOut = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const easeInOut = (x) => {{ const t = clamp(x, 0, 1); return t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2; }};
const easeOutBack = (x) => {{ const t = clamp(x, 0, 1), c1 = 1.32, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); }};
const esc = (s) => String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function hlSpan(text, hl, color) {{
  const raw = String(text || "");
  if (!hl || !raw.includes(hl)) return esc(raw).replace(/\\n/g, "<br/>");
  return raw.split(hl).map((p) => esc(p).replace(/\\n/g, "<br/>")).join(`<span style="color:${{color}};">${{esc(hl)}}</span>`);
}}

const WIREFRAMES = {{
  "portrait-side": `<rect x="46" y="18" width="68" height="172" fill="#9fb2a7"/><rect x="10" y="34" width="28" height="58" fill="#d0dad3"/><rect x="10" y="108" width="28" height="58" fill="#d0dad3"/><rect x="122" y="34" width="28" height="58" fill="#d0dad3"/><rect x="122" y="108" width="28" height="58" fill="#d0dad3"/><line x1="14" y1="201" x2="146" y2="201" stroke="#6c7d73" stroke-width="3"/>`,
  "hero-route": `<rect x="12" y="16" width="136" height="92" fill="#9fb2a7"/><circle cx="38" cy="144" r="18" fill="#d0dad3"/><circle cx="80" cy="144" r="18" fill="#d0dad3"/><circle cx="122" cy="144" r="18" fill="#d0dad3"/><path d="M36 186 L86 174 L126 198" stroke="#1e4b3c" stroke-width="3.5" fill="none"/><circle cx="36" cy="186" r="4.5" fill="#1e4b3c"/><circle cx="86" cy="174" r="4.5" fill="#1e4b3c"/><circle cx="126" cy="198" r="4.5" fill="#1e4b3c"/>`,
  "press-columns": `<rect x="12" y="16" width="96" height="12" fill="#1e4b3c"/><rect x="12" y="36" width="136" height="76" fill="#9fb2a7"/><line x1="12" y1="128" x2="148" y2="128" stroke="#85978d" stroke-width="4"/><line x1="12" y1="142" x2="120" y2="142" stroke="#b9c6be" stroke-width="4"/><rect x="12" y="160" width="62" height="44" fill="#d0dad3"/><rect x="86" y="160" width="62" height="44" fill="#d0dad3"/>`,
}};
const ROMANS = ["I", "II", "III", "IV"];

$("mh-left").innerHTML = `${{D.brand.logoImage ? `<img src="${{esc(D.brand.logoImage)}}" style="width:22px;height:22px;border-radius:3px;object-fit:contain;" />` : ""}}<span id="mh-brand" class="serif" style="font-size:18px;font-weight:900;letter-spacing:0.06em;">${{esc(D.brand.name)}}</span>`;

const allImgs = [];
if (D.brand.logoImage) allImgs.push(D.brand.logoImage);
for (const sc of D.scenes) {{
  if (sc.image) allImgs.push(sc.image);
  if (sc.rows) for (const r of sc.rows) if (r.image) allImgs.push(r.image);
  if (sc.pages) for (const pg of sc.pages) if (pg.image) allImgs.push(pg.image);
  if (sc.columns) for (const col of sc.columns) if (Array.isArray(col)) allImgs.push(...col);
  if (sc.cards) for (const c of sc.cards) if (typeof c === "string") allImgs.push(c); else if (c && c.image) allImgs.push(c.image);
}}
window.__mediaReady = Promise.all(Array.from(new Set(allImgs.filter(Boolean))).map((u) => new Promise((res) => {{
  const im = new Image();
  im.onload = () => (im.decode ? im.decode().catch(() => {{}}).finally(res) : res());
  im.onerror = () => res();
  im.src = u;
}})));

const host = $("scene-host");
const mh = $("masthead");
const mhIssue = $("mh-issue");
const subEl = $("sub-line");

function setMastheadDark(isDark) {{
  const b = $("mh-brand");
  mh.style.borderTopColor = isDark ? "rgba(250,246,238,0.82)" : D.palette.ruleStrong;
  mh.style.borderBottomColor = isDark ? "rgba(250,246,238,0.22)" : D.palette.rule;
  if (b) b.style.color = isDark ? "#faf6ee" : D.palette.ink;
  mhIssue.style.color = isDark ? D.palette.deskAccent : D.palette.accent;
}}

let mountedIdx = -1;
let lastTopSrc = "", lastUnderSrc = "";

function mountScene(sc, idx) {{
  mountedIdx = idx;
  lastTopSrc = ""; lastUnderSrc = "";
  mhIssue.textContent = sc.stepLabel || `SECTION 0${{idx + 1}}`;

  if (sc.type === "photo-masthead") {{
    setMastheadDark(true);
    const hasImg = Boolean(sc.image);
    host.innerHTML = `
      <div style="position:absolute;inset:0;overflow:hidden;background:#13100e;">
        ${{hasImg ? `<img id="pm-bg" src="${{esc(sc.image)}}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transform-origin:center center;filter:brightness(0.58) contrast(1.08) sepia(0.14);" />` : `<div id="pm-bg" style="position:absolute;inset:0;background:${{D.palette.deskBg}};"></div>`}}
        <div style="position:absolute;inset:0;background:linear-gradient(180deg, rgba(16,13,10,0.74) 0%, rgba(16,13,10,0.20) 38%, rgba(16,13,10,0.58) 70%, rgba(14,11,9,0.94) 100%);"></div>
        <div style="position:absolute;left:56px;right:56px;top:156px;">
          ${{sc.kicker ? `<div class="mono" style="font-size:17px;font-weight:700;color:${{D.palette.deskAccent}};letter-spacing:0.20em;margin-bottom:20px;">${{esc(sc.kicker)}}</div>` : ""}}
          <div class="serif" style="font-size:78px;font-weight:900;line-height:1.20;color:#faf6ee;text-shadow:0 12px 44px rgba(0,0,0,0.55);">${{hlSpan(sc.title || "", sc.highlight || "", D.palette.deskHighlight)}}</div>
          <div style="margin-top:26px;width:72px;height:2.5px;background:${{D.palette.accent}};"></div>
        </div>
        ${{sc.quote ? `<div id="pm-quote" style="position:absolute;left:56px;right:56px;bottom:188px;border-top:1px solid rgba(250,246,238,0.34);padding-top:24px;opacity:0;">
          <div style="display:flex;align-items:flex-start;gap:18px;">
            <span class="serif" style="font-size:82px;line-height:0.72;color:#d96b52;font-weight:900;">“</span>
            <div>
              <div class="serif" style="font-size:34px;font-weight:700;color:#faf6ee;line-height:1.42;">${{esc(sc.quote).replace(/\\n/g, "<br/>")}}</div>
              ${{sc.quoteMeta ? `<div class="mono" style="margin-top:12px;font-size:16px;color:rgba(250,246,238,0.68);letter-spacing:0.12em;">${{esc(sc.quoteMeta)}}</div>` : ""}}
            </div>
          </div>
        </div>` : ""}}
      </div>`;

  }} else if (sc.type === "blueprint-morph") {{
    setMastheadDark(false);
    const rows = sc.rows || [];
    const keys = ["portrait-side", "hero-route", "press-columns"];
    host.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:112px;bottom:148px;display:flex;flex-direction:column;">
        <div style="padding-bottom:22px;border-bottom:2px solid var(--rule-strong);">
          ${{sc.kicker ? `<div class="mono" style="font-size:15px;font-weight:700;color:var(--accent2);letter-spacing:0.18em;margin-bottom:8px;">${{esc(sc.kicker)}}</div>` : ""}}
          <div class="serif" style="font-size:60px;font-weight:900;line-height:1.16;color:var(--ink);">${{hlSpan(sc.title || "", sc.highlight || "", D.palette.accent)}}</div>
          ${{sc.subtitle ? `<div style="margin-top:8px;font-size:22px;color:var(--muted);">${{esc(sc.subtitle)}}</div>` : ""}}
        </div>
        <div style="flex:1;display:flex;flex-direction:column;">
          ${{rows.map((r, ci) => {{
            const wf = WIREFRAMES[r.layoutType] || WIREFRAMES[keys[ci % keys.length]];
            return `<div style="flex:1;display:flex;align-items:center;gap:32px;padding:18px 4px;border-bottom:1px solid var(--rule);">
              <div class="serif" style="width:64px;font-size:46px;font-style:italic;font-weight:700;color:var(--accent);text-align:center;flex-shrink:0;">${{esc(r.roman || ROMANS[ci] || String(ci + 1))}}</div>
              <div style="flex:1;">
                <div style="display:flex;align-items:baseline;gap:14px;">
                  <span class="serif" style="font-size:36px;font-weight:900;color:var(--ink);">${{esc(r.kind)}}</span>
                  ${{r.rule ? `<span style="font-size:22px;font-weight:700;color:var(--accent2);">— ${{esc(r.rule)}}</span>` : ""}}
                </div>
                <div style="margin-top:10px;font-size:21px;color:var(--muted);line-height:1.48;">${{esc(r.desc)}}</div>
              </div>
              <div class="crop-box" style="width:186px;height:248px;flex-shrink:0;background:#fbf9f4;border:1px solid rgba(23,20,17,0.22);box-shadow:0 14px 32px rgba(23,20,17,0.12);">
                <div style="position:relative;width:100%;height:100%;overflow:hidden;">
                  <svg viewBox="0 0 160 214" style="position:absolute;inset:0;width:100%;height:100%;">${{wf}}</svg>
                  <div id="bp-real-${{ci}}" style="position:absolute;inset:0;clip-path:inset(100% 0 0 0);background:#fff;display:flex;align-items:center;justify-content:center;">
                    ${{r.image ? `<img src="${{esc(r.image)}}" style="width:100%;height:100%;object-fit:cover;display:block;" />` : `<div style="padding:14px;text-align:center;color:var(--ink);font-weight:800;font-size:18px;">${{esc(r.kind)}}</div>`}}
                  </div>
                  <div id="bp-bar-${{ci}}" style="position:absolute;left:0;right:0;height:2px;background:var(--accent);bottom:0;opacity:0;"></div>
                </div>
              </div>
            </div>`;
          }}).join("")}}
        </div>
      </div>`;

  }} else if (sc.type === "flipbook") {{
    setMastheadDark(false);
    const pages = sc.pages || [{{ image: "", tag: "NO. 01", cap: "" }}];
    const p0 = pages[0] || {{}};
    const p1 = pages[Math.min(1, pages.length - 1)] || p0;
    host.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:104px;bottom:142px;display:flex;flex-direction:column;">
        <div style="display:flex;align-items:flex-end;justify-content:space-between;padding-bottom:14px;border-bottom:1px solid var(--rule);margin-bottom:26px;">
          <div>
            <div id="fb-tag" class="mono" style="font-size:15px;font-weight:700;color:var(--accent);letter-spacing:0.16em;margin-bottom:6px;">${{esc(p0.tag || "NO. 01")}}</div>
            <div class="serif" style="font-size:48px;font-weight:900;line-height:1.14;color:var(--ink);">${{hlSpan(sc.title || "", sc.highlight || "", D.palette.accent)}}</div>
          </div>
          <div id="fb-pg" class="serif" style="font-size:38px;font-style:italic;font-weight:700;color:rgba(23,20,17,0.34);line-height:1;">01 / 0${{pages.length}}</div>
        </div>
        <div style="flex:1;display:flex;align-items:center;justify-content:center;">
          <div class="mag-stage">
            <div class="mag-page-base">
              ${{p1.image ? `<img id="fb-under" src="${{esc(p1.image)}}" style="width:100%;height:100%;object-fit:cover;display:block;" />` : `<div id="fb-under-fb" style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;background:#faf6ee;font-size:32px;font-weight:900;color:var(--ink);">${{esc(p1.cap || "PAGE 02")}}</div>`}}
              <div class="mag-spine"></div>
            </div>
            <div id="fb-leaf" class="mag-turn-leaf">
              ${{p0.image ? `<img id="fb-top" src="${{esc(p0.image)}}" style="width:100%;height:100%;object-fit:cover;display:block;" />` : `<div id="fb-top-fb" style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;background:#ffffff;font-size:32px;font-weight:900;color:var(--ink);">${{esc(p0.cap || "PAGE 01")}}</div>`}}
              <div class="mag-spine"></div>
              <div id="fb-shade" class="mag-turn-shade"></div>
            </div>
          </div>
        </div>
        <div style="margin-top:20px;display:flex;align-items:center;justify-content:center;gap:14px;">
          <span style="width:32px;height:1px;background:var(--rule-strong);"></span>
          <span id="fb-cap" class="serif" style="font-size:21px;font-weight:700;color:var(--muted);letter-spacing:0.03em;">${{esc(p0.cap || "")}}</span>
          <span style="width:32px;height:1px;background:var(--rule-strong);"></span>
        </div>
      </div>`;

  }} else if (sc.type === "fullbleed-wall") {{
    setMastheadDark(false);
    const cols = sc.columns || [[], [], []];
    const genres = sc.genres || [];
    host.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:106px;z-index:30;">
        <div class="serif" style="font-size:50px;font-weight:900;line-height:1.15;color:var(--ink);">${{hlSpan(sc.title || "", sc.highlight || "", D.palette.accent)}}</div>
        ${{genres.length ? `<div class="mono" style="margin-top:10px;padding-top:10px;border-top:1px solid var(--rule);font-size:17px;font-weight:700;color:var(--muted);letter-spacing:0.12em;">${{genres.map(esc).join("  /  ")}}</div>` : ""}}
      </div>
      <div style="position:absolute;left:0;right:0;top:248px;bottom:0;overflow:hidden;">
        <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;padding:0 24px;height:100%;">
          ${{[0, 1, 2].map((ci) => `
            <div id="wall-col-${{ci}}" style="display:flex;flex-direction:column;gap:20px;will-change:transform;">
              ${{(cols[ci] || []).map((src, si) => `<div style="width:100%;aspect-ratio:3/4;border-radius:2px;overflow:hidden;background:#fff;box-shadow:0 16px 36px rgba(23,20,17,0.18);border:0.75px solid rgba(23,20,17,0.12);flex-shrink:0;display:flex;align-items:center;justify-content:center;">${{src ? `<img src="${{esc(src)}}" style="width:100%;height:100%;object-fit:cover;display:block;" />` : `<span class="serif" style="color:var(--muted);font-size:20px;font-weight:700;">ISSUE 0${{si+1}}</span>`}}</div>`).join("")}}
            </div>`).join("")}}
        </div>
        <div style="position:absolute;left:0;right:0;top:0;height:88px;background:linear-gradient(180deg,var(--paper) 0%,rgba(243,237,226,0) 100%);pointer-events:none;"></div>
        <div style="position:absolute;left:0;right:0;bottom:0;height:190px;background:linear-gradient(0deg,var(--paper) 18%,rgba(243,237,226,0) 100%);pointer-events:none;"></div>
      </div>`;

  }} else if (sc.type === "desk-fan") {{
    setMastheadDark(true);
    const cards = sc.cards || [];
    const cSrc = (i) => {{ const it = cards[i]; return typeof it === "string" ? it : (it && it.image) || ""; }};
    const cLbl = (i) => {{ const it = cards[i]; return typeof it === "object" && it ? (it.label || `PRINT 0${{i+1}}`) : `PRINT 0${{i+1}}`; }};
    const specs = sc.specs || ["01 版面自动定调", "02 锁定出版级字库", "03 网页修改 + 高清导出"];
    host.innerHTML = `
      <div style="position:absolute;inset:0;background:${{D.palette.deskBg}};">
        <div style="position:absolute;left:56px;right:56px;top:114px;">
          ${{sc.kicker ? `<div class="mono" style="font-size:15px;font-weight:700;color:${{D.palette.deskAccent}};letter-spacing:0.18em;margin-bottom:8px;">${{esc(sc.kicker)}}</div>` : ""}}
          <div class="serif" style="font-size:52px;font-weight:900;line-height:1.16;color:#faf6ee;">${{hlSpan(sc.title || "", sc.highlight || "", D.palette.deskHighlight)}}</div>
          <div style="margin-top:26px;padding:18px 22px;background:rgba(250,246,238,0.06);border-top:1px solid rgba(250,246,238,0.32);border-bottom:1px solid rgba(250,246,238,0.18);">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
              <span class="mono" style="font-size:15px;font-weight:700;color:${{D.palette.deskAccent}};letter-spacing:0.10em;">${{esc(sc.skillLabel || "EDITORIAL WORKSPACE")}}</span>
              <span class="mono" style="font-size:14px;color:rgba(250,246,238,0.52);letter-spacing:0.10em;">${{esc(sc.metaLabel || "HTML + 3:4 PRINT EXPORT")}}</span>
            </div>
            <div class="serif" style="font-size:27px;font-weight:700;color:#faf6ee;line-height:1.42;min-height:40px;">
              “<span id="dk-typed"></span>”<span style="display:inline-block;width:2px;height:24px;background:${{D.palette.deskAccent}};vertical-align:-4px;margin-left:4px;"></span>
            </div>
          </div>
          <div id="dk-specs" class="mono" style="margin-top:14px;display:flex;justify-content:space-between;font-size:16px;color:rgba(250,246,238,0.72);letter-spacing:0.06em;opacity:0;">
            ${{specs.map((sp) => `<span>${{esc(sp)}}</span>`).join("")}}
          </div>
        </div>
        <div style="position:absolute;left:0;right:0;top:510px;bottom:145px;display:flex;align-items:center;justify-content:center;">
          ${{[0, 2, 1].map((ci) => {{
            const isHero = ci === 1;
            const w = isHero ? 460 : 410, h = isHero ? 612 : 546;
            const src = cSrc(ci);
            return `<div id="dk-c${{ci}}" style="position:absolute;width:${{w}}px;height:${{h}}px;border-radius:2px;overflow:hidden;background:#faf6ee;box-shadow:0 ${{isHero ? '44px 96px rgba(0,0,0,0.72)' : '34px 72px rgba(0,0,0,0.58)'}};z-index:${{isHero ? 20 : 10}};opacity:0;display:flex;align-items:center;justify-content:center;">${{src ? `<img src="${{esc(src)}}" style="width:100%;height:100%;object-fit:cover;" />` : `<span class="serif" style="font-size:26px;font-weight:900;color:#171411;">${{esc(cLbl(ci))}}</span>`}}</div>`;
          }}).join("")}}
        </div>
      </div>`;

  }} else if (sc.type === "colophon-outro") {{
    setMastheadDark(false);
    const brandTitle = sc.brandTitle || D.brand.name;
    const slogan = sc.slogan || D.brand.tagline;
    const cta = sc.cta || D.brand.cta;
    const foot = sc.footnote || D.brand.footnote;
    host.innerHTML = `
      <div id="po-wrap" style="position:absolute;left:64px;right:64px;top:156px;bottom:170px;display:flex;align-items:center;justify-content:center;">
        <div style="width:100%;padding:68px 54px;background:var(--card-bg);border:1.5px solid var(--ink);outline:1px solid var(--rule);outline-offset:10px;text-align:center;box-shadow:0 32px 80px rgba(23,20,17,0.12);display:flex;flex-direction:column;align-items:center;">
          <div class="mono" style="font-size:15px;font-weight:700;color:var(--accent);letter-spacing:0.24em;margin-bottom:30px;">${{esc(sc.pressTag || D.brand.pressTag)}}</div>
          ${{D.brand.logoImage ? `<div style="width:128px;height:128px;border:1px solid var(--rule);background:#ffffff;padding:16px;display:flex;align-items:center;justify-content:center;"><img src="${{esc(D.brand.logoImage)}}" style="width:100%;height:100%;object-fit:contain;" /></div>` : ""}}
          <div class="serif" style="margin-top:${{D.brand.logoImage ? '34px' : '0'}};font-size:66px;font-weight:900;color:var(--ink);line-height:1.15;letter-spacing:0.03em;">${{esc(brandTitle)}}</div>
          ${{slogan ? `<div class="serif" style="margin-top:16px;font-size:27px;font-weight:600;color:var(--muted);line-height:1.45;">${{esc(slogan)}}</div>` : ""}}
          <div style="margin-top:34px;width:100%;height:1px;background:var(--rule);"></div>
          ${{cta ? `<div style="margin-top:34px;padding:18px 42px;border-radius:2px;background:var(--accent);color:#faf6ee;font-size:25px;font-weight:800;letter-spacing:0.06em;box-shadow:0 12px 28px rgba(168,46,36,0.28);">${{esc(cta)}}</div>` : ""}}
          ${{foot ? `<div class="mono" style="margin-top:22px;font-size:17px;color:var(--muted);letter-spacing:0.08em;">${{esc(foot)}}</div>` : ""}}
        </div>
      </div>`;
  }}
}}

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);

  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{ activeSub = sb.text; break; }}
  }}
  if (activeSub) {{ subEl.style.display = "block"; subEl.textContent = activeSub; }}
  else {{ subEl.style.display = "none"; }}

  let scIdx = D.scenes.length - 1;
  for (let i = 0; i < D.scenes.length; i++) {{
    if (t >= D.scenes[i].start && t < D.scenes[i].end) {{ scIdx = i; break; }}
  }}
  const sc = D.scenes[scIdx];
  if (mountedIdx !== scIdx) mountScene(sc, scIdx);

  const lt = Math.max(0, t - sc.start);
  const p = clamp(lt / Math.max(0.1, sc.duration), 0, 1);

  if (sc.type === "photo-masthead") {{
    const bg = $("pm-bg");
    if (bg) bg.style.transform = `scale(${{(1.02 + p * 0.08).toFixed(4)}}) translateX(${{(-p * 16).toFixed(1)}}px)`;
    const q = $("pm-quote");
    if (q) {{
      const qp = easeOut(clamp((p - 0.40) / 0.24, 0, 1));
      q.style.opacity = String(qp.toFixed(3));
      q.style.transform = `translateY(${{((1 - qp) * 26).toFixed(1)}}px)`;
    }}

  }} else if (sc.type === "blueprint-morph") {{
    const rows = sc.rows || [];
    const wipes = (sc.cues && sc.cues.wipes) || [];
    rows.forEach((_, ci) => {{
      const startP = wipes[ci] ?? (0.42 + ci * 0.18);
      const wp = easeInOut(clamp((p - startP) / 0.14, 0, 1));
      const realEl = $(`bp-real-${{ci}}`);
      const barEl = $(`bp-bar-${{ci}}`);
      if (realEl) realEl.style.clipPath = `inset(${{((1 - wp) * 100).toFixed(1)}}% 0 0 0)`;
      if (barEl) {{
        barEl.style.opacity = (wp > 0.02 && wp < 0.98) ? "1" : "0";
        barEl.style.bottom = `${{(wp * 100).toFixed(1)}}%`;
      }}
    }});

  }} else if (sc.type === "flipbook") {{
    const pages = sc.pages || [{{ image: "", tag: "NO. 01", cap: "" }}];
    const n = pages.length;
    const flips = (sc.cues && sc.cues.flips) || [];
    const flipDur = 0.095;

    let seg = 0, flipP = 0;
    for (let fi = 0; fi < flips.length; fi++) {{
      const fStart = flips[fi];
      const fEnd = fStart + flipDur;
      if (p >= fEnd) {{ seg = Math.min(n - 1, fi + 1); }}
      else if (p >= fStart) {{ seg = fi; flipP = easeInOut(clamp((p - fStart) / flipDur, 0, 1)); break; }}
      else {{ break; }}
    }}

    const curPage = pages[seg] || {{}};
    const nextPage = pages[Math.min(n - 1, seg + 1)] || curPage;
    const topImg = $("fb-top"), underImg = $("fb-under");
    if (topImg && curPage.image && curPage.image !== lastTopSrc) {{ lastTopSrc = curPage.image; topImg.src = curPage.image; try {{ await topImg.decode(); }} catch (_) {{}} }}
    if (underImg && nextPage.image && nextPage.image !== lastUnderSrc) {{ lastUnderSrc = nextPage.image; underImg.src = nextPage.image; try {{ await underImg.decode(); }} catch (_) {{}} }}
    const topFb = $("fb-top-fb"), underFb = $("fb-under-fb");
    if (topFb) topFb.textContent = curPage.cap || `PAGE 0${{seg+1}}`;
    if (underFb) underFb.textContent = nextPage.cap || `PAGE 0${{Math.min(n, seg+2)}}`;

    const leaf = $("fb-leaf"), shade = $("fb-shade");
    if (leaf) {{
      const deg = -flipP * 112;
      const op = flipP > 0.72 ? clamp((1 - flipP) / 0.28, 0, 1) : 1;
      leaf.style.transform = `rotateY(${{deg.toFixed(2)}}deg)`;
      leaf.style.opacity = String(op.toFixed(3));
    }}
    if (shade) {{
      const dark = Math.sin(flipP * Math.PI) * 0.40;
      shade.style.background = `linear-gradient(90deg, rgba(0,0,0,${{(dark*0.5).toFixed(3)}}) 0%, rgba(255,255,255,${{(dark*0.22).toFixed(3)}}) 45%, rgba(0,0,0,${{dark.toFixed(3)}}) 100%)`;
    }}

    const dIdx = flipP > 0.55 ? Math.min(n - 1, seg + 1) : seg;
    const dp = pages[dIdx] || {{}};
    $("fb-tag").textContent = dp.tag || `NO. 0${{dIdx + 1}}`;
    $("fb-cap").textContent = dp.cap || "";
    $("fb-pg").textContent = `0${{dIdx + 1}} / 0${{n}}`;

  }} else if (sc.type === "fullbleed-wall") {{
    const c0 = $("wall-col-0"), c1 = $("wall-col-1"), c2 = $("wall-col-2");
    if (c0) c0.style.transform = `translateY(${{(-40 - p * 860).toFixed(1)}}px)`;
    if (c1) c1.style.transform = `translateY(${{(-920 + p * 820).toFixed(1)}}px)`;
    if (c2) c2.style.transform = `translateY(${{(-110 - p * 800).toFixed(1)}}px)`;

  }} else if (sc.type === "desk-fan") {{
    const [fType, fFan] = (sc.cues && sc.cues.desk) || [0.24, 0.56];
    const full = String(sc.prompt || "把这份文字与素材，排成一组 3:4 杂志风画报");
    const typed = $("dk-typed");
    if (typed) {{
      const tp = clamp((p - fType * 0.5) / Math.max(0.18, fFan - fType * 0.5), 0, 1);
      typed.textContent = full.slice(0, Math.max(1, Math.floor(tp * full.length)));
    }}
    const sp = $("dk-specs");
    if (sp) sp.style.opacity = String(easeOut(clamp((p - fType) / 0.14, 0, 1)).toFixed(3));
    const fan = easeOutBack(clamp((p - fFan) / 0.24, 0, 1));
    const op = clamp((p - fFan + 0.03) / 0.12, 0, 1);
    const c0 = $("dk-c0"), c1 = $("dk-c1"), c2 = $("dk-c2");
    if (c0) {{ c0.style.opacity = String(op.toFixed(3)); c0.style.transform = `translateX(${{(-245 * fan).toFixed(1)}}px) translateY(${{(22 * fan).toFixed(1)}}px) rotate(${{(-8 * fan).toFixed(2)}}deg)`; }}
    if (c1) {{ c1.style.opacity = String(op.toFixed(3)); c1.style.transform = `translateY(${{((1 - fan) * 38).toFixed(1)}}px) scale(${{(0.93 + 0.07 * fan).toFixed(4)}})`; }}
    if (c2) {{ c2.style.opacity = String(op.toFixed(3)); c2.style.transform = `translateX(${{(245 * fan).toFixed(1)}}px) translateY(${{(22 * fan).toFixed(1)}}px) rotate(${{(8 * fan).toFixed(2)}}deg)`; }}

  }} else if (sc.type === "colophon-outro") {{
    const w = $("po-wrap");
    if (w) {{
      const pop = easeOutBack(clamp(p / 0.28, 0, 1));
      w.style.opacity = String(clamp(p / 0.14, 0, 1).toFixed(3));
      w.style.transform = `scale(${{(0.94 + pop * 0.06).toFixed(4)}})`;
    }}
  }}
}};

window.__seek = (t) => window.__seekAsync(t);
window.__seekAsync(0);

const audioEl = $("master-audio");
let rafId = null;
function tick() {{
  if (!audioEl.paused) {{ window.__seekAsync(audioEl.currentTime); rafId = requestAnimationFrame(tick); }}
}}
document.body.addEventListener("click", () => {{
  if (audioEl.paused) audioEl.play().then(() => {{ rafId = requestAnimationFrame(tick); }}).catch(() => {{}});
  else {{ audioEl.pause(); if (rafId) cancelAnimationFrame(rafId); }}
}});
</script>
</body>
</html>"""
