#!/usr/bin/env python3
"""Master Metronome & Reference-BGM Beat-Grid Analyzer (`beat_grid.py`).

Supports two modes:
1. Real Audio BGM Analysis (`bgm_path` provided):
   Decodes the BGM waveform via ffmpeg, runs frame-synchronous spectral-flux onset
   detection + autocorrelation BPM locking, and snaps every intro shot, module intertitle,
   module drop stage, optional climax rapid-montage, and finale chord to exact BGM beats.
2. Procedural Metronome Grid (`bgm_path=None`):
   Generates a pure mathematical frame-locked beat grid.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100


def _ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if Path(cand).is_file():
            return cand
    return "ffmpeg"


def detect_bgm_tempo_and_onsets(bgm_path: Path, fps: int = 30) -> dict:
    """Decode BGM audio and extract frame-accurate BPM, duration, and strong onset times."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
        subprocess.run(
            [_ffmpeg_bin(), "-y", "-i", str(bgm_path), "-vn", "-ac", "1", "-ar", str(SR), tmp.name],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(tmp.name, "rb") as wf:
            pcm = (
                np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64)
                / 32768.0
            )

    raw_dur = len(pcm) / float(SR)
    hop = SR // fps
    n_frames = len(pcm) // hop
    win = np.hanning(hop)
    frames = pcm[: n_frames * hop].reshape(n_frames, hop) * win
    specs = np.abs(np.fft.rfft(frames, axis=1))
    flux = np.maximum(0.0, np.diff(specs, axis=0, prepend=specs[:1])).sum(axis=1)

    # Autocorrelation over main rhythmic body (15%..82% of track) to find exact frame-per-beat lag
    i0, i1 = int(n_frames * 0.14), int(n_frames * 0.82)
    body = flux[i0:i1] - flux[i0:i1].mean()
    ac = np.correlate(body, body, mode="full")[len(body) - 1 :]
    best_lag = 15  # 120 BPM @ 30fps default
    best_score = -1.0
    for lag in range(10, 25):
        if lag < len(ac) and ac[lag] > best_score:
            best_score = float(ac[lag])
            best_lag = lag

    beat_sec = best_lag / float(fps)
    bpm = round(60.0 / beat_sec, 4)

    thresh = float(np.percentile(flux, 88))
    strong_onsets = []
    for idx in range(2, n_frames - 2):
        if flux[idx] > flux[idx - 1] and flux[idx] > flux[idx + 1] and flux[idx] >= thresh:
            if not strong_onsets or (idx - strong_onsets[-1]["frame"]) >= max(6, best_lag // 2):
                strong_onsets.append(
                    {
                        "frame": int(idx),
                        "time": round(idx / float(fps), 4),
                        "strength": round(float(flux[idx]), 1),
                    }
                )

    return {
        "duration": round(math.floor(raw_dur * fps) / float(fps), 4),
        "bpm": bpm,
        "framesPerBeat": best_lag,
        "beatSec": round(beat_sec, 6),
        "strongOnsets": strong_onsets,
    }


def generate_beat_grid(spec: dict, bgm_path: Path | None = None) -> dict:
    fps = int(spec.get("fps", 30))
    beats_per_bar = int(spec.get("beatsPerBar", 4))

    detected_onsets: list[dict] = []
    bgm_dur_cap: float | None = None
    if bgm_path and bgm_path.is_file():
        ana = detect_bgm_tempo_and_onsets(bgm_path, fps=fps)
        frames_per_beat = int(ana["framesPerBeat"])
        beat_sec = float(ana["beatSec"])
        effective_bpm = float(ana["bpm"])
        detected_onsets = ana["strongOnsets"]
        bgm_dur_cap = float(ana["duration"])
    else:
        raw_bpm = float(spec.get("bpm", 120.0))
        if spec.get("lockToFrames", True):
            frames_per_beat = max(6, int(round((60.0 / raw_bpm) * fps)))
            beat_sec = frames_per_beat / float(fps)
            effective_bpm = round(60.0 / beat_sec, 4)
        else:
            beat_sec = 60.0 / raw_bpm
            frames_per_beat = round(beat_sec * fps, 4)
            effective_bpm = raw_bpm

    bar_sec = beat_sec * beats_per_bar

    def beat_to_time(b: float) -> float:
        return round(b * beat_sec, 6)

    def beat_to_frame(b: float) -> int:
        return int(round(b * beat_sec * fps))

    # Intro beat structure (default: 6 + 6 + 4 = 16 beats = 8.000s @ 120 BPM)
    intro_cfg = spec.get("intro", {})
    s1_beats = float(intro_cfg.get("shot1Beats", 6))
    s2_beats = float(intro_cfg.get("shot2Beats", 6))
    s3_beats = float(intro_cfg.get("bridgeBeats", 4))

    cur_beat = 0.0
    s1_start_b = cur_beat
    cur_beat += s1_beats
    s2_start_b = cur_beat
    cur_beat += s2_beats
    s3_start_b = cur_beat
    cur_beat += s3_beats
    intro_end_b = cur_beat

    modules_spec = spec.get("modules", [])
    module_grids = []
    sfx_cues: list[dict] = []

    # Subtle transition SFX cues (Riser + Hit + Whoosh) to reinforce cuts smoothly
    sfx_cues.append(
        {"type": "whoosh", "pan": "lr", "beat": s2_start_b, "time": beat_to_time(s2_start_b)}
    )
    sfx_cues.append(
        {"type": "whoosh", "pan": "rl", "beat": s3_start_b, "time": beat_to_time(s3_start_b)}
    )
    sfx_cues.append(
        {
            "type": "riser",
            "intensity": "grand",
            "startBeat": s3_start_b,
            "endBeat": intro_end_b,
            "startTime": beat_to_time(s3_start_b),
            "endTime": beat_to_time(intro_end_b),
        }
    )

    root_cycle = [38, 46, 41, 48, 38, 45]

    for idx, mod in enumerate(modules_spec):
        # Default 120 BPM Opus 5.5 cycle: 2 beats (1.0s) Intertitle + 6 beats (3.0s) Stage = 8 beats (4.0s)!
        it_beats = float(mod.get("intertitle", {}).get("beats", 2))
        st_beats = float(mod.get("stage", {}).get("beats", 6))
        it_b0 = cur_beat
        st_b0 = it_b0 + it_beats
        st_b1 = st_b0 + st_beats
        root_note = root_cycle[idx % len(root_cycle)]

        sfx_cues.append(
            {
                "type": "whoosh",
                "pan": "lr" if idx % 2 == 0 else "rl",
                "beat": it_b0,
                "time": beat_to_time(it_b0),
            }
        )
        sfx_cues.append(
            {
                "type": "sub_accent",
                "kind": "whip",
                "beat": it_b0 + it_beats * 0.5,
                "time": beat_to_time(it_b0 + it_beats * 0.5),
            }
        )
        sfx_cues.append(
            {
                "type": "riser",
                "intensity": "short",
                "startBeat": it_b0 + it_beats * 0.5,
                "endBeat": st_b0,
                "startTime": beat_to_time(it_b0 + it_beats * 0.5),
                "endTime": beat_to_time(st_b0),
            }
        )
        sfx_cues.append(
            {
                "type": "hit",
                "intensity": "stage",
                "beat": st_b0,
                "time": beat_to_time(st_b0),
                "note": root_note + 12,
            }
        )
        sfx_cues.append(
            {
                "type": "whoosh",
                "pan": "rl" if idx % 2 == 0 else "lr",
                "beat": st_b0,
                "time": beat_to_time(st_b0),
            }
        )

        # Transition riser at end of stage
        sfx_cues.append(
            {
                "type": "riser",
                "intensity": "short",
                "startBeat": st_b1 - 1.5,
                "endBeat": st_b1,
                "startTime": beat_to_time(st_b1 - 1.5),
                "endTime": beat_to_time(st_b1),
            }
        )

        module_grids.append(
            {
                "index": idx,
                "itStartBeat": it_b0,
                "itEndBeat": st_b0,
                "stStartBeat": st_b0,
                "stEndBeat": st_b1,
                "itStart": beat_to_time(it_b0),
                "itEnd": beat_to_time(st_b0),
                "stStart": beat_to_time(st_b0),
                "stEnd": beat_to_time(st_b1),
            }
        )
        cur_beat = st_b1

    # Optional Climax Rapid-Fire Montage (e.g. 52.0s-53.0s "还有更多？" + 53.0s-55.0s 8x0.25s drum-roll flash cards!)
    montage_cfg = spec.get("rapidMontage")
    montage_grid = None
    if montage_cfg:
        m_it_beats = float(montage_cfg.get("intertitleBeats", 2))
        m_cards = montage_cfg.get("cards", [])
        step_beats = float(montage_cfg.get("cardBeats", 0.5))  # 0.5 beat = 0.25s @ 120 BPM!
        m_it_b0 = cur_beat
        m_cards_b0 = m_it_b0 + m_it_beats
        m_end_b = m_cards_b0 + len(m_cards) * step_beats

        sfx_cues.append(
            {"type": "whoosh", "pan": "lr", "beat": m_it_b0, "time": beat_to_time(m_it_b0)}
        )
        sfx_cues.append(
            {
                "type": "sub_accent",
                "kind": "whip",
                "beat": m_it_b0 + m_it_beats * 0.5,
                "time": beat_to_time(m_it_b0 + m_it_beats * 0.5),
            }
        )
        sfx_cues.append(
            {
                "type": "riser",
                "intensity": "grand",
                "startBeat": m_it_b0,
                "endBeat": m_cards_b0,
                "startTime": beat_to_time(m_it_b0),
                "endTime": beat_to_time(m_cards_b0),
            }
        )
        for ci in range(len(m_cards)):
            cb = m_cards_b0 + ci * step_beats
            sfx_cues.append(
                {"type": "sub_accent", "kind": "pop", "beat": cb, "time": beat_to_time(cb)}
            )

        montage_grid = {
            "itStartBeat": m_it_b0,
            "itEndBeat": m_cards_b0,
            "cardsStartBeat": m_cards_b0,
            "endBeat": m_end_b,
            "cardBeats": step_beats,
            "itStart": beat_to_time(m_it_b0),
            "itEnd": beat_to_time(m_cards_b0),
            "cardsStart": beat_to_time(m_cards_b0),
            "end": beat_to_time(m_end_b),
        }
        cur_beat = m_end_b

    # Act III — Outro (55.0s -> 57.5s [5 beats] Summary + 57.5s -> 61.0s [7 beats] Hero Lockup @ 120 BPM!)
    outro_cfg = spec.get("outro", {})
    out1_beats = float(outro_cfg.get("summaryBeats", 5))
    out2_beats = float(outro_cfg.get("heroBeats", 7))
    outro_start_b = cur_beat
    outro_mid_b = outro_start_b + out1_beats
    total_beats = outro_mid_b + out2_beats

    if bgm_dur_cap is not None:
        max_beats = round(bgm_dur_cap / beat_sec, 4)
        if total_beats > max_beats:
            total_beats = max_beats

    sfx_cues.append(
        {
            "type": "hit",
            "intensity": "warm_grand",
            "beat": outro_start_b,
            "time": beat_to_time(outro_start_b),
            "note": 38,
        }
    )
    sfx_cues.append(
        {"type": "whoosh", "pan": "lr", "beat": outro_start_b, "time": beat_to_time(outro_start_b)}
    )
    sfx_cues.append(
        {
            "type": "riser",
            "intensity": "shimmer",
            "startBeat": max(outro_start_b, outro_mid_b - 2),
            "endBeat": outro_mid_b,
            "startTime": beat_to_time(max(outro_start_b, outro_mid_b - 2)),
            "endTime": beat_to_time(outro_mid_b),
        }
    )
    sfx_cues.append(
        {"type": "whoosh", "pan": "rl", "beat": outro_mid_b, "time": beat_to_time(outro_mid_b)}
    )

    int_total_beats = int(round(total_beats))
    beats_table = [
        {
            "beat": b,
            "bar": b // beats_per_bar + 1,
            "beatInBar": (b % beats_per_bar) + 1,
            "isDownbeat": (b % beats_per_bar) == 0,
            "frame": beat_to_frame(b),
            "time": beat_to_time(b),
        }
        for b in range(int_total_beats + 1)
    ]

    total_bars = math.ceil(int_total_beats / beats_per_bar)
    bars_table = [
        {
            "bar": bar_i + 1,
            "startBeat": bar_i * beats_per_bar,
            "endBeat": min(int_total_beats, (bar_i + 1) * beats_per_bar),
            "startFrame": beat_to_frame(bar_i * beats_per_bar),
            "startTime": beat_to_time(bar_i * beats_per_bar),
            "endTime": beat_to_time(min(int_total_beats, (bar_i + 1) * beats_per_bar)),
        }
        for bar_i in range(total_bars)
    ]

    typewriter_ticks: list[float] = []
    for span_b0, span_b1 in [
        (s1_start_b + 0.5, s2_start_b - 0.5),
        (s2_start_b + 0.5, s3_start_b - 0.5),
    ]:
        tb = span_b0
        step_k = 0
        while tb < span_b1:
            typewriter_ticks.append(beat_to_time(tb))
            tb += 0.25 if (step_k % 4 != 3) else 0.5
            step_k += 1

    return {
        "bgmSource": str(bgm_path.name) if bgm_path else "procedural",
        "fps": fps,
        "bpm": effective_bpm,
        "beatsPerBar": beats_per_bar,
        "framesPerBeat": frames_per_beat,
        "beatSec": round(beat_sec, 6),
        "barSec": round(bar_sec, 6),
        "totalBeats": int_total_beats,
        "totalBars": total_bars,
        "totalFrames": beat_to_frame(total_beats),
        "duration": beat_to_time(total_beats),
        "sections": {
            "s1StartBeat": s1_start_b,
            "s1EndBeat": s2_start_b,
            "s2EndBeat": s3_start_b,
            "introEndBeat": intro_end_b,
            "s1End": beat_to_time(s2_start_b),
            "s2End": beat_to_time(s3_start_b),
            "introEnd": beat_to_time(intro_end_b),
            "modules": module_grids,
            "rapidMontage": montage_grid,
            "outroStartBeat": outro_start_b,
            "outroMidBeat": outro_mid_b,
            "outroStart": beat_to_time(outro_start_b),
            "outroMid": beat_to_time(outro_mid_b),
        },
        "typewriterTicks": typewriter_ticks,
        "sfxCues": sfx_cues,
        "detectedOnsets": detected_onsets[:60],
        "bars": bars_table,
        "beats": beats_table,
    }


def synthesize_click_track(grid: dict, out_wav: Path) -> Path:
    dur = float(grid["duration"])
    n_samples = max(1, int(round(dur * SR)))
    buf = np.zeros(n_samples, dtype=np.float64)

    t_click = np.arange(int(0.045 * SR), dtype=np.float64) / SR
    hi_click = np.sin(2.0 * np.pi * 1760.0 * t_click) * np.exp(-t_click * 110.0) * 0.45
    lo_click = np.sin(2.0 * np.pi * 880.0 * t_click) * np.exp(-t_click * 130.0) * 0.28

    for b in grid["beats"]:
        if b["time"] >= dur:
            continue
        i0 = int(round(b["time"] * SR))
        sample = hi_click if b["isDownbeat"] else lo_click
        ln = min(len(sample), n_samples - i0)
        if ln > 0:
            buf[i0 : i0 + ln] += sample[:ln]

    interleaved = np.empty(n_samples * 2, dtype=np.int16)
    clipped = np.clip(buf * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[0::2] = clipped
    interleaved[1::2] = clipped

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())
    return out_wav


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze reference BGM or generate frame-locked beat_grid.json."
    )
    parser.add_argument("--spec", required=True, help="Input promo JSON spec.")
    parser.add_argument(
        "--bgm", default="", help="Optional reference BGM audio path to lock beats & drops against."
    )
    parser.add_argument("--out", required=True, help="Output beat_grid.json path.")
    parser.add_argument(
        "--click-track", default="", help="Optional output metronome click-track WAV path."
    )
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    bgm_p = Path(args.bgm).resolve() if args.bgm else None
    grid = generate_beat_grid(spec, bgm_path=bgm_p)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(grid, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Generated beat_grid -> {out_path} (source={grid['bgmSource']}, bpm={grid['bpm']}, duration={grid['duration']}s)"
    )

    if args.click_track:
        synthesize_click_track(grid, Path(args.click_track).resolve())


if __name__ == "__main__":
    main()
