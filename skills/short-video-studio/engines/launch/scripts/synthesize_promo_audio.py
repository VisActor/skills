#!/usr/bin/env python3
"""Beat-Grid-Locked Promo Soundtrack & Riser-Hit-Whoosh Transition Engine.

Consumes the master `grid` produced by `beat_grid.py` so every musical bar,
arpeggio note, filter envelope, typewriter tick, Riser sweep, Impact Hit, and
cross-cut Stereo Whoosh is sample-accurate to the video frame timeline.
"""

from __future__ import annotations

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


def _midi_to_hz(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def _svf_filter(
    sig: np.ndarray, cutoff_hz: np.ndarray | float, q: float = 1.4, mode: str = "lp"
) -> np.ndarray:
    """Time-varying Chamberlin State-Variable Filter (lowpass / bandpass / highpass)."""
    n = len(sig)
    out = np.zeros(n, dtype=np.float64)
    if isinstance(cutoff_hz, (int, float)):
        f_arr = np.full(n, 2.0 * math.sin(math.pi * min(0.42, cutoff_hz / SR)), dtype=np.float64)
    else:
        clipped = np.clip(cutoff_hz, 30.0, SR * 0.42)
        f_arr = 2.0 * np.sin(np.pi * clipped / SR)
    damp = 1.0 / max(0.5, q)
    low = 0.0
    band = 0.0
    for i in range(n):
        f = float(f_arr[i])
        high = float(sig[i]) - low - damp * band
        band += f * high
        low += f * band
        if mode == "lp":
            out[i] = low
        elif mode == "bp":
            out[i] = band
        else:
            out[i] = high
    return out


def _add_stereo(
    mix_l: np.ndarray, mix_r: np.ndarray, start_s: float, sig_l: np.ndarray, sig_r: np.ndarray
) -> None:
    n_total = len(mix_l)
    i0 = int(round(start_s * SR))
    s0 = 0
    if i0 < 0:
        s0 = -i0
        i0 = 0
    if i0 >= n_total or s0 >= len(sig_l):
        return
    ln = min(n_total - i0, len(sig_l) - s0)
    if ln > 0:
        mix_l[i0 : i0 + ln] += sig_l[s0 : s0 + ln]
        mix_r[i0 : i0 + ln] += sig_r[s0 : s0 + ln]


def _make_riser(
    duration_s: float, intensity: str, rng: np.random.Generator, beat_sec: float
) -> tuple[np.ndarray, np.ndarray]:
    """Build a multi-layered stereo Riser ending with an 18ms pre-drop vacuum pocket."""
    n = max(64, int(round(duration_s * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    p = np.clip(t / max(0.05, duration_s), 0.0, 1.0)

    # Smooth exponential tension curve + crisp 18ms pre-hit cut so the Hit slams cleanly
    pocket_samples = min(int(0.018 * SR), n // 6)
    amp_env = np.power(p, 2.15)
    if pocket_samples > 4:
        amp_env[-pocket_samples:] *= np.linspace(1.0, 0.0, pocket_samples)

    # Layer 1: Wideband stereo noise swept through resonant bandpass (240 Hz -> 4600 Hz)
    noise_l = rng.standard_normal(n)
    noise_r = rng.standard_normal(n)
    cutoff = 240.0 * np.power(19.0, p)
    swept_l = _svf_filter(noise_l, cutoff, q=3.0, mode="bp")
    swept_r = _svf_filter(noise_r, cutoff * 1.04, q=3.0, mode="bp")

    # Layer 2: Pitch-gliding harmonic unison synth (D3 -> D4 or D4 -> D5 for shimmer)
    base_f = 293.66 if intensity == "shimmer" else 146.83
    inst_f = base_f * np.power(2.0, p)
    phase1 = np.cumsum(2.0 * np.pi * inst_f / SR)
    phase2 = np.cumsum(2.0 * np.pi * (inst_f * 1.006) / SR)
    phase5th = np.cumsum(2.0 * np.pi * (inst_f * 1.498) / SR)
    tonal_l = np.sin(phase1) * 0.55 + np.sin(phase5th) * 0.30
    tonal_r = np.sin(phase2) * 0.55 + np.sin(phase5th + 0.5) * 0.30

    # Optional rhythmic 16th-note pulse gate on grand risers for extra excitement
    gate = np.ones(n, dtype=np.float64)
    if intensity == "grand":
        subdiv_hz = 4.0 / max(0.2, beat_sec)  # 16th notes
        pulse = 0.68 + 0.32 * np.sin(2.0 * np.pi * subdiv_hz * t)
        gate = (1.0 - p * 0.55) + (p * 0.55) * pulse

    scale = {"short": 0.16, "medium": 0.22, "grand": 0.30, "shimmer": 0.20}.get(intensity, 0.20)
    out_l = (swept_l * 0.62 + tonal_l * 0.48) * amp_env * gate * scale
    out_r = (swept_r * 0.62 + tonal_r * 0.48) * amp_env * gate * scale
    return out_l, out_r


def _make_hit(
    intensity: str, midi_root: float, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Build a cinematic Impact Hit: Tuned Sub Drop + Crisp Attack Transient + Harmonic Chord Stab."""
    dur = 1.35 if intensity in ("grand", "warm_grand") else 0.92
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # 1. Tuned sub-bass drop (pitch drops +18 semitones -> root in 55ms)
    root_hz = _midi_to_hz(midi_root)
    sub_freq = root_hz * (1.0 + 1.85 * np.exp(-t * 36.0))
    sub_phase = np.cumsum(2.0 * np.pi * sub_freq / SR)
    sub_env = np.minimum(1.0, t / 0.004) * np.exp(-t * (3.2 if "grand" in intensity else 4.8))
    sub = np.sin(sub_phase) * sub_env * 0.52

    # 2. Crisp wide-band impact transient + metallic body
    click_env = np.exp(-t * 140.0)
    body_env = np.exp(-t * 26.0)
    transient = (
        np.sin(2.0 * np.pi * 1420.0 * t) * 0.45 * click_env
        + rng.standard_normal(n) * 0.38 * click_env
        + np.sin(2.0 * np.pi * 168.0 * t) * 0.35 * body_env
    )

    # 3. Tuned harmonic chord stab (filtered saw/triangle richness)
    if intensity == "warm_grand":
        intervals = [0, 7, 12, 16, 19]  # Major add9 lush finale stab
    else:
        intervals = [0, 7, 12, 14]  # Modern open 5th + 9th power stab
    stab_l = np.zeros(n, dtype=np.float64)
    stab_r = np.zeros(n, dtype=np.float64)
    stab_env = np.minimum(1.0, t / 0.006) * np.exp(-t * (2.6 if "grand" in intensity else 4.4))
    for k, iv in enumerate(intervals):
        fh = _midi_to_hz(midi_root + 12 + iv)
        det = 1.0 + (k - 1.5) * 0.0022
        stab_l += np.sin(2.0 * np.pi * fh * det * t) * (0.22 / len(intervals) * 3.2)
        stab_r += np.sin(2.0 * np.pi * fh * (2.0 - det) * t + 0.35) * (0.22 / len(intervals) * 3.2)

    gain = {
        "soft": 0.38,
        "medium": 0.62,
        "stage": 0.72,
        "heavy": 0.85,
        "grand": 1.00,
        "warm_grand": 0.92,
    }.get(intensity, 0.70)

    out_l = (sub + transient * 0.55 + stab_l * stab_env) * gain * 0.46
    out_r = (sub + transient * 0.55 + stab_r * stab_env) * gain * 0.46
    return out_l, out_r


def _make_whoosh(pan_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, float]:
    """Build an asymmetric cross-cut Stereo Whoosh that starts 0.18s BEFORE the cut and peaks AT the cut.

    Returns (sig_l, sig_r, pre_offset_seconds).
    """
    pre_s = 0.18
    post_s = 0.44
    dur = pre_s + post_s
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Asymmetric envelope peaking right at t = pre_s + 0.01s
    peak_t = pre_s + 0.01
    env = np.where(
        t <= peak_t,
        np.power(np.clip(t / peak_t, 0.0, 1.0), 2.1),
        np.exp(-(t - peak_t) * 7.8),
    )

    # Formant-like bandpass sweep: 280 Hz -> 2250 Hz at cut -> 240 Hz tail
    cutoff = 240.0 + 2050.0 * env
    raw_a = rng.standard_normal(n)
    raw_b = rng.standard_normal(n)
    air_a = _svf_filter(raw_a, cutoff, q=2.4, mode="bp")
    air_b = _svf_filter(raw_b, cutoff * 1.08, q=2.4, mode="bp")

    # Subtle silky air-whistle harmonic riding the peak
    whistle_f = 380.0 + 540.0 * env
    whistle = np.sin(np.cumsum(2.0 * np.pi * whistle_f / SR)) * env * 0.18

    # Dynamic constant-power stereo pan across the visual cut
    prog = np.linspace(0.0, 1.0, n)
    pan = (-0.82 + 1.64 * prog) if pan_dir == "lr" else (0.82 - 1.64 * prog)
    angle = (pan + 1.0) * (np.pi * 0.25)
    gl = np.cos(angle)
    gr = np.sin(angle)

    mono_core = (air_a * 0.75 + whistle) * env * 0.34
    stereo_decor = air_b * env * 0.09
    return mono_core * gl + stereo_decor, mono_core * gr - stereo_decor, pre_s


def _make_sub_accent(kind: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    if kind == "whip":
        n = int(0.22 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        env = np.minimum(1.0, t / 0.008) * np.exp(-t * 19.0)
        cutoff = 600.0 + 3200.0 * np.exp(-t * 14.0)
        whip = _svf_filter(rng.standard_normal(n), cutoff, q=2.6, mode="bp") * env * 0.24
        rim = np.sin(2.0 * np.pi * 520.0 * t) * np.exp(-t * 55.0) * 0.14
        return whip + rim, whip * 0.92 + rim
    # Clean Linear/Apple glass UI pop for beat-synced card/bubble entrances
    n = int(0.15 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f = 784.0 + 320.0 * np.exp(-t * 70.0)
    ph = np.cumsum(2.0 * np.pi * f / SR)
    env = np.minimum(1.0, t / 0.003) * np.exp(-t * 28.0)
    pop = (np.sin(ph) * 0.65 + np.sin(ph * 2.0) * 0.25 * np.exp(-t * 45.0)) * env * 0.13
    return pop * 0.95, pop * 1.05


def _apply_stereo_reverb_send(
    l_in: np.ndarray, r_in: np.ndarray, beat_sec: float, wet: float = 0.17
) -> tuple[np.ndarray, np.ndarray]:
    """Warm stereo ping-pong + multi-tap diffusion network to glue transitions smoothly."""
    n = len(l_in)
    wet_l = np.zeros(n, dtype=np.float64)
    wet_r = np.zeros(n, dtype=np.float64)
    taps = [
        (int(round(0.375 * beat_sec * SR)), 0.34, True),
        (int(round(0.500 * beat_sec * SR)), 0.26, False),
        (int(round(0.750 * beat_sec * SR)), 0.20, True),
        (int(round(0.083 * SR)), 0.18, False),
        (int(round(0.137 * SR)), 0.13, True),
    ]
    for delay_s, gain, swap in taps:
        if 0 < delay_s < n:
            if swap:
                wet_l[delay_s:] += r_in[:-delay_s] * gain
                wet_r[delay_s:] += l_in[:-delay_s] * gain
            else:
                wet_l[delay_s:] += l_in[:-delay_s] * gain
                wet_r[delay_s:] += r_in[:-delay_s] * gain
    # Gently damp highs on reverb tail so transitions stay warm, never harsh
    wet_l = _svf_filter(wet_l, 3400.0, q=0.8, mode="lp")
    wet_r = _svf_filter(wet_r, 3400.0, q=0.8, mode="lp")
    return l_in + wet_l * wet, r_in + wet_r * wet


def synthesize_promo_track_from_grid(out_wav: Path, grid: dict) -> Path:
    duration = float(grid["duration"])
    beat_sec = float(grid["beatSec"])
    bar_sec = float(grid["barSec"])
    sec = grid["sections"]
    intro_end = float(sec["introEnd"])
    outro_start = float(sec["outroStart"])
    outro_mid = float(sec["outroMid"])

    n_samples = max(1, int(round(duration * SR)))
    bgm_l = np.zeros(n_samples, dtype=np.float64)
    bgm_r = np.zeros(n_samples, dtype=np.float64)
    sfx_l = np.zeros(n_samples, dtype=np.float64)
    sfx_r = np.zeros(n_samples, dtype=np.float64)
    rng = np.random.default_rng(20261203)

    # ------------------------------------------------------------------
    # PART A: Continuous Crossfaded Musical Pad Bed (Zero Hard Cuts!)
    # ------------------------------------------------------------------
    # Bar-by-bar chord progression with smooth 0.45s equal-power crossfades between bars
    prog_act2 = [
        [50, 57, 60, 64],  # Dm9
        [46, 53, 58, 62],  # Bbmaj7
        [41, 53, 57, 60],  # Fmaj7
        [48, 55, 60, 64],  # C6
    ]
    prog_act3 = [
        [50, 57, 62, 66],  # Dmaj7/add9
        [43, 55, 59, 62],  # Gmaj7
        [50, 54, 57, 62],  # D warm resolution
    ]

    xfade = min(0.45, bar_sec * 0.35)
    for bar_info in grid["bars"]:
        t0 = max(0.0, bar_info["startTime"] - xfade * 0.5)
        t1 = min(duration, bar_info["endTime"] + xfade * 0.5)
        b_len = int(round((t1 - t0) * SR))
        if b_len <= 16:
            continue
        bt = np.arange(b_len, dtype=np.float64) / SR
        fade_len = max(8, int(round(xfade * SR)))
        env = np.ones(b_len, dtype=np.float64)
        if bar_info["bar"] == 1:
            env[: min(b_len, int(0.8 * SR))] = np.linspace(0.0, 1.0, min(b_len, int(0.8 * SR)))
        elif fade_len < b_len:
            env[:fade_len] = np.sin(np.linspace(0.0, np.pi * 0.5, fade_len))
        if bar_info["endTime"] >= duration - 0.05:
            tail_n = min(b_len, int(1.6 * SR))
            env[-tail_n:] *= np.cos(np.linspace(0.0, np.pi * 0.5, tail_n))
        elif fade_len < b_len:
            env[-fade_len:] *= np.cos(np.linspace(0.0, np.pi * 0.5, fade_len))

        if bar_info["startTime"] < intro_end - 0.05:
            notes = [38, 45, 50, 57, 60]
            pad_amp = 0.048
        elif bar_info["startTime"] < outro_start - 0.05:
            idx_p = (bar_info["bar"] - 1) % len(prog_act2)
            notes = [prog_act2[idx_p][0] - 12] + prog_act2[idx_p]
            pad_amp = 0.042
        else:
            out_bar_idx = int(round((bar_info["startTime"] - outro_start) / bar_sec))
            notes = [38] + prog_act3[out_bar_idx % len(prog_act3)]
            pad_amp = 0.062

        pl = np.zeros(b_len, dtype=np.float64)
        pr = np.zeros(b_len, dtype=np.float64)
        for ni, m_note in enumerate(notes):
            f = _midi_to_hz(m_note)
            pl += np.sin(2.0 * np.pi * (f * (1.0 + ni * 0.0008)) * (t0 + bt))
            pr += np.sin(2.0 * np.pi * (f * (1.0 - ni * 0.0008)) * (t0 + bt) + 0.4 * ni)
        _add_stereo(bgm_l, bgm_r, t0, pl * env * pad_amp, pr * env * pad_amp)

    # ------------------------------------------------------------------
    # PART B: Beat-Locked Act II Rhythmic Groove with Dynamic Filter Pocket
    # ------------------------------------------------------------------
    # Pre-bake punchy kick, crisp clap/snare, stereo hat, and pluck cache
    kick_n = int(0.21 * SR)
    kt = np.arange(kick_n, dtype=np.float64) / SR
    kick_wav = (
        np.sin(np.cumsum(2.0 * np.pi * (48.0 + 115.0 * np.exp(-kt * 32.0)) / SR))
        * np.minimum(1.0, kt / 0.002)
        * np.exp(-kt * 13.5)
        * 0.34
    )

    clap_n = int(0.14 * SR)
    ct = np.arange(clap_n, dtype=np.float64) / SR
    clap_wav = (
        _svf_filter(rng.standard_normal(clap_n), 1650.0, q=1.8, mode="bp")
        * np.exp(-ct * 26.0)
        * 0.14
    )

    hat_n = int(0.038 * SR)
    ht = np.arange(hat_n, dtype=np.float64) / SR
    hat_wav = (
        _svf_filter(rng.standard_normal(hat_n), 5800.0, q=1.2, mode="hp")
        * np.exp(-ht * 105.0)
        * 0.075
    )

    def make_pluck(m_note: float, dur_s: float, bright: bool) -> np.ndarray:
        ln = int(dur_s * SR)
        pt = np.arange(ln, dtype=np.float64) / SR
        f = _midi_to_hz(m_note)
        env = np.minimum(1.0, pt / 0.003) * np.exp(-pt * (8.5 if bright else 11.5))
        h2 = 0.30 if bright else 0.08
        h3 = 0.14 if bright else 0.02
        return (
            np.sin(2.0 * np.pi * f * pt) * 0.68
            + np.sin(2.0 * np.pi * f * 2.0 * pt) * h2 * np.exp(-pt * 15.0)
            + np.sin(2.0 * np.pi * f * 3.0 * pt) * h3 * np.exp(-pt * 22.0)
        ) * env

    # Helper: check if timestamp is inside a 1-Bar Intertitle (low-pass focused pocket!)
    mod_list = sec["modules"]

    def in_intertitle(ts: float) -> bool:
        for m in mod_list:
            if m["itStart"] - 0.01 <= ts < m["itEnd"] - 0.02:
                return True
        return False

    intro_end_b = int(sec["introEndBeat"])
    outro_start_b = int(sec["outroStartBeat"])

    # Quarter & 8th note grid from exact beat numbers!
    total_eighth_steps = (outro_start_b - intro_end_b) * 2
    for step in range(total_eighth_steps):
        beat_pos = intro_end_b + step * 0.5
        ts = beat_pos * beat_sec
        pocket = in_intertitle(ts)

        # Smooth fade-out on the last 2 beats before Act III so Act II->III never chops abruptly
        beats_to_outro = outro_start_b - beat_pos
        end_taper = min(1.0, max(0.25, beats_to_outro / 2.5))

        if step % 2 == 0:
            # Quarter-note Kick on every beat (slightly softer during Intertitles for vocal/title space)
            k_gain = (0.72 if pocket else 1.0) * end_taper
            _add_stereo(bgm_l, bgm_r, ts, kick_wav * k_gain, kick_wav * k_gain)
            # Snare/clap on beats 2 and 4 during open Stages
            beat_in_bar = (step // 2) % 4
            if beat_in_bar in (1, 3) and not pocket:
                _add_stereo(
                    bgm_l, bgm_r, ts, clap_wav * 0.95 * end_taper, clap_wav * 1.05 * end_taper
                )
        else:
            # Off-beat crisp stereo Hi-Hat during Stages
            h_gain = (0.28 if pocket else 1.0) * end_taper
            pan_l, pan_r = (0.85, 0.45) if (step % 4 == 1) else (0.45, 0.85)
            _add_stereo(bgm_l, bgm_r, ts, hat_wav * h_gain * pan_l, hat_wav * h_gain * pan_r)

        # 8th-note harmonic arpeggio (mellow during Intertitle pocket, bright & wide during Stage!)
        bar_offset = (step // 8) % len(prog_act2)
        chord = prog_act2[bar_offset]
        note = chord[step % len(chord)]
        plk = make_pluck(note, 0.34, bright=not pocket) * (0.075 if pocket else 0.135) * end_taper
        pan = -0.38 + (step % 4) * 0.25
        gl = math.cos((pan + 1.0) * math.pi * 0.25)
        gr = math.sin((pan + 1.0) * math.pi * 0.25)
        _add_stereo(bgm_l, bgm_r, ts, plk * gl, plk * gr)

        # Warm pulsing bass on Bar downbeat and "& of 2" (step % 8 in (0, 3, 6))
        if step % 8 in (0, 3, 6):
            bass = make_pluck(chord[0] - 12, 0.42, bright=False) * 0.19 * end_taper
            _add_stereo(bgm_l, bgm_r, ts, bass, bass)

    # Act III Crystalline Chime Arpeggio on exact Finale beats
    for ci, chime_midi in enumerate([74, 78, 81, 86]):
        ct_s = outro_mid + ci * (beat_sec * 2.0)
        if ct_s < duration - 0.6:
            ch = make_pluck(chime_midi, 1.45, bright=True) * 0.11
            pan = -0.3 + ci * 0.2
            gl = math.cos((pan + 1.0) * math.pi * 0.25)
            gr = math.sin((pan + 1.0) * math.pi * 0.25)
            _add_stereo(bgm_l, bgm_r, ct_s, ch * gl, ch * gr)

    # ------------------------------------------------------------------
    # PART C: Beat-Quantized Typewriter Clicks + Riser / Hit / Whoosh Cues
    # ------------------------------------------------------------------
    # Mechanical keystroke click buffer (16th-note grid locked!)
    key_n = int(0.026 * SR)
    kyt = np.arange(key_n, dtype=np.float64) / SR
    key_wav = (
        (np.sin(2.0 * np.pi * 2050.0 * kyt) * 0.55 + rng.standard_normal(key_n) * 0.45)
        * np.exp(-kyt * 175.0)
        * 0.14
    )
    for idx_k, tick_t in enumerate(grid.get("typewriterTicks", [])):
        pan = -0.20 + (idx_k % 5) * 0.10
        gl = math.cos((pan + 1.0) * math.pi * 0.25)
        gr = math.sin((pan + 1.0) * math.pi * 0.25)
        _add_stereo(sfx_l, sfx_r, float(tick_t), key_wav * gl, key_wav * gr)

    # Track Hit timestamps to apply smooth Sidechain Ducking to BGM bed
    duck_env = np.ones(n_samples, dtype=np.float64)

    for cue in grid.get("sfxCues", []):
        ctype = cue["type"]
        if ctype == "riser":
            dur_r = float(cue["endTime"]) - float(cue["startTime"])
            if dur_r > 0.1:
                rl, rr = _make_riser(dur_r, cue.get("intensity", "medium"), rng, beat_sec)
                _add_stereo(sfx_l, sfx_r, float(cue["startTime"]), rl, rr)
        elif ctype == "hit":
            intensity = cue.get("intensity", "medium")
            hl, hr = _make_hit(intensity, float(cue.get("note", 38)), rng)
            t_hit = float(cue["time"])
            _add_stereo(sfx_l, sfx_r, t_hit, hl, hr)

            # Sidechain duck BGM around major Hits so transitions sound clean & punchy
            duck_depth = {
                "soft": 0.15,
                "medium": 0.30,
                "stage": 0.38,
                "heavy": 0.45,
                "grand": 0.55,
                "warm_grand": 0.48,
            }.get(intensity, 0.32)
            i_hit = int(round(t_hit * SR))
            atk_n = int(0.012 * SR)
            rel_n = int(0.26 * SR)
            s_atk = max(0, i_hit - atk_n)
            if i_hit > s_atk:
                duck_env[s_atk:i_hit] = np.minimum(
                    duck_env[s_atk:i_hit], np.linspace(1.0, 1.0 - duck_depth, i_hit - s_atk)
                )
            e_rel = min(n_samples, i_hit + rel_n)
            if e_rel > i_hit:
                rec = (1.0 - duck_depth) + duck_depth * (
                    1.0 - np.exp(-np.linspace(0.0, 4.2, e_rel - i_hit))
                )
                duck_env[i_hit:e_rel] = np.minimum(duck_env[i_hit:e_rel], rec)
        elif ctype == "whoosh":
            wl, wr, pre_s = _make_whoosh(cue.get("pan", "lr"), rng)
            _add_stereo(sfx_l, sfx_r, float(cue["time"]) - pre_s, wl, wr)
        elif ctype == "sub_accent":
            al, ar = _make_sub_accent(cue.get("kind", "pop"), rng)
            _add_stereo(sfx_l, sfx_r, float(cue["time"]), al, ar)

    # Apply sidechain ducking to BGM, sum with SFX, and run through studio stereo reverb/delay glue
    mix_l = bgm_l * duck_env + sfx_l
    mix_r = bgm_r * duck_env + sfx_r
    glued_l, glued_r = _apply_stereo_reverb_send(mix_l, mix_r, beat_sec, wet=0.16)

    # Transparent soft-knee mastering limiter (-1.0 dBFS ceiling)
    master_l = np.tanh(glued_l * 1.18) * 0.89
    master_r = np.tanh(glued_r * 1.18) * 0.89

    interleaved = np.empty(n_samples * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(master_l * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(master_r * 32767.0, -32767, 32767).astype(np.int16)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())
    return out_wav


def mix_reference_bgm_with_sfx(
    bgm_path: Path, out_wav: Path, grid: dict, sfx_gain: float = 0.16
) -> Path:
    """Use the real reference BGM directly, adding subtle stereo Whoosh/Riser/Typewriter polish at exact cuts."""
    duration = float(grid["duration"])
    beat_sec = float(grid["beatSec"])
    n_samples = max(1, int(round(duration * SR)))

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
        subprocess.run(
            [_ffmpeg_bin(), "-y", "-i", str(bgm_path), "-vn", "-ac", "2", "-ar", str(SR), tmp.name],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(tmp.name, "rb") as wf:
            raw = (
                np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
                .reshape(-1, 2)
                .astype(np.float64)
                / 32768.0
            )

    bgm_l = np.zeros(n_samples, dtype=np.float64)
    bgm_r = np.zeros(n_samples, dtype=np.float64)
    copy_n = min(n_samples, len(raw))
    bgm_l[:copy_n] = raw[:copy_n, 0]
    bgm_r[:copy_n] = raw[:copy_n, 1]

    # Smooth 0.6s cosine tail safety fade so track never clicks at EOF
    tail_n = min(copy_n, int(0.6 * SR))
    if tail_n > 16:
        fade_curve = np.cos(np.linspace(0.0, np.pi * 0.5, tail_n))
        bgm_l[copy_n - tail_n : copy_n] *= fade_curve
        bgm_r[copy_n - tail_n : copy_n] *= fade_curve

    if sfx_gain > 0.001:
        sfx_l = np.zeros(n_samples, dtype=np.float64)
        sfx_r = np.zeros(n_samples, dtype=np.float64)
        rng = np.random.default_rng(20261203)

        # Subtle stereo Whoosh & Riser air polish (original BGM already carries main drums & drops!)
        for cue in grid.get("sfxCues", []):
            ctype = cue["type"]
            if ctype == "whoosh":
                wl, wr, pre_s = _make_whoosh(cue.get("pan", "lr"), rng)
                _add_stereo(sfx_l, sfx_r, float(cue["time"]) - pre_s, wl * sfx_gain, wr * sfx_gain)
            elif ctype == "riser":
                dur_r = float(cue["endTime"]) - float(cue["startTime"])
                if dur_r > 0.15:
                    rl, rr = _make_riser(dur_r, cue.get("intensity", "short"), rng, beat_sec)
                    _add_stereo(
                        sfx_l,
                        sfx_r,
                        float(cue["startTime"]),
                        rl * (sfx_gain * 0.75),
                        rr * (sfx_gain * 0.75),
                    )

        mix_l = bgm_l * 0.92 + sfx_l
        mix_r = bgm_r * 0.92 + sfx_r
    else:
        mix_l = bgm_l
        mix_r = bgm_r

    master_l = np.tanh(mix_l * 1.06) * 0.93
    master_r = np.tanh(mix_r * 1.06) * 0.93
    interleaved = np.empty(n_samples * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(master_l * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(master_r * 32767.0, -32767, 32767).astype(np.int16)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())
    return out_wav
