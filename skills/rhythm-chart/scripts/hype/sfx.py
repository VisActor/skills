"""Layered impact sound design for hype films, synthesised with NumPy.

Each strike is built from up to five layers, the way trailer hits are made:

  pre      reverse swell / whoosh / riser leading into the strike
  click    the transient: electric crackle (falls) or metallic ping (rises)
  body     punch + tuned kick
  weight   sub drop peaking ~65–80 ms after the hit, crunch or metal colour
  tail     in-key harmonic bloom (heavy hits), glass shards, shimmer and stereo reverb

Rapid combos (L1 micro-pulses and L2 cascades) stay dry, crisp and percussive so
consecutive beats pop cleanly without feeling forced, while heavy strikes (tier
4–5, cascade finishers, major drops and the finale) land with deep 38 Hz sub
weight, pre-hit risers and an in-key trailer chord bloom.
"""

import math
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import numpy as np

from hype.audio_dsp import (
    RATE,
    aac_encoder_args,
    apply_fades,
    biquad_lowpass,
    db,
    envelope_gain,
    html_aac_encoder_args,
    measure_lufs,
    soft_clip,
    trapezoid_duck,
    waveform_peaks,
)
from hype.audio_dsp import (
    bandpass_fft as bandpass,
)
from hype.audio_dsp import (
    resample_audio as resample,
)
from hype.sfx_bank import (
    BANK_BIN_NAME,
    BANK_INDEX_NAME,
    SfxBankWriter,
    mini_part_waveform,
    part_meta,
)

SAMPLES = Path(__file__).resolve().parents[2] / "assets" / "hype" / "sfx"
PALETTES = ("cinema",)
DEFAULT_PALETTE = "cinema"
TIER_DB = {1: -11.0, 2: -7.5, 3: -4.5, 4: -1.5, 5: 0.5}
DUCK = {1: 0.03, 2: 0.06, 3: 0.10, 4: 0.16, 5: 0.22}
MOOD_DB = {"calm": -2.0, "breakdown": -1.2, "outro": -1.5, "buildup": 0.4, "climax": 1.0}
MOOD_DUCK = {"calm": 0.75, "breakdown": 0.85, "outro": 0.75, "buildup": 0.95, "climax": 1.0}
PENTATONIC = {"major": (0, 2, 4, 7, 9), "minor": (0, 3, 5, 7, 10)}


@lru_cache(maxsize=None)
def sample(name):
    with wave.open(str(SAMPLES / f"{name}.wav"), "rb") as stream:
        frames = stream.readframes(stream.getnframes())
        width = stream.getsampwidth()
    data = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768 if width == 2 else \
        np.frombuffer(frames, dtype=np.uint8).astype(np.float32) / 128 - 1
    peak = float(np.max(np.abs(data))) or 1
    return data / peak


def _t(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def reverb_freeze(tail, seconds=2.8, rng=None, damping=900, rate=RATE):
    """Freeze the final ~1 beat of outgoing BGM into a dark, atmospheric aftermath reverb tail."""
    rng = rng or np.random.default_rng(20261202)
    arr = np.asarray(tail, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    if len(arr) < 64:
        return np.zeros((int(seconds * rate), 2), dtype=np.float32)
    take = min(len(arr), int(0.48 * rate))
    src = arr[-take:].copy()
    # Smooth Tukey-like edges on the excitation slice so no click enters the reverb.
    edge = min(take // 4, int(0.06 * rate))
    if edge > 1:
        src[:edge] *= np.linspace(0.0, 1.0, edge, dtype=np.float32)[:, None]
        src[-edge:] *= np.linspace(1.0, 0.0, edge, dtype=np.float32)[:, None]
    n_out = max(take, int(round(seconds * rate)))
    t_ir = np.arange(n_out, dtype=np.float32) / rate
    size = 1 << int(math.ceil(math.log2(take + n_out)))
    channels = []
    for ch in range(2):
        ir = rng.standard_normal(n_out).astype(np.float32) * np.exp(-t_ir / max(0.35, seconds * 0.42))
        ir = biquad_lowpass(ir, damping, q=0.707, rate=rate)
        att = min(n_out // 6, int(0.028 * rate))
        if att > 1:
            ir[:att] *= np.linspace(0.0, 1.0, att, dtype=np.float32)
        wet = np.fft.irfft(np.fft.rfft(src[:, ch], size) * np.fft.rfft(ir, size), size)[:n_out]
        channels.append(wet.astype(np.float32))
    out = np.stack(channels, axis=1)
    # Progressive low-pass & smooth decay into silence for the aftermath valley.
    fc_curve = np.geomspace(float(damping), 240.0, n_out)
    out = biquad_lowpass(out, fc_curve, q=0.707, rate=rate)
    env = np.exp(-t_ir / max(0.45, seconds * 0.44))
    fo = min(n_out // 4, int(0.35 * rate))
    if fo > 1:
        env[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))
    out *= env[:, None]
    src_rms = float(np.sqrt(np.mean(src ** 2) + 1e-12))
    wet_rms = float(np.sqrt(np.mean(out[:min(n_out, int(0.5 * rate))] ** 2) + 1e-12))
    if wet_rms > 1e-6:
        out *= min(4.0, (src_rms * 0.72) / wet_rms)
    peak = float(np.max(np.abs(out)))
    if peak > 0.92:
        out *= 0.92 / peak
    return out.astype(np.float32)


def sweep_noise(seconds, f0, f1, rng, width=0.6):
    """Noise whose band centre glides from f0 to f1 (block FFT overlap-add)."""
    n = int(seconds * RATE)
    block = 1024
    hop = block // 2
    noise = rng.standard_normal(n + block).astype(np.float32)
    out = np.zeros(n + block, dtype=np.float32)
    window = np.hanning(block).astype(np.float32)
    freqs = np.fft.rfftfreq(block, 1 / RATE)
    for start in range(0, n, hop):
        progress = start / max(1, n)
        centre = f0 * (f1 / f0) ** progress
        mask = np.exp(-0.5 * (np.log2(np.maximum(freqs, 1) / centre) / width) ** 2)
        chunk = np.fft.irfft(np.fft.rfft(noise[start:start + block] * window) * mask, block)
        out[start:start + block] += chunk.astype(np.float32) * window
    out = out[:n]
    return out / (np.max(np.abs(out)) + 1e-9)


def kick(f0=170, f1=44, seconds=0.42, drive=2.2):
    t = _t(seconds)
    phase = 2 * np.pi * (f1 * t + (f0 - f1) * 0.035 * (1 - np.exp(-t / 0.035)))
    body = np.sin(phase) * np.exp(-t / (seconds * 0.38))
    body *= np.minimum(1, t / 0.0015)
    return (np.tanh(drive * body) / np.tanh(drive)).astype(np.float32)


def sub_drop(freq=48, seconds=0.9, peak=0.08):
    t = _t(seconds)
    glide = freq * (1.35 - 0.35 * np.minimum(1, t / 0.25))
    phase = 2 * np.pi * np.cumsum(glide) / RATE
    env = (1 - np.exp(-t / max(peak * 0.5, 0.005))) * np.exp(-np.maximum(0, t - peak) / (seconds * 0.4))
    return (np.sin(phase) * env).astype(np.float32)


def crackle(seconds, rng, density=900, lo=1800, hi=11000):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    rate = density * np.exp(-t / (seconds * 0.35))
    sparks = (rng.random(n) < rate / RATE) * rng.choice([-1, 1], n) * (0.4 + 0.6 * rng.random(n))
    ring = np.exp(-np.arange(64) / 6)
    out = np.convolve(sparks, ring)[:n]
    out = bandpass(out.astype(np.float32), lo, hi)
    return out / (np.max(np.abs(out)) + 1e-9)


def zap(seconds, rng, base=110):
    t = _t(seconds)
    buzz = np.sign(np.sin(2 * np.pi * base * t + 3 * np.sin(2 * np.pi * 37 * t)))
    gate = (rng.random(len(t)) < 0.35).astype(np.float32)
    gate = np.convolve(gate, np.ones(90) / 90, mode="same")
    out = bandpass((buzz * gate).astype(np.float32), 600, 7000) * np.exp(-t / (seconds * 0.5))
    return out / (np.max(np.abs(out)) + 1e-9)


def ping(freq, seconds=0.9):
    t = _t(seconds)
    out = np.zeros_like(t)
    for ratio, gain, decay in ((1, 1, .35), (2.76, .5, .18), (5.4, .3, .09), (8.93, .18, .05)):
        out += gain * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t / (seconds * decay))
    out *= np.minimum(1, t / 0.001)
    return (out / np.max(np.abs(out))).astype(np.float32)


def shimmer(seconds, rng):
    t = _t(seconds)
    out = bandpass(rng.standard_normal(len(t)).astype(np.float32), 5500, 16000) * np.exp(-t / (seconds * 0.3))
    return out / (np.max(np.abs(out)) + 1e-9)


def glass(seconds, rng, count=46):
    n = int(seconds * RATE)
    out = np.zeros(n, dtype=np.float32)
    for _ in range(count):
        start = int(RATE * 0.22 * rng.random() ** 2.2)
        freq = 1800 + 7500 * rng.random()
        decay = 0.02 + 0.18 * rng.random() ** 2
        length = min(n - start, int(decay * 6 * RATE))
        if length <= 0:
            continue
        tt = np.arange(length) / RATE
        out[start:start + length] += (0.3 + 0.7 * rng.random()) * np.sin(2 * np.pi * freq * tt + rng.random() * 6) \
            * np.exp(-tt / decay)
    burst = bandpass(rng.standard_normal(n).astype(np.float32), 3500, 15000) * np.exp(-np.arange(n) / RATE / 0.07)
    out = out / (np.max(np.abs(out)) + 1e-9) + 0.8 * burst / (np.max(np.abs(burst)) + 1e-9)
    return out / (np.max(np.abs(out)) + 1e-9)


def reverb(x, seconds, rng, damping=3500):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    channels = []
    for _ in range(2):
        ir = rng.standard_normal(n).astype(np.float32) * np.exp(-t / (seconds * 0.22))
        ir = bandpass(ir, 120, damping)
        ir[: int(0.012 * RATE)] *= np.linspace(0, 1, int(0.012 * RATE))
        size = 1 << int(math.ceil(math.log2(len(x) + n)))
        wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x) + n]
        channels.append(wet / (np.max(np.abs(wet)) + 1e-9))
    return np.stack(channels, axis=1).astype(np.float32)


def riser(seconds, rng):
    t = _t(seconds)
    noise = sweep_noise(seconds, 280, 9000, rng, width=0.5)
    glide = 180 * (2 ** (2.6 * (t / seconds) ** 1.6))
    phase = 2 * np.pi * np.cumsum(glide) / RATE
    tone = np.sin(phase) + 0.4 * np.sin(2.0 * phase)
    env = (t / seconds) ** 2.2
    out = (0.85 * noise + 0.08 * tone) * env
    out[-int(0.004 * RATE):] *= np.linspace(1, 0, int(0.004 * RATE))
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def reverse_swell(seconds, rng):
    burst = bandpass(rng.standard_normal(int(0.05 * RATE)).astype(np.float32), 400, 9000)
    tail = reverb(burst, seconds, rng)[: int(seconds * RATE)].mean(axis=1)
    out = tail[::-1] * np.linspace(0.2, 1, len(tail)) ** 2
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def whoosh(seconds, rng, rising=True):
    noise = sweep_noise(seconds, 400 if rising else 5000, 5000 if rising else 400, rng, width=0.7)
    t = _t(seconds)
    env = np.sin(np.pi * np.minimum(1, t / seconds)) ** 1.5 if not rising else (t / seconds) ** 1.6
    return (noise * env).astype(np.float32)


class Scale:
    """Song key → pitches for heavy-hit harmonic blooms so climaxes stay in key."""

    def __init__(self, key=None):
        self.key_info = dict(key) if isinstance(key, dict) else None
        key = key or {}
        self.mode = key.get("mode", "minor") if key.get("mode") in PENTATONIC else "minor"
        tonic = int(key.get("tonic", 9)) % 12
        self.root = 64 + (tonic - 4) % 12          # E4 … D#5, sits cleanly above bass
        self.degrees = PENTATONIC[self.mode]

    def semitones(self, step):
        k = max(0, int(step) - 1)
        return self.degrees[k % 5] + 12 * (k // 5)

    def freq(self, step, octave=0):
        return 440.0 * 2 ** ((self.root + self.semitones(step) + 12 * octave - 69) / 12)

    def major_relief_freq(self, semitone_offset=0):
        """Return clear relative-Major root frequency (A4..G#5 register) for euphoric summit blooms."""
        info = self.key_info or {}
        tonic = int(info.get("tonic", 9)) % 12
        maj_tonic = (tonic + 3) % 12 if self.mode == "minor" else tonic
        midi = 69 + ((maj_tonic - 9) % 12) + semitone_offset
        return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def stab(freq, seconds=0.22, bright=True, voices=3):
    """Detuned saw voice with warm sub-octave body for trailer chord blooms."""
    t = _t(seconds)
    out = np.zeros_like(t)
    for v in range(voices):
        detune = 1 + (v - (voices - 1) / 2) * 0.007
        phase = (freq * detune * t + 0.31 * v) % 1.0
        out += 2 * phase - 1
    out += 0.6 * np.sin(2 * np.pi * freq * 0.5 * t)
    out *= np.exp(-t / (seconds * (0.32 if bright else 0.24))) * np.minimum(1, t / 0.002)
    out = bandpass(out.astype(np.float32), 180, 7000 if bright else 2600)
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def blade_zing(seconds, rng, bright=True):
    """Crisp metallic cinema whoosh-slash transient (replaces cheesy doorbell chimes on rallies)."""
    t = _t(seconds)
    noise = sweep_noise(seconds, 1200 if bright else 800, 9500 if bright else 4200, rng, width=0.55)
    # Short aggressive FM metallic edge that decays in ~45 ms (zero bell ring).
    mod = np.sin(2 * np.pi * 620 * t) * np.exp(-t / 0.028)
    edge = np.sin(2 * np.pi * (1850 if bright else 980) * t + 4.5 * mod) * np.exp(-t / 0.035)
    env = np.minimum(1, t / 0.002) * np.exp(-t / max(0.04, seconds * 0.32))
    out = (0.72 * noise + 0.48 * edge) * env
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def trailer_braam(scale, step=1, seconds=0.95, bright=True):
    """Explosive low-mid cinema brass/synth braam (root + sub-octave + fifth, aggressive bite)."""
    t = _t(seconds)
    base = scale.freq(step, -1)  # One octave lower for massive cinema chest weight!
    out = np.zeros_like(t)
    for ratio, gain, det in ((0.5, 0.95, 0.004), (1.0, 1.0, 0.008), (1.4983, 0.68, 0.009), (2.0, 0.42 if bright else 0.18, 0.010)):
        for sign in (-1.0, 0.0, 1.0):
            f = base * ratio * (1.0 + sign * det)
            ph = (f * t + 0.17 * (sign + 2)) % 1.0
            out += (gain / 3.0) * (2.0 * ph - 1.0)
    # Drive through warm brass saturation and shape with punchy attack + explosive tail.
    drive = 2.8 if bright else 3.4
    out = np.tanh(drive * out) / np.tanh(drive)
    env = np.minimum(1.0, t / 0.012) * np.exp(-t / (seconds * 0.44))
    out = bandpass((out * env).astype(np.float32), 75, 4800 if bright else 2200)
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def chord(scale, step, seconds=0.75, bright=True):
    """In-key finisher/climax cinema brass+synth power chord."""
    return trailer_braam(scale, step, seconds=seconds, bright=bright)


def reverse_cymbal(seconds=0.55, rng=None, rate=RATE):
    """Crisp cinema reverse cymbal swell (uses ``Platinum Reverse`` sample with procedural fallback)."""
    from hype import sfxkit
    arr = sfxkit.get_reverse_cymbal(seconds, rate=rate)
    if arr is not None:
        return arr
    rng = rng or np.random.default_rng(20261203)
    n = max(64, int(round(seconds * rate)))
    t = np.arange(n, dtype=np.float32) / rate
    noise = bandpass(rng.standard_normal(n).astype(np.float32), 1400, 8200)
    u = t / max(seconds, 1e-4)
    env = (0.04 + 0.96 * (u ** 2.1))
    cut = min(n // 8, int(0.004 * rate))
    if cut > 1:
        env[-cut:] *= np.linspace(1.0, 0.0, cut, dtype=np.float32)
    out = noise * env
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.88).astype(np.float32)


def downlifter(seconds=0.65, rng=None, rate=RATE):
    """Smooth downward air-sweep for calm/pivot chapter transitions (zero bright upward whistle)."""
    rng = rng or np.random.default_rng(20261204)
    n = max(64, int(round(seconds * rate)))
    noise = rng.standard_normal(n).astype(np.float32)
    fc = np.geomspace(3800.0, 210.0, n)
    out = biquad_lowpass(noise, fc, q=0.85, rate=rate)
    u = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = (np.maximum(0.0, np.sin(np.pi * u)) ** 1.2) * (1.0 - 0.35 * u)
    out = out * env
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.85).astype(np.float32)


def cathartic_riser(seconds=1.55, scale=None, rng=None, rate=RATE):
    """Luminous stereo air + Major-fifth harmonic shimmer riser sweeping cleanly into the summit hit."""
    rng = rng or np.random.default_rng(20261206)
    n = max(64, int(round(seconds * rate)))
    u = np.linspace(0.0, 1.0, n, dtype=np.float32)
    fc_lo = np.geomspace(260.0, 1800.0, n)
    fc_hi = np.geomspace(750.0, 9600.0, n)
    nz = rng.standard_normal((n, 2)).astype(np.float32)
    hi_passed = nz - biquad_lowpass(nz, fc_lo, q=0.707, rate=rate)
    air = biquad_lowpass(hi_passed, fc_hi, q=1.05, rate=rate)
    air /= float(np.max(np.abs(air))) + 1e-9

    sc = scale or Scale()
    base_f = sc.major_relief_freq(-12)
    # Subtle 2-semitone anticipation lift resolving smoothly into the relative Major tonic & fifth at u=1.
    lift = 2.0 ** ((-2.0 * (1.0 - u ** 1.65)) / 12.0)
    shimmer_l = np.zeros(n, dtype=np.float32)
    shimmer_r = np.zeros(n, dtype=np.float32)
    for ratio, amp, pan_bias in ((1.0, 0.42, -0.25), (1.4983, 0.34, 0.28), (2.0, 0.24, -0.15), (2.2449, 0.16, 0.22)):
        ph = np.cumsum((base_f * ratio * lift) / rate, dtype=np.float64)
        sig = np.sin(2.0 * np.pi * ph).astype(np.float32)
        shimmer_l += amp * (0.5 - 0.35 * pan_bias) * sig
        shimmer_r += amp * (0.5 + 0.35 * pan_bias) * sig
    harm = np.stack([shimmer_l, shimmer_r], axis=1)
    harm /= float(np.max(np.abs(harm))) + 1e-9

    env = (0.03 + 0.97 * (u ** 2.05))
    cut = min(n // 10, max(4, int(0.004 * rate)))
    env[-cut:] *= np.linspace(1.0, 0.15, cut, dtype=np.float32)
    out = (0.72 * air + 0.36 * harm) * env[:, None]
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.90).astype(np.float32)


@lru_cache(maxsize=48)
def _stereo_whoosh_cached(dur_ms, pf_pct, bright, flip, variant, rate):
    rng = np.random.default_rng(20261207 + variant * 97 + (17 if bright else 0) + (5 if flip else 0))
    n = max(64, int(round((dur_ms / 1000.0) * rate)))
    pf = float(np.clip(pf_pct / 100.0, 0.18, 0.72))
    n_pre = max(16, min(n - 16, int(round(pf * n))))
    n_post = n - n_pre

    hi_peak = 11200.0 if bright else 5800.0
    fc = np.concatenate([
        np.geomspace(340.0, hi_peak, n_pre),
        np.geomspace(hi_peak, 680.0 if bright else 380.0, n_post),
    ])
    hp_fc = np.concatenate([
        np.geomspace(120.0, 950.0 if bright else 520.0, n_pre),
        np.geomspace(950.0 if bright else 520.0, 180.0, n_post),
    ])
    env = np.concatenate([
        np.linspace(0.0, 1.0, n_pre, dtype=np.float32) ** 1.75,
        np.linspace(1.0, 0.0, n_post, dtype=np.float32) ** 1.45,
    ])
    pan_curve = np.linspace(-0.68, 0.68, n, dtype=np.float32)
    if flip:
        pan_curve = -pan_curve
    ang = (pan_curve + 1.0) * (np.pi / 4.0)
    gains = np.stack([np.cos(ang) * 1.414 * env, np.sin(ang) * 1.414 * env], axis=1)

    nz = rng.standard_normal((n, 2)).astype(np.float32)
    stereo_src = np.stack([0.65 * nz[:, 0] + 0.35 * nz[:, 1], nz[:, 1]], axis=1)
    band = biquad_lowpass(stereo_src - biquad_lowpass(stereo_src, hp_fc, q=0.707, rate=rate), fc, q=1.15, rate=rate)
    out = band * gains
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.92).astype(np.float32)


def stereo_whoosh(seconds=0.58, peak_frac=0.38, bright=True, rng=None, rate=RATE):
    """Wide-stereo Doppler air-blade whoosh whose maximum velocity slices across ``u = peak_frac``."""
    rng = rng or np.random.default_rng(20261207)
    flip = int(rng.integers(0, 2)) == 1
    variant = int(rng.integers(0, 4))
    dur_ms = max(160, int(round(seconds * 20.0)) * 50)
    pf_pct = int(round(float(np.clip(peak_frac, 0.18, 0.72)) * 20.0)) * 5
    return _stereo_whoosh_cached(dur_ms, pf_pct, bool(bright), flip, variant, int(rate))


def _add_whoosh_across(track, t, gain, *, pre=0.22, post=0.36, bright=True, rng=None, tag="stereo_whoosh"):
    """Place a stereo Doppler whoosh so its velocity apex lands cleanly at ``t``."""
    dur = max(0.16, float(pre) + float(post))
    sig = stereo_whoosh(dur, peak_frac=float(pre) / dur, bright=bright, rng=rng)
    track.add(float(t) - float(pre), sig, gain, tag=tag)


def summit_chime(scale=None, seconds=1.65, rng=None, rate=RATE):
    """Crisp, crystalline Major-Add9 summit resonance (instant transient + weightless air shimmer, zero vibrato)."""
    rng = rng or np.random.default_rng(20261208)
    sc = scale or Scale()
    f0 = sc.major_relief_freq(0)
    n = max(64, int(round(seconds * rate)))
    t = np.arange(n, dtype=np.float32) / rate
    attack = np.minimum(1.0, t / 0.0009)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    # Relative Major Add9 voicing: Root, Major 3rd, Perfect 5th, Octave, 9th, Sparkle 2-Octave.
    partials = (
        (1.0000, 0.85, 0.52, -0.18),
        (1.2599, 0.62, 0.44, 0.24),
        (1.4983, 0.72, 0.48, -0.28),
        (2.0000, 0.92, 0.36, 0.16),
        (2.2449, 0.48, 0.28, -0.32),
        (4.0000, 0.26, 0.14, 0.30),
    )
    for ratio, amp, tau, pan in partials:
        freq = f0 * ratio
        if freq >= 0.44 * rate:
            continue
        wave = np.sin(2.0 * np.pi * freq * t).astype(np.float32) * attack * np.exp(-t / (seconds * tau)).astype(np.float32)
        gl = math.cos((pan + 1.0) * math.pi / 4.0) * 1.414
        gr = math.sin((pan + 1.0) * math.pi / 4.0) * 1.414
        left += amp * gl * wave
        right += amp * gr * wave
    # Delicate crystal mallet transient + airy 8-15 kHz stardust breath.
    air_l = bandpass(rng.standard_normal(n).astype(np.float32), 7500, 15500) * np.exp(-t / 0.22).astype(np.float32)
    air_r = bandpass(rng.standard_normal(n).astype(np.float32), 7500, 15500) * np.exp(-t / 0.22).astype(np.float32)
    out = np.stack([left + 0.16 * air_l, right + 0.16 * air_r], axis=1)
    fo = min(n // 3, int(0.28 * rate))
    if fo > 2:
        out[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))[:, None]
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.90).astype(np.float32)


@lru_cache(maxsize=64)
def _impact_cached(sub_hz_10, dur_ms, dark, hit_name, variant, rate):
    from hype import sfxkit
    rng = np.random.default_rng(20261206 + variant * 131 + (37 if dark else 0))
    seconds = dur_ms / 1000.0
    sub_freq = sub_hz_10 / 10.0
    n = max(256, int(round(seconds * rate)))
    t = np.arange(n, dtype=np.float32) / rate

    sub_env = np.minimum(1.0, t / 0.003) * np.exp(-t / max(0.18, seconds * 0.36))
    sub = np.sin(2.0 * np.pi * sub_freq * t) * sub_env
    sub = np.tanh(1.8 * sub) / np.tanh(1.8)
    out = np.stack([sub * 0.78, sub * 0.78], axis=1).astype(np.float32)

    body = sfxkit.get_oneshot(hit_name, max_seconds=min(0.90, seconds * 0.78), fade_out=0.22, rate=rate)
    if body is None:
        raw = sample("punch")
        body = np.stack([raw, raw], axis=1)
    m = min(n, len(body))
    if m > 16:
        tb = np.arange(m, dtype=np.float32) / rate
        fc_start = 4200.0 if dark else 6200.0
        fc_end = 250.0 if dark else 310.0
        fc_curve = np.where(tb < 0.065, fc_start, fc_end + (fc_start - fc_end) * np.exp(-(tb - 0.065) / 0.055))
        out[:m] += biquad_lowpass(body[:m], fc_curve, q=0.707, rate=rate) * (0.88 if dark else 0.92)

    crack_n = min(n, int(0.085 * rate))
    tc = np.arange(crack_n, dtype=np.float32) / rate
    crack = bandpass(rng.standard_normal(crack_n).astype(np.float32), 900, 4800 if dark else 6200)
    crack *= np.minimum(1.0, tc / 0.001) * np.exp(-tc / 0.016)
    crack = (crack / (float(np.max(np.abs(crack))) + 1e-9)) * (0.62 if dark else 0.74)
    out[:crack_n, 0] += crack
    out[:crack_n, 1] += crack * 0.96

    tail_seed = out[:min(n, int(0.18 * rate))].mean(axis=1)
    wet = reverb(tail_seed, min(1.4, seconds * 0.9), rng, damping=520 if dark else 660)
    wm = min(n, len(wet))
    out[:wm] += wet[:wm] * 0.20

    fo = min(n // 4, int(0.16 * rate))
    if fo > 1:
        out[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))[:, None]
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.96).astype(np.float32)


def impact(sub_freq=48.0, seconds=1.25, *, dark=False, rng=None, kit_hit=None, rate=RATE):
    """Anti-spring cinema impact: fixed-freq chest sub + dark-filtered kit punch + 30ms crack."""
    rng = rng or np.random.default_rng(20261206)
    hit_name = kit_hit or ("distortion_hit" if dark else "percussive_hit")
    variant = int(rng.integers(0, 4))
    sub_hz_10 = int(round(float(sub_freq) * 10.0))
    dur_ms = max(100, int(round(float(seconds) * 20.0)) * 50)
    return _impact_cached(sub_hz_10, dur_ms, bool(dark), str(hit_name), variant, int(rate))


class Track:
    """Stereo accumulation buffer with a fixed pre-roll so layers can start early."""

    def __init__(self, seconds, *, bank=None, record_parts=False):
        self.duration = max(0.0, float(seconds))
        self.pad = int(2.5 * RATE)
        self.buffer = np.zeros((int(seconds * RATE) + 2 * self.pad + RATE * 4, 2), dtype=np.float32)
        self.events = []
        self._active = None
        self._bank = bank
        self._record_parts = bool(record_parts or bank is not None)

    @contextmanager
    def event(self, *, at, category, label, detail="", tier=2, direction=""):
        ev = {
            "at": round(max(0.0, min(self.duration, float(at))), 3),
            "from": None,
            "to": None,
            "category": str(category),
            "label": str(label),
            "detail": str(detail or ""),
            "tier": int(tier),
            "dir": str(direction or ""),
            "peak": 0.0,
            "maxGain": 0.0,
            "layers": [],
            "parts": [],
        }
        prev = self._active
        self._active = ev
        try:
            yield ev
        finally:
            self._active = prev
            if ev["from"] is not None and ev["to"] is not None and ev["to"] > ev["from"] + 0.01:
                ev["from"] = round(max(0.0, min(self.duration, ev["from"])), 3)
                ev["to"] = round(max(ev["from"] + 0.05, min(self.duration, ev["to"])), 3)
                ev["peak"] = round(min(1.0, float(ev["peak"])), 3)
                ev["gainDb"] = round(20.0 * math.log10(max(ev["maxGain"], 1e-4)), 1)
                del ev["maxGain"]
                if ev["parts"]:
                    ev["parts"].sort(key=lambda p: (p["from"], p["to"], p["tag"]))
                self.events.append(ev)

    def _record_one_part(self, ev, at, signal, gain, pan, tag):
        raw_len = len(signal)
        if raw_len == 0:
            return
        eff_at = float(at)
        sig = signal
        if eff_at < 0.0:
            drop = int(round(-eff_at * RATE))
            if drop >= raw_len:
                return
            sig = sig[drop:]
            raw_len = len(sig)
            eff_at = 0.0
        sub = sig[::16] if raw_len > 256 else sig
        abs_sub = np.max(np.abs(sub), axis=1) if sub.ndim == 2 else np.abs(sub)
        raw_peak = float(np.max(abs_sub))
        sig_peak = raw_peak * abs(float(gain))
        if sig_peak <= 1e-4:
            return
        thresh = max(1e-4, raw_peak * 0.015)
        nz = np.flatnonzero(abs_sub >= thresh)
        stride = 16 if raw_len > 256 else 1
        n_keep = min(raw_len, (int(nz[-1]) + 1) * stride) if len(nz) else raw_len
        t0 = max(0.0, min(self.duration, eff_at))
        t1 = min(self.duration, max(t0 + 0.04, eff_at + n_keep / RATE))
        tag_str = str(tag or "sfx")
        zh_label, role = part_meta(tag_str)
        part = {
            "tag": tag_str,
            "label": zh_label,
            "role": role,
            "at": round(t0, 4),
            "from": round(t0, 3),
            "to": round(t1, 3),
            "gainDb": round(20.0 * math.log10(max(abs(float(gain)), 1e-4)), 1),
            "pan": round(float(pan), 2),
            "peak": round(min(1.0, sig_peak), 3),
            "wave": mini_part_waveform(sig[:n_keep], bins=28),
        }
        if self._bank is not None:
            desc = self._bank.register_blob(sig, n_keep=n_keep)
            if desc is not None:
                part["_bank"] = {
                    **desc,
                    "at": round(t0, 6),
                    "gain": round(float(gain), 6),
                    "pan": round(float(pan), 4),
                    "tag": tag_str,
                }
        ev["parts"].append(part)

    def add(self, at, signal, gain=1.0, pan=0.0, tag=None, parts=None):
        """Place ``signal`` so that its sample 0 plays at time ``at`` (may be negative-safe)."""
        raw_len = len(signal)
        if raw_len == 0:
            return
        if self._active is not None:
            ev = self._active
            # Strided peak scan (every 16 samples ~0.36ms) avoids full-array abs/flatnonzero overhead!
            sub = signal[::16] if raw_len > 256 else signal
            abs_sub = np.max(np.abs(sub), axis=1) if sub.ndim == 2 else np.abs(sub)
            raw_peak = float(np.max(abs_sub))
            sig_peak = raw_peak * abs(float(gain))
            if sig_peak > 1e-4:
                thresh = max(1e-4, raw_peak * 0.025)
                nz = np.flatnonzero(abs_sub >= thresh)
                stride = 16 if raw_len > 256 else 1
                aud_end = min(raw_len, (int(nz[-1]) + 1) * stride) / RATE if len(nz) else raw_len / RATE
                t0 = max(0.0, float(at))
                t1 = min(self.duration, max(t0 + 0.06, float(at) + aud_end))
                ev["from"] = t0 if ev["from"] is None else min(ev["from"], t0)
                ev["to"] = t1 if ev["to"] is None else max(ev["to"], t1)
                ev["peak"] = max(ev["peak"], sig_peak)
                ev["maxGain"] = max(ev["maxGain"], abs(float(gain)))
                if tag and tag not in ev["layers"]:
                    ev["layers"].append(str(tag))
                if self._record_parts:
                    if parts:
                        for p_sig, p_gain, p_pan, p_tag in parts:
                            self._record_one_part(ev, at, p_sig, p_gain, p_pan, p_tag)
                        if self._bank is not None and not ev.get("_mixBank"):
                            eff_sig = signal
                            eff_at = float(at)
                            if eff_at < 0.0:
                                drop = int(round(-eff_at * RATE))
                                eff_sig = eff_sig[drop:] if drop < len(eff_sig) else eff_sig[:0]
                                eff_at = 0.0
                            n_keep = min(len(eff_sig), (int(nz[-1]) + 1) * stride) if len(nz) else len(eff_sig)
                            desc = self._bank.register_blob(eff_sig, n_keep=n_keep)
                            if desc is not None:
                                ev["_mixBank"] = {
                                    **desc,
                                    "at": round(max(0.0, eff_at), 6),
                                    "gain": round(float(gain), 6),
                                    "pan": round(float(pan), 4),
                                    "tag": str(tag or "mix"),
                                }
                    else:
                        self._record_one_part(ev, at, signal, gain, pan, tag)
        start = int(round(at * RATE)) + self.pad
        if start < 0:
            signal = signal[-start:]
            start = 0
        if signal.ndim == 1:
            left, right = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
            signal = np.stack([signal * left * 1.414, signal * right * 1.414], axis=1)
        end = min(len(self.buffer), start + len(signal))
        if end > start:
            self.buffer[start:end] += gain * signal[: end - start]

    def audio(self, length):
        return self.buffer[self.pad:self.pad + length]


def _add_kit(track, at, name, gain, *, max_seconds=0.60, fade_out=0.09, ratio=1.0, lowpass_hz=None, pan=0.0):
    from hype import sfxkit
    arr = sfxkit.get_oneshot(name, max_seconds=max_seconds, fade_out=fade_out)
    if arr is None:
        return False
    if abs(ratio - 1.0) > 1e-3:
        arr = resample(arr, ratio)
    if lowpass_hz is not None:
        arr = biquad_lowpass(arr, lowpass_hz, q=0.707)
    track.add(at, arr, gain, pan, tag=name)
    return True


def _add_finisher_strike(track, t, gain, *, falling, rng, scale, rev_lead=0.215, include_inhale=True, tier=4):
    """Studio concert-hall finisher hit: Riser/Inhale + Stereo Whoosh + Crisp Hit (+ Piano-Ping on upward summits)."""
    from hype import sfxkit

    if include_inhale and rev_lead > 0.04:
        track.add(t - rev_lead, reverse_cymbal(rev_lead, rng), gain * 0.68, tag="reverse_cymbal")
        if not falling and tier >= 3:
            _add_whoosh_across(
                track, t, gain * (0.56 if tier >= 4 else 0.40),
                pre=min(0.18, max(0.08, rev_lead)), post=0.28 if tier >= 4 else 0.20,
                bright=True, rng=rng,
            )
    wd_len = 1.45 if tier >= 4 else (0.95 if tier == 3 else 0.48)
    bd_len = 1.10 if tier >= 4 else (0.75 if tier == 3 else 0.38)
    pb_len = 1.55 if tier >= 4 else (0.95 if tier == 3 else 0.45)
    wd_fade = 380.0 if tier >= 4 else (240.0 if tier == 3 else 140.0)
    bd_fade = 300.0 if tier >= 4 else (200.0 if tier == 3 else 120.0)

    f_wd = sfxkit.slice_studio(
        "drum/120-bpm/war-drums", 1.495, wd_len,
        fade_in_ms=1.0, fade_out_ms=wd_fade, ratio=0.96 if falling else 1.03,
    )
    f_bd = sfxkit.slice_studio(
        "drum/120-bpm/battle-drums", 1.749, bd_len,
        fade_in_ms=1.0, fade_out_ms=bd_fade, ratio=0.98 if falling else 1.03,
    )
    f_met = sfxkit.slice_studio(
        "drum/120-bpm/metal-effect", 0.000, 0.145 if tier >= 3 else 0.095,
        fade_in_ms=0.8, fade_out_ms=68.0 if tier >= 3 else 42.0,
        hp_hz=1200.0 if falling else 1800.0,
    )
    key_info = getattr(scale, "key_info", None)
    f_pb = sfxkit.get_ping_boom_sub(key_info, dur_s=pb_len, lp_hz=185.0)
    placed = False
    if f_wd is not None:
        track.add(t, f_wd, gain * 0.96, 0.0, tag="war-drums")
        placed = True
    if f_bd is not None:
        track.add(t, f_bd, gain * 0.84, 0.0, tag="battle-drums")
        placed = True
    if f_met is not None:
        track.add(t, f_met, gain * 0.72, 0.0, tag="metal-effect")
        placed = True
    if not falling and tier >= 3:
        f_orch = sfxkit.slice_studio(
            "drum/120-bpm/suspenseful-orchestral-drums", 0.000, 0.38,
            fade_in_ms=1.0, fade_out_ms=120.0, hp_hz=220.0,
        )
        if f_orch is not None:
            track.add(t, f_orch, gain * 0.48, 0.0, tag="orchestral-drums")
            placed = True
        if tier >= 4:
            p_ping = sfxkit.get_piano_ping(key_info, dur_s=1.85, major_relief=True)
            if p_ping is not None:
                track.add(t, p_ping, gain * (0.58 if tier >= 5 else 0.46), 0.0, tag="piano_ping")
            track.add(t, summit_chime(scale, seconds=1.25, rng=rng), gain * (0.34 if tier >= 5 else 0.22), tag="summit_chime")
    if f_pb is not None:
        track.add(t, f_pb, gain * 0.92, 0.0, tag="ping-boom-sub")
        placed = True
    else:
        t_sub = _t(min(1.25, pb_len))
        sub_f = 40.0 if falling else 44.0
        sub_w = np.sin(2.0 * np.pi * sub_f * t_sub) * np.minimum(1.0, t_sub / 0.003) * np.exp(-t_sub / 0.38)
        track.add(t, sub_w.astype(np.float32), gain * 0.92, 0.0, tag="sub_boom")
    if not placed:
        track.add(t, impact(44.0 if falling else 50.0, 1.30, dark=falling, rng=rng), gain * 1.05, tag="sub_impact")


def strike_cinema(track, hit, rng, scale=None):
    """Cinema-grade anti-spring strike: drum-ladder combos + fixed-sub chest impacts (zero bell/spring)."""
    from hype import sfxkit

    t, tier, kind, direction = float(hit["t"]), int(hit["tier"]), hit["kind"], hit["dir"]
    scale = scale or Scale()
    step = max(0, min(7, int(hit.get("step") or 1) - 1))
    mood = hit.get("mood") or "calm"
    mood_shift = MOOD_DB.get(mood, 0.0)
    falling = direction == "down" or kind in ("drawdown", "bottom", "crash")
    gain = db(min(1.0, TIER_DB[tier] + 0.55 * min(step, 4) + 0.5 * mood_shift))
    pan = float(rng.uniform(-0.18, 0.18))

    # L1 micro-combo pulse: ultra-dry ghost drum accent (barely audible, never fights the BGM).
    if kind == "pulse":
        p_gain = db(min(-11.0, TIER_DB[tier] - 5.2 + 0.5 * min(step, 3) + 0.4 * mood_shift))
        if not _add_kit(track, t, "punch_kick", p_gain * 0.72, max_seconds=0.16, fade_out=0.05,
                        lowpass_hz=720 if falling else 1100):
            track.add(t, impact(54 if falling else 60, 0.16, dark=falling, rng=rng), p_gain * 0.65, tag="sub_impact")
        return

    # L2 rapid cascade ("连击" v4 实录战鼓递进): crisp dynamic crescendo + musical pitch climb into downbeat finisher.
    if kind == "cascade":
        pos = max(0, min(5, int(hit.get("cascadePos") or (step + 1)) - 1))
        rr = pos % 5
        c_gain = db(min(1.8, -4.6 + 1.35 * pos + 0.35 * mood_shift))
        c_pan = -0.10 if pos % 2 == 0 else 0.10
        ratio = (
            max(0.78, 1.06 * (2.0 ** ((-pos * 0.65) / 12.0)))
            if falling else
            min(1.28, 0.94 * (2.0 ** ((pos * 0.65) / 12.0)))
        )
        wd2_starts = (0.751, 1.502, 2.254, 3.004, 4.000)
        tom_starts = (0.745, 1.991, 2.741, 0.745, 4.743)
        met_starts = (0.000, 1.000, 2.000, 3.000, 4.000)

        next_dt = hit.get("_next_dt")
        if next_dt is not None and 0.08 < float(next_dt) < 0.34:
            wd_dur = float(np.clip(float(next_dt) * 1.12, 0.145, 0.28))
            tom_dur = float(np.clip(float(next_dt) * 1.08, 0.140, 0.27))
            wd_fade = float(np.clip(float(next_dt) * 280.0, 38.0, 82.0))
            tom_fade = float(np.clip(float(next_dt) * 270.0, 36.0, 78.0))
        else:
            wd_dur, tom_dur, wd_fade, tom_fade = 0.28, 0.27, 88.0, 85.0

        w_hit = sfxkit.slice_studio(
            "drum/120-bpm/war-drums-2", wd2_starts[rr], wd_dur,
            fade_in_ms=1.0, fade_out_ms=wd_fade, ratio=ratio, hp_hz=64.0, rms_target=0.20,
        )
        t_hit = sfxkit.slice_studio(
            "drum/120-bpm/big-toms", tom_starts[rr], tom_dur,
            fade_in_ms=1.0, fade_out_ms=tom_fade, ratio=ratio, hp_hz=64.0,
            lp_hz=2600.0 if falling else 4800.0, rms_target=0.20,
        )
        m_hit = sfxkit.slice_studio(
            "drum/120-bpm/metal-effect", met_starts[rr], 0.068,
            fade_in_ms=0.8, fade_out_ms=30.0,
            hp_hz=1600.0 if falling else 2200.0, lp_hz=15500.0, rms_target=0.22,
        )
        layers = []
        layer_names = []
        if w_hit is not None:
            layers.append((w_hit, 0.92, c_pan))
            layer_names.append("war-drums-2")
        if t_hit is not None:
            layers.append((t_hit, 0.60, -c_pan))
            layer_names.append("big-toms")
        if m_hit is not None:
            layers.append((m_hit, 0.46 + 0.04 * pos, -c_pan * 0.8))
            layer_names.append("metal-effect")
        if layers:
            n_max = max(len(arr) for arr, _, _ in layers)
            hit_buf = np.zeros((n_max, 2), dtype=np.float32)
            for arr, lg, lp in layers:
                gl = math.cos((lp + 1.0) * math.pi / 4.0) * 1.414
                gr = math.sin((lp + 1.0) * math.pi / 4.0) * 1.414
                hit_buf[:len(arr), 0] += arr[:, 0] * lg * gl
                hit_buf[:len(arr), 1] += arr[:, 1] * lg * gr
            pk0 = float(np.max(np.abs(hit_buf))) + 1e-9
            hit_buf = (np.tanh((hit_buf / pk0) * 1.35) / np.tanh(1.35)).astype(np.float32)
            mono_rms = float(np.sqrt(np.mean(hit_buf.mean(axis=1) ** 2))) + 1e-9
            rms_scale = 0.17 / mono_rms
            hit_buf *= rms_scale
            lin_norm = (1.35 / math.tanh(1.35)) * (rms_scale / pk0)
            cascade_parts = []
            for (arr, lg, lp), lname in zip(layers, layer_names):
                gl = math.cos((lp + 1.0) * math.pi / 4.0) * 1.414
                gr = math.sin((lp + 1.0) * math.pi / 4.0) * 1.414
                panned = np.stack([arr[:, 0] * gl, arr[:, 1] * gr], axis=1).astype(np.float32)
                cascade_parts.append((panned, c_gain * lg * lin_norm, lp, lname))
            track.add(t, hit_buf, c_gain, 0.0, tag="+".join(layer_names), parts=cascade_parts)
        else:
            track.add(t, impact(56.0, 0.22, dark=falling, rng=rng), c_gain * 0.85, tag="sub_impact")
        return

    # L2 cascade finisher ("连击终结重击"): studio reverse-air inhale -> concert-hall war-drum + Ping-Boom sub!
    if kind == "cascade_finisher":
        f_gain = db(min(1.8, 1.15 + 0.35 * mood_shift))
        prev_dt = hit.get("_prev_dt")
        rev_lead = float(np.clip(float(prev_dt) * 0.78, 0.085, 0.215)) if (prev_dt is not None and float(prev_dt) > 0.05) else 0.215
        _add_finisher_strike(track, t, f_gain, falling=falling, rng=rng, scale=scale,
                             rev_lead=rev_lead, include_inhale=True, tier=max(tier, 4))
        return

    if kind == "ladder":
        l_gain = db(min(0.4, -3.2 + 0.75 * min(step, 3) + 0.3 * mood_shift))
        l_ratio = max(0.84, 1.02 - 0.055 * min(step, 3))
        track.add(t - 0.16, downlifter(0.16, rng), l_gain * 0.38, tag="downlifter")
        t_hit = sfxkit.slice_studio(
            "drum/120-bpm/big-toms", (0.745, 1.991, 2.741)[step % 3], 0.24,
            fade_in_ms=1.0, fade_out_ms=78.0, ratio=l_ratio, hp_hz=58.0, lp_hz=3200.0, rms_target=0.20,
        )
        m_hit = sfxkit.slice_studio(
            "drum/120-bpm/metal-effect", (0.0, 1.0, 2.0)[step % 3], 0.065,
            fade_in_ms=0.8, fade_out_ms=28.0, hp_hz=1800.0, lp_hz=14500.0, rms_target=0.20,
        )
        if t_hit is not None:
            track.add(t, t_hit, l_gain * 0.88, -0.08, tag="ladder_tom")
        if m_hit is not None:
            track.add(t, m_hit, l_gain * 0.44, 0.10, tag="ladder_metal")
        track.add(t, impact(48.0 - 2.0 * min(step, 2), 0.36, dark=True, rng=rng), l_gain * 0.72, tag="ladder_sub")
        return

    if kind == "thread":
        th_step = max(0, min(11, int(hit.get("step") or 1) - 1))
        th_gain = db(min(0.8, -3.4 + 0.48 * min(th_step, 7) + 0.3 * mood_shift))
        # Progressive pitch climb (+0.85 semitone per hike count) builds unmistakable rhythmic tension!
        th_ratio = float(2.0 ** ((th_step * 0.85) / 12.0))
        th_pan = -0.11 if th_step % 2 == 0 else 0.11
        w_hit = sfxkit.slice_studio(
            "drum/120-bpm/war-drums-2", (0.751, 1.502, 2.254, 3.004, 4.000)[th_step % 5], 0.23,
            fade_in_ms=1.0, fade_out_ms=74.0, ratio=min(1.42, th_ratio), hp_hz=68.0, rms_target=0.20,
        )
        m_hit = sfxkit.slice_studio(
            "drum/120-bpm/metal-effect", (0.0, 1.0, 2.0, 3.0, 4.0)[th_step % 5], 0.058,
            fade_in_ms=0.8, fade_out_ms=25.0, ratio=min(1.48, th_ratio), hp_hz=2100.0, lp_hz=15000.0, rms_target=0.20,
        )
        if w_hit is not None:
            track.add(t, w_hit, th_gain * 0.88, th_pan, tag="thread_drum")
        else:
            track.add(t, kick(175 * min(1.35, th_ratio), 52, 0.18, 2.3), th_gain * 0.82, th_pan, tag="thread_kick")
        if m_hit is not None:
            track.add(t, m_hit, th_gain * 0.42, -th_pan, tag="thread_tick")
        # Subtle tuned minor-scale tension pulse rising with each count
        note_f = min(880.0, scale.freq(th_step, -1))
        track.add(t, stab(note_f, 0.16, bright=False, voices=2), th_gain * 0.30, -th_pan * 0.6, tag="thread_stab")
        return

    if kind == "ep_payoff":
        p_gain = db(min(1.6, 0.85 + 0.35 * mood_shift))
        _add_finisher_strike(track, t, p_gain, falling=True, rng=rng, scale=scale,
                             rev_lead=0.19, include_inhale=True, tier=5)
        track.add(t, sub_drop(38.0, 1.45, 0.075), p_gain * 0.88, tag="payoff_sub")
        return

    if kind == "event":
        track.add(t - 0.32, downlifter(0.32, rng) if falling else reverse_cymbal(0.32, rng), gain * 0.42,
                  tag="downlifter" if falling else "reverse_cymbal")
        track.add(t, impact(46.0 if falling else 50.0, 0.85 if tier >= 3 else 0.50, dark=falling, rng=rng,
                            kit_hit="distortion_hit" if falling else "battle_drum"), gain * 0.90,
                  tag="distortion_hit" if falling else "battle_drum")
        return

    if kind == "ath" and tier <= 2:
        # Clean, weighty drum tick — zero springy zing/chime!
        if not _add_kit(track, t, "punch_kick", gain * 0.58, max_seconds=0.24, fade_out=0.08, lowpass_hz=1500):
            track.add(t, impact(54.0, 0.28, dark=False, rng=rng), gain * 0.55, tag="sub_impact")
        return

    # Standard hits (tier 1–5): rising strikes uniformly use the studio finisher sound; falling strikes keep dark impact.
    if not falling:
        prev_dt = hit.get("_prev_dt")
        base_lead = 0.215 if tier >= 4 else 0.15
        rev_lead = float(np.clip(float(prev_dt) * 0.75, 0.08, base_lead)) if (prev_dt is not None and float(prev_dt) > 0.05) else base_lead
        _add_finisher_strike(
            track, t, gain, falling=False, rng=rng, scale=scale,
            rev_lead=rev_lead, include_inhale=(tier >= 3), tier=tier,
        )
        return

    sub_f = 44.0 if tier >= 4 else 48.0
    imp_len = 1.35 if tier >= 5 else (1.10 if tier >= 4 else (0.75 if tier == 3 else 0.40))
    if tier >= 4:
        track.add(t - 0.42, reverse_cymbal(0.42, rng), gain * 0.54, tag="reverse_cymbal")
    imp_kit = "distortion_hit" if tier >= 3 else "punch_kick"
    track.add(t, impact(sub_f, imp_len, dark=True, rng=rng, kit_hit=imp_kit),
              gain * (1.08 if tier >= 4 else 0.94), tag=f"impact({imp_kit})")
    if tier >= 3:
        _add_kit(track, t, "industrial_hit", gain * 0.78, max_seconds=0.85, fade_out=0.24, lowpass_hz=2600)
        if tier >= 4:
            track.add(t, biquad_lowpass(sample("crunch"), 2800), gain * 0.52, pan, tag="crunch")
            st = sfxkit.get_orchestral_glue("strings_minor", None, seconds=1.6, fade_in=0.04, fade_out=0.50,
                                            seed=int(hit.get("i", 0)) % 53)
            if st is not None:
                track.add(t, st, gain * 0.36, tag="strings_minor")


def strike(track, hit, rng, scale=None, palette=DEFAULT_PALETTE):
    """Lay one hit into the SFX track. ``hit['t']`` is the strike time."""
    strike_cinema(track, hit, rng, scale)


def rewind_shuttle_ticks(seconds=1.0, rng=None, rate=RATE):
    """Synthesize an authentic mid-band analog tape fast-rewind whir (520-1750 Hz, zero sub bleed or metallic beeps)."""
    rng = rng or np.random.default_rng(20261209)
    dur = max(0.35, float(seconds))
    n = max(256, int(round(dur * rate)))
    t = np.arange(n, dtype=np.float32) / rate
    u = t / dur

    # Velocity curve matching K-line rewind sweep (bell curve peaking smoothly mid-flight).
    vel = np.maximum(0.0, np.sin(np.pi * u)) ** 0.85

    # Warm stereo analog tape noise sweeping smoothly across the mid band (600 -> 1380 -> 780 Hz)
    # so the sub band (<240 Hz) stays 100% empty for the Day-1 landing.
    nz = rng.standard_normal((n, 2)).astype(np.float32)
    stereo_nz = np.stack([0.72 * nz[:, 0] + 0.28 * nz[:, 1], nz[:, 1]], axis=1)
    fc_lo = 340.0 + 300.0 * vel
    fc_hi = 1150.0 + 950.0 * vel
    band = biquad_lowpass(stereo_nz - biquad_lowpass(stereo_nz, fc_lo, q=0.707, rate=rate), fc_hi, q=1.25, rate=rate)

    # Subtle analog reel-flutter amplitude modulation (15 -> 26 Hz proportional to rewind velocity).
    flutter_f = 15.0 + 11.0 * vel
    flutter_ph = 2.0 * np.pi * np.cumsum(flutter_f / rate, dtype=np.float64)
    flutter = (0.76 + 0.24 * np.sin(flutter_ph)).astype(np.float32)

    # Gentle stereo movement + smooth fade-in/fade-out edges.
    env = (0.22 + 0.78 * vel) * flutter
    fi = min(n // 5, max(8, int(0.06 * rate)))
    fo = min(n // 4, max(8, int(0.09 * rate)))
    env[:fi] *= np.sin(np.linspace(0.0, np.pi / 2.0, fi, dtype=np.float32))
    env[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))
    out = band * env[:, None]

    # Strict high-pass >260 Hz & gentle low-pass <2800 Hz so this layer owns ONLY the mid-band cleanly.
    out = out - biquad_lowpass(out, 260.0, q=0.707, rate=rate)
    out = biquad_lowpass(out, 2800.0, q=0.707, rate=rate)
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak * 0.88).astype(np.float32)


def origin_sub_drop(seconds=1.25, rate=RATE):
    """Pure, silky 62 Hz cinema sub-drop anchor for the Day-1 genesis landing (zero mid/high clutter)."""
    n = max(256, int(round(max(0.4, float(seconds)) * rate)))
    t = np.arange(n, dtype=np.float32) / rate
    # Subtle pitch settle 78 Hz -> 54 Hz over 180ms for deep chest warmth without any springiness.
    glide = 54.0 + 24.0 * np.exp(-t / 0.085)
    phase = 2.0 * np.pi * np.cumsum(glide.astype(np.float64)) / rate
    attack = np.sin(np.minimum(1.0, t / 0.010) * (np.pi / 2.0)).astype(np.float32)
    decay = np.exp(-t / max(0.28, float(seconds) * 0.34)).astype(np.float32)
    fo = min(n // 4, int(0.18 * rate))
    if fo > 2:
        decay[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))
    mono = (np.sin(phase).astype(np.float32) * attack * decay).astype(np.float32)
    mono = biquad_lowpass(mono, 150.0, q=0.707, rate=rate)
    peak = float(np.max(np.abs(mono))) + 1e-9
    mono = (mono / peak * 0.92).astype(np.float32)
    return np.stack([mono, mono], axis=1)


def _seam_kind(seam):
    kind = str(seam.get("kind") or "").strip().lower()
    if kind in ("aftermath", "ignite", "pivot", "rewind"):
        return kind
    return "ignite" if seam.get("isBreakout") else "pivot"


def _seam_aftermath(track, seam, rng, idx=0):
    """Aftermath crash seam (Problem #1 fix): dark suck-back -> heavy low impact -> minor strings + low haunting bed.

    Zero upward riser; outgoing music freezes into a dark biquad-lowpassed reverb tail in stitch.py.
    """
    from hype import sfxkit

    t = float(seam["t"])
    from_key = seam.get("fromKey") or seam.get("toKey")
    hold_dur = float(seam.get("holdDuration") or 2.8)

    # Brief dark vacuum suck-back (no bright upward riser!).
    suck_len = min(0.55, max(0.25, t - 0.1))
    if suck_len >= 0.22:
        suck = biquad_lowpass(reverse_cymbal(suck_len, rng), 2800.0, q=0.707)
        track.add(t - suck_len, suck, db(-9.5), tag="dark_suckback")

    # Massive dark impact at exact drawdown trough t (tight decay so 0.6s..2.8s breathes as a hushed valley).
    track.add(t, impact(44.0, 1.15, dark=True, rng=rng, kit_hit="distortion_hit"), db(-2.8), tag="impact(distortion_hit)")
    _add_kit(track, t, "industrial_hit", db(-7.8), max_seconds=0.78, fade_out=0.32, lowpass_hz=1350)

    # Distant key-matched minor orchestral strings + ominous low-haunting bed underneath the hushed valley.
    strings = sfxkit.get_orchestral_glue("strings_minor", from_key, seconds=min(3.0, hold_dur + 0.3),
                                         fade_in=0.12, fade_out=0.75, seed=idx * 11 + 3)
    if strings is not None:
        track.add(t + 0.08, strings, db(-18.5), tag="strings_minor")
    bed = sfxkit.get_orchestral_glue("low_haunting", from_key, seconds=max(2.2, hold_dur),
                                     fade_in=0.35, fade_out=0.80, seed=idx * 17 + 7)
    if bed is not None:
        track.add(t + 0.20, bed, db(-24.5), tag="low_haunting")


def _add_cathartic_breakout(track, t, scale, rng, *, key_obj=None, rise_len=1.60, gain_db=0.0):
    """Unified Riser + Stereo Whoosh + Crisp Summit Hit + 15-Year Cathartic Major Relief Bloom.

    Combines:
    1) Continuous luminous Riser (cathartic_riser + studio Reverse Piano + Reverse Cymbal) cresting right at ``t``,
    2) Wide-stereo Doppler Whoosh slicing across ``[t - 0.22s, t + 0.38s]`` with velocity apex at ``t``,
    3) Crisp Hit + Crystalline Liberation (tight chest impact + full-spectrum Ping-Boom + Grand Piano Ping +
       Major-Add9 summit chime + Gentle Major & High-String-Harmonics relief exhale).
    """
    from hype import sfxkit

    eff_key = key_obj if key_obj is not None else getattr(scale, "key_info", None)
    r_len = min(2.1, max(0.45, float(rise_len), 0.45))
    r_len = min(r_len, max(0.32, float(t) - 0.05))

    # 1) Continuous Riser building all the way to exact moment t (zero pre-drop dead hole!).
    if r_len >= 0.32:
        track.add(t - r_len, cathartic_riser(r_len, scale, rng), db(-7.6 + gain_db), tag="cathartic_riser")
        rev_p = sfxkit.get_reverse_piano_riser(eff_key, seconds=min(1.55, r_len), major_relief=True)
        if rev_p is not None:
            track.add(t - len(rev_p) / RATE, rev_p, db(-7.0 + gain_db), tag="reverse_piano_riser")
    rev_cym_len = min(0.46, max(0.24, r_len * 0.55))
    track.add(t - rev_cym_len, reverse_cymbal(rev_cym_len, rng), db(-6.4 + gain_db), tag="reverse_cymbal")

    # 2) Wide-stereo Doppler Whoosh slicing cleanly across t!
    _add_whoosh_across(track, t, db(-4.2 + gain_db), pre=min(0.22, max(0.10, t - 0.02)), post=0.38, bright=True, rng=rng)

    # 3) Crisp Summit Hit + Crystalline Piano Ping + Warm Major-Key Relief Exhale!
    track.add(t, impact(50.0, 1.28, dark=False, rng=rng, kit_hit="percussive_hit"), db(-2.8 + gain_db), tag="impact(percussive_hit)")
    _add_kit(track, t, "punch_kick", db(-4.6 + gain_db), max_seconds=0.32, fade_out=0.10, lowpass_hz=2600)

    pb_pre = min(0.36, max(0.0, t - 0.04))
    pb_full = sfxkit.get_ping_boom_full(eff_key, pre_s=pb_pre, post_s=2.15, major_relief=True)
    if pb_full is not None:
        track.add(t - pb_pre, pb_full, db(-4.6 + gain_db), tag="ping_boom_full")

    p_ping = sfxkit.get_piano_ping(eff_key, dur_s=2.45, major_relief=True)
    if p_ping is not None:
        track.add(t, p_ping, db(-3.6 + gain_db), tag="piano_ping")

    track.add(t, summit_chime(scale, seconds=1.75, rng=rng), db(-7.4 + gain_db), tag="summit_chime")

    bloom = sfxkit.get_cathartic_bloom(eff_key, dur_s=2.60)
    if bloom is not None:
        track.add(t + 0.025, bloom, db(-8.0 + gain_db), tag="cathartic_bloom")


def _seam_ignite(track, gaps, seam, rng, idx=0, braam_budget=None):
    """Ignite breakout seam: continuous luminous Riser + Stereo Whoosh + Crisp Summit Hit & Cathartic Relief."""
    t = float(seam["t"])
    to_key = seam.get("toKey") or seam.get("fromKey")
    to_scale = Scale(to_key)
    period = float(seam.get("period") or 0.5)
    rise_len = float(np.clip(3.5 * period, 1.35, 1.85))
    _add_cathartic_breakout(track, t, to_scale, rng, key_obj=to_key, rise_len=rise_len, gain_db=0.0)
    gaps.append((max(0.0, t - min(0.24, 0.50 * period)), t))


def _seam_rewind(track, gaps, seam, rng, idx=0):
    """Minimalist 3-band film rewind seam: mid-band tape rewind -> 160ms high air-stop -> pure 62 Hz Day-1 sub anchor.

    Strictly separates spectral bands (Mid -> High -> Pure Sub) with zero clutter during the trough freeze
    and zero mid/high clash during the 1.0s Day-1 breathing pocket before Chapter 2 fades in.
    """
    t = float(seam["t"])
    rw_dur = float(np.clip(float(seam.get("rewindDur") or 1.10), 0.65, 2.20))
    t_rw0 = max(0.05, t - rw_dur)

    # 1) Mid-band (520-1750 Hz) analog tape fast-rewind whir across [t_rw0, t - 0.12s].
    air_len = min(0.18, max(0.12, rw_dur * 0.16))
    tape_len = max(0.35, rw_dur - air_len * 0.75)
    track.add(t_rw0, rewind_shuttle_ticks(tape_len, rng=rng), db(-7.5), tag="rewind_shuttle_ticks")

    # 2) Crisp 160ms high-band (>1.8 kHz) air-stop punctuating the exact snap to 1985 at t.
    air_raw = reverse_cymbal(air_len, rng)
    air_hi = air_raw - biquad_lowpass(air_raw, 1800.0, q=0.707, rate=RATE)
    air_pk = float(np.max(np.abs(air_hi))) + 1e-9
    air_sig = (air_hi / air_pk * 0.88).astype(np.float32)
    track.add(max(0.0, t - air_len), air_sig, db(-7.2), tag="rewind_air_stop")

    # 3) Pure 62 Hz sub-drop anchor at t — clears all mid/high noise so Day 1 breathes cleanly for ~0.8s.
    track.add(t, origin_sub_drop(1.25, rate=RATE), db(-5.2), tag="origin_sub_drop")


def _seam_into_ranking(track, gaps, seam, rng, idx=0):
    """Chase -> ranking finale seam: 1-bar luminous riser + reverse cymbal build, landing a crown impact on the downbeat."""
    from hype import sfxkit

    t = float(seam["t"])
    to_key = seam.get("toKey") or seam.get("fromKey")
    to_scale = Scale(to_key)
    period = float(seam.get("period") or 0.5)
    rise_len = float(np.clip(4.0 * period, 1.2, 2.0))
    rise_len = min(rise_len, max(0.4, t - 0.1))
    track.add(t - rise_len, cathartic_riser(rise_len, to_scale, rng), db(-8.0), tag="crown_riser")
    rc_len = min(0.55, rise_len * 0.4)
    track.add(t - rc_len, reverse_cymbal(rc_len, rng), db(-6.2), tag="reverse_cymbal")
    _add_whoosh_across(track, t, db(-5.0), pre=0.20, post=0.34, bright=True, rng=rng, tag="crown_entry_whoosh")
    track.add(t, impact(44.0, 1.45, dark=False, rng=rng, kit_hit="percussive_hit"), db(-2.8), tag="crown_entry_impact")
    p_ping = sfxkit.get_piano_ping(to_key, dur_s=2.0, major_relief=True)
    if p_ping is not None:
        track.add(t, p_ping, db(-5.0), tag="piano_ping")
    gaps.append((max(0.0, t - min(0.22, 0.5 * period)), t))


def _seam_pivot(track, seam, rng, idx=0):
    """Pivot chapter seam: smooth Riser + Stereo Whoosh + Crisp Hit & Piano Ping."""
    from hype import sfxkit

    t = float(seam["t"])
    to_key = seam.get("toKey") or seam.get("fromKey")
    to_scale = Scale(to_key)
    rise_len = min(0.85, max(0.35, t - 0.1))
    track.add(t - rise_len, cathartic_riser(rise_len, to_scale, rng), db(-9.2), tag="cathartic_riser")
    rev_p = sfxkit.get_reverse_piano_riser(to_key, seconds=rise_len, major_relief=True)
    if rev_p is not None:
        track.add(t - len(rev_p) / RATE, rev_p, db(-9.2), tag="reverse_piano_riser")
    _add_whoosh_across(track, t, db(-5.8), pre=min(0.18, rise_len * 0.45), post=0.30, bright=True, rng=rng)
    track.add(t, impact(52.0, 0.92, dark=False, rng=rng, kit_hit="punch_kick"), db(-4.4), tag="impact(punch_kick)")
    _add_kit(track, t, "battle_drum", db(-6.2), max_seconds=0.85, fade_out=0.28, lowpass_hz=2400)
    p_ping = sfxkit.get_piano_ping(to_key, dur_s=1.65, major_relief=True)
    if p_ping is not None:
        track.add(t, p_ping, db(-6.8), tag="piano_ping")


def _hit_sfx_meta(hit):
    kind = hit.get("kind") or "impact"
    tier = int(hit.get("tier") or 2)
    direction = hit.get("dir") or ""
    falling = direction == "down" or kind in ("drawdown", "bottom", "crash")
    detail = str(hit.get("label") or "")
    if kind == "pulse":
        return "pulse", "微脉冲", detail, tier, direction
    if kind == "cascade":
        pos = int(hit.get("cascadePos") or hit.get("step") or 1)
        return "cascade", f"连击 #{pos}", detail, max(tier, 3), direction
    if kind == "cascade_finisher":
        return "cascade", "连击终结重击", detail, max(tier, 4), direction
    if kind == "ladder":
        return "impact", f"阈值击穿 #{hit.get('step') or 1}", detail, 3, direction
    if kind == "thread":
        return "cascade", f"系列计数 #{hit.get('step') or 1}", detail, 3, direction
    if kind == "ep_payoff":
        return "impact", "段落总结重击", detail, 5, direction
    if kind == "event":
        return "event", "事件冲击", detail, tier, direction
    if kind == "ath" and tier <= 2:
        return "pulse", "新高鼓点", detail, tier, direction
    if falling:
        return "impact", f"暴跌重击 T{tier}", detail, tier, direction
    return "cascade", f"终结重击 T{tier}", detail, tier, direction


def render_sfx(plan, music_info, length, *, sfx_palette=DEFAULT_PALETTE, record=None, sfx_bank_dir=None):
    rng = np.random.default_rng(20261130)
    bank = SfxBankWriter(RATE) if sfx_bank_dir is not None else None
    track = Track(length / RATE, bank=bank, record_parts=(record is not None or bank is not None))
    hits = plan["hits"]
    period = float(music_info.get("period") or 0.5)
    scale = Scale(music_info.get("key"))
    t_end = float(plan["tEnd"])
    gaps = []
    braam_budget = [2]

    seams = list(plan.get("musicSeams") or ())
    aftermath_spans = [
        (float(s["t"]), float(s.get("holdDuration") or 2.8))
        for s in seams if _seam_kind(s) == "aftermath"
    ]
    aftermath_times = [st for st, _ in aftermath_spans]
    ignite_windows = [
        (float(s["t"]) - float(s.get("igniteGap") or np.clip(2.0 * float(s.get("period") or period), 0.50, 1.15)) - 0.15,
         float(s["t"]) + 0.08)
        for s in seams if _seam_kind(s) == "ignite"
    ]

    episodes = list(plan.get("episodes") or ())
    ep_windows = [(float(ep["t0"]) - 0.35, float(ep["t1"]) + 0.25) for ep in episodes]

    def _in_episode(t_val):
        return any(a <= t_val <= b for a, b in ep_windows)

    def _in_aftermath_pre(t_val):
        return any(0.0 <= st - t_val <= 2.6 for st in aftermath_times)

    def _in_aftermath_valley(t_val):
        return any(st - 0.15 <= t_val <= st + hold + 0.35 for st, hold in aftermath_spans)

    def _in_ignite_silence(t_val):
        return any(a <= t_val <= b for a, b in ignite_windows)

    # Major musical drops: skip drops right on aftermath/ignite seams so seam sound design stays pure.
    raw_drops = [tp for tp in (plan.get("turningPoints") or music_info.get("turningPoints") or [])
                 if tp.get("kind") == "drop" and 1.2 <= tp["at"] <= t_end - 0.5]
    raw_drops.sort(key=lambda d: d["at"])
    drops = []
    for d in raw_drops:
        if not drops or d["at"] - drops[-1]["at"] >= 10.0:
            drops.append(d)
    drop_times = [d["at"] for d in drops]
    for d in drops:
        t = d["at"]
        if _in_aftermath_pre(t) or _in_aftermath_valley(t) or _in_ignite_silence(t) or _in_episode(t) or any(abs(t - float(s["t"])) <= 1.2 for s in seams):
            continue
        strong_hit_here = any(abs(h["t"] - t) <= 0.15 and (h["tier"] >= 4 or h["kind"] == "cascade_finisher")
                              for h in hits)
        cascade_rolling = any(0 < t - h["t"] <= 2.5 and h["kind"] == "cascade" for h in hits)
        rise = float(np.clip(8 * period, 1.4, 2.8))
        rise = min(rise, max(0.4, t - 0.2))
        drop_trim = -3.0 if strong_hit_here else 0.0
        with track.event(at=t, category="drop", label="高潮爆发", detail=str(d.get("label") or "音乐 Drop"), tier=4):
            track.add(t - rise, cathartic_riser(rise, scale, rng), db(-10.5 if cascade_rolling else -8.8), tag="cathartic_riser")
            track.add(t - min(0.46, rise), reverse_cymbal(min(0.46, rise), rng), db(-9.5 if strong_hit_here else -8.0), tag="reverse_cymbal")
            _add_whoosh_across(track, t, db(-6.0 + drop_trim), pre=min(0.20, rise * 0.4), post=0.32, bright=True, rng=rng)
            track.add(t, impact(46.0, 1.40, dark=False, rng=rng, kit_hit="percussive_hit"), db(-4.4 + drop_trim), tag="impact(percussive_hit)")
            gaps.append((t - min(0.45 * period, 0.20), t))

    # Inhale ducking pockets into big strikes and cascade finishers (pre-hit sweep risers removed).
    for hit in hits:
        ht = float(hit["t"])
        if _in_aftermath_pre(ht) or _in_ignite_silence(ht):
            continue
        near_drop = any(abs(ht - dt) <= 0.25 for dt in drop_times)
        if hit["kind"] == "cascade_finisher":
            if not near_drop:
                gaps.append((ht - min(0.42 * period, 0.20), ht))
        elif hit["kind"] == "ep_payoff":
            # Crisp 1-beat BGM inhale pocket right before the Episode pullback payoff reveal!
            gaps.append((ht - min(0.58 * period, 0.26), ht))
        elif hit["tier"] >= 4 and hit["kind"] != "cascade" and not near_drop and not _in_episode(ht):
            gaps.append((ht - min(0.5 * period, 0.25), ht))

    # Bar-rate throttling for minor pulse/tier<=2 hits in cinema mode (max 2 audible SFX per bar).
    bar_counts = {}
    bar_len = max(0.8, 4.0 * period)
    ignite_seam_ts = [float(s["t"]) for s in seams if _seam_kind(s) == "ignite"]
    rewind_breath_windows = [
        (float(s["t"]) - 0.05, float(s["t"]) + 1.05)
        for s in seams if _seam_kind(s) == "rewind"
    ]
    for h_idx, hit in enumerate(hits):
        ht = float(hit["t"])
        # Suppress pre-drop clutter, coincident ignite hits, and any hits intruding into the 1.0s Day-1 rewind breath!
        if (
            _in_ignite_silence(ht)
            or any(abs(ht - st) <= 0.12 for st in ignite_seam_ts)
            or any(a <= ht <= b for a, b in rewind_breath_windows)
        ):
            continue
        if hit["kind"] in ("pulse", "ath") and int(hit["tier"]) <= 2:
            bar_idx = int(ht / bar_len)
            if bar_counts.get(bar_idx, 0) >= 2:
                continue
            bar_counts[bar_idx] = bar_counts.get(bar_idx, 0) + 1
        eff_hit = hit
        if hit["kind"] in ("cascade", "cascade_finisher"):
            eff_hit = dict(hit)
            if h_idx > 0:
                dt_p = ht - float(hits[h_idx - 1]["t"])
                if 0.04 < dt_p < 0.65:
                    eff_hit["_prev_dt"] = dt_p
            if h_idx + 1 < len(hits):
                dt_n = float(hits[h_idx + 1]["t"]) - ht
                if 0.04 < dt_n < 0.65:
                    eff_hit["_next_dt"] = dt_n
        cat, lbl, det, tier_val, dir_val = _hit_sfx_meta(hit)
        if plan.get("acts"):
            act = plan["acts"][min(len(plan["acts"]) - 1, max(0, int(hit.get("act", 0))))]
            act_scale = Scale(act.get("key") or music_info.get("key"))
            e_db = float((act.get("profile") or {}).get("sfx_db", 0.0))
            with track.event(at=ht, category=cat, label=lbl, detail=det, tier=tier_val, direction=dir_val):
                strike(_ScaledTrack(track, db(e_db)), eff_hit, rng, act_scale, palette=sfx_palette)
        else:
            with track.event(at=ht, category=cat, label=lbl, detail=det, tier=tier_val, direction=dir_val):
                strike(track, eff_hit, rng, scale, palette=sfx_palette)

    # Flashback cold-open hook hits: +1.5 dB high-impact cinema strikes + Summit Halo Slam!
    fb_windows = list(plan.get("flashbackWindows") or ())
    fb_hits_all = []
    for fb in fb_windows:
        fb_hits = list(fb.get("hits") or ())
        fb_hits_all.extend(fb_hits)
        fb_act_idx = int(fb.get("index", 0))
        fb_key = music_info.get("key")
        if plan.get("acts") and 0 <= fb_act_idx < len(plan["acts"]):
            fb_key = plan["acts"][fb_act_idx].get("key") or fb_key
        fb_scale = Scale(fb_key)
        fb_track = _ScaledTrack(track, db(1.5))
        summit_done = False
        for h_idx, hit in enumerate(fb_hits):
            ht = float(hit["t"])
            if hit["kind"] == "cascade_finisher" or int(hit.get("tier") or 1) >= 4:
                gaps.append((max(0.0, ht - min(0.45 * period, 0.22)), ht))
            eff_hit = dict(hit)
            if hit["kind"] in ("cascade", "cascade_finisher"):
                if h_idx > 0:
                    dt_p = ht - float(fb_hits[h_idx - 1]["t"])
                    if 0.04 < dt_p < 0.65:
                        eff_hit["_prev_dt"] = dt_p
                if h_idx + 1 < len(fb_hits):
                    dt_n = float(fb_hits[h_idx + 1]["t"]) - ht
                    if 0.04 < dt_n < 0.65:
                        eff_hit["_next_dt"] = dt_n
            cat, lbl, det, tier_val, dir_val = _hit_sfx_meta(hit)
            if hit.get("flashbackRole") == "summit" and not summit_done:
                summit_done = True
                with track.event(at=ht, category="impact", label="闪回峰值", detail=det or "历史见顶", tier=5, direction="up"):
                    track.add(ht, impact(42.0, 1.25, dark=False, rng=rng, kit_hit="percussive_hit"), db(-2.8), tag="summit_impact")
                    track.add(ht, summit_chime(fb_scale, seconds=1.55, rng=rng), db(-6.2), tag="summit_chime")
                    _add_whoosh_across(track, ht, db(-4.8), pre=min(0.18, max(0.06, ht - 0.01)), post=0.30, bright=True, rng=rng)
            elif hit.get("flashbackRole") == "trough":
                with track.event(at=ht, category="impact", label="闪回谷底重击", detail=det or "暴跌定格", tier=5, direction=dir_val or "down"):
                    track.add(ht, impact(40.0, 1.35, dark=True, rng=rng, kit_hit="distortion_hit"), db(-2.4), tag="trough_distortion_hit")
                    strike(fb_track, eff_hit, rng, fb_scale, palette=sfx_palette)
            else:
                with track.event(at=ht, category=cat, label=f"闪回 · {lbl}", detail=det, tier=tier_val, direction=dir_val):
                    strike(fb_track, eff_hit, rng, fb_scale, palette=sfx_palette)

    # Chapter seam transitions: dispatches aftermath / ignite / pivot / rewind.
    goal_cross_times = [float(g["cross"]["t"]) for g in (plan.get("goals") or ()) if g.get("cross")]
    seam_names = {
        "aftermath": "切歌 · 崩盘余震",
        "ignite": "切歌 · 破顶释然",
        "pivot": "切歌 · 转折衔接",
        "rewind": "倒带 · 回撤起点",
    }
    for s_idx, seam in enumerate(seams):
        sk = _seam_kind(seam)
        arrive_t = seam.get("arriveT")
        if arrive_t is not None and abs(float(seam["t"]) - float(arrive_t)) >= 1.2:
            at_arr = float(arrive_t)
            has_fb_near = any(abs(at_arr - float(fh["t"])) < 0.35 and int(fh.get("tier") or 1) >= 4 for fh in fb_hits_all)
            if not any(abs(at_arr - gx) < 0.5 for gx in goal_cross_times) and not (sk == "rewind" and has_fb_near):
                with track.event(at=at_arr, category="seam", label="预演谷底定格" if sk == "rewind" else "章节落点重击", detail="", tier=4):
                    track.add(at_arr, impact(44.0, 1.5, dark=True, rng=rng, kit_hit="distortion_hit"), db(-4.2), tag="impact(distortion_hit)")
        with track.event(at=float(seam["t"]), category="seam",
                         label="落幕 · 榜单登场" if seam.get("intoRanking") else seam_names.get(sk, "切歌转场"),
                         detail=f"{seam.get('fromTrack', '')} → {seam.get('toTrack', '')}".strip(" →"), tier=5 if sk == "rewind" else 4):
            _add_cinema_bridge(track, gaps, seam, rng, s_idx, braam_budget=braam_budget)

    # Golden crossing bloom for persistent on-chart goal lines (unless already covered by a cinema bridge).
    seam_times = [float(s["t"]) for s in seams]
    for g_idx, goal in enumerate(plan.get("goals") or ()):
        cross = goal.get("cross")
        if not cross:
            continue
        tx = float(cross["t"])
        if any(abs(tx - st) <= 0.35 for st in seam_times):
            continue
        act_key = music_info.get("key")
        for act in plan.get("acts") or ():
            if act["t0"] <= tx <= act["t1"]:
                act_key = act.get("key") or act_key
                break
        g_scale = Scale(act_key)
        with track.event(at=tx, category="goal", label="目标线突破", detail=str(goal.get("label") or ""), tier=5, direction="up"):
            _add_cathartic_breakout(
                track, tx, g_scale, rng, key_obj=act_key,
                rise_len=min(1.45, max(0.55, tx - 0.2)), gain_db=-0.5,
            )
            gaps.append((tx - min(0.45 * period, 0.22), tx))

    # Era transitions: sleek stereo air-whoosh + crisp drum accent.
    for era in plan.get("eraTransitions") or []:
        t_era = float(era["t"])
        if t_era < 1.0 or t_era >= t_end - 0.3:
            continue
        if any(abs(t_era - st) <= 0.45 for st in seam_times):
            continue
        busy = any(abs(h["t"] - t_era) < 0.25 and h["tier"] >= 4 for h in hits)
        trim = -3.5 if busy else 0.0
        with track.event(at=t_era, category="era", label="时代切换", detail=str(era.get("label") or ""), tier=2):
            _add_whoosh_across(track, t_era, db(-10.8 + trim), pre=0.16, post=0.24, bright=True, rng=rng)
            _add_kit(track, t_era, "punch_kick", db(-11.0 + trim), max_seconds=0.25, fade_out=0.08, lowpass_hz=1500)

    # Delicate shimmer cue for Episode aside foreshadow cards (e.g. ChatGPT release icon card).
    aside_times = []
    for ep in episodes:
        for as_ev in ep.get("aside") or ():
            t_as = float(as_ev["t"])
            if 0.5 < t_as < t_end - 0.3:
                aside_times.append(t_as)
                with track.event(at=t_as, category="event", label="支线伏笔", detail=str(as_ev.get("title") or ""), tier=2):
                    _add_whoosh_across(track, t_as, db(-13.5), pre=0.12, post=0.20, bright=True, rng=rng)
                    track.add(t_as, ping(scale.freq(4, 1), 0.55), db(-15.0), tag="aside_ping")

    # Subtle crystalline shimmer for standalone Icon Spotlight track overlays (rate-limited, clear of major hits).
    last_icon_ping = -99.0
    for ic in plan.get("icons") or ():
        t_ic = float(ic.get("t", -1.0))
        if not (0.6 < t_ic < t_end - 0.45):
            continue
        if t_ic - last_icon_ping < 3.2:
            continue
        if any(abs(t_ic - at) < 1.2 for at in aside_times):
            continue
        if any(abs(t_ic - st) < 0.55 for st in seam_times):
            continue
        if any(abs(t_ic - float(h["t"])) < 0.32 and int(h.get("tier", 1)) >= 4 for h in hits):
            continue
        last_icon_ping = t_ic
        ic_detail = str(ic.get("title") or ic.get("brand") or ic.get("icon") or "")
        with track.event(at=t_ic, category="event", label="图标徽章", detail=ic_detail, tier=2):
            _add_whoosh_across(track, t_ic, db(-15.5), pre=0.10, post=0.16, bright=True, rng=rng)
            track.add(t_ic, ping(scale.freq(4, 1), 0.48), db(-16.5), tag="icon_ping")

    # Title slam and epic finale (suppressed inside ranking outro windows).
    rk_windows = plan.get("rankingWindows") or ()
    def _in_ranking(t_val):
        return any(float(rw["t0"]) - 0.1 <= t_val <= float(rw["t1"]) + 0.1 for rw in rk_windows)

    first = next((b["at"] for b in music_info["beats"] if b["at"] >= 0.05), 0.05)
    near_fb_open = any(abs(float(fh["t"]) - first) <= 0.30 for fh in fb_hits_all)
    if not _in_ranking(first) and not near_fb_open:
        is_fb_start = any(float(fb.get("t0", 99.0)) <= first <= float(fb.get("tRewind", -1.0)) for fb in fb_windows)
        with track.event(at=first, category="impact", label="闪回开场重击" if is_fb_start else "片头重击",
                         detail="高潮预演" if is_fb_start else "开场标题", tier=4):
            strike(track, {"t": first, "tier": 4, "kind": "event", "dir": "up"}, rng, scale, palette=sfx_palette)
    into_ranking_soon = any(0.0 <= float(rw["t0"]) - t_end <= 2.2 for rw in rk_windows)
    if not _in_ranking(t_end) and not into_ranking_soon:
        rise = min(2.0, max(0.8, t_end - (hits[-1]["t"] if hits else 0) - 0.2))
        with track.event(at=t_end, category="drop", label="终章重击", detail="全片收尾", tier=5, direction="up"):
            fin_key = (plan.get("acts")[-1].get("key") if plan.get("acts") else None) or music_info.get("key")
            _add_cathartic_breakout(track, t_end, Scale(fin_key), rng, key_obj=fin_key, rise_len=min(1.65, rise), gain_db=-0.4)
    if rk_windows:
        fin_key = (plan.get("acts")[-1].get("key") if plan.get("acts") else None) or music_info.get("key")
        fin_scale = Scale(fin_key)
        all_beats = [float(b["at"]) for b in (music_info.get("beats") or ())]
        for rw in rk_windows:
            rw0 = float(rw.get("t0", 0.0))
            rw1 = float(rw.get("t1", 0.0))
            if rw1 - rw0 < 10.0:
                continue
            t_crown_raw = max(rw0 + 4.0, rw1 - 2.45)
            t_crown = t_crown_raw
            if all_beats:
                nearest = min(all_beats, key=lambda bt: abs(bt - t_crown_raw))
                if abs(nearest - t_crown_raw) <= 0.25:
                    t_crown = nearest
            with track.event(at=t_crown, category="drop", label="王者加冕重击", detail="榜首揭晓", tier=4, direction="up"):
                _add_whoosh_across(track, t_crown, db(-10.5), pre=0.22, post=0.30, bright=True, rng=rng, tag="crown_whoosh")
                track.add(t_crown, impact(50.0, 1.05, dark=False, rng=rng, kit_hit="percussive_hit"), db(-6.2), tag="crown_impact")
                track.add(t_crown + 0.02, summit_chime(fin_scale, seconds=1.55, rng=rng), db(-9.5), tag="crown_chime")
    if record is not None or bank is not None:
        ordered = sorted(track.events, key=lambda e: (e["from"], e["at"], -e["tier"]))
        next_pid = 0
        for idx, ev in enumerate(ordered):
            ev["id"] = idx
            for p in ev.get("parts") or ():
                p["pid"] = next_pid
                next_pid += 1
        if bank is not None and sfx_bank_dir is not None:
            bank_root = Path(sfx_bank_dir)
            bank.write(bank_root / BANK_BIN_NAME, bank_root / BANK_INDEX_NAME, ordered)
        for ev in ordered:
            ev.pop("_mixBank", None)
            for p in ev.get("parts") or ():
                p.pop("_bank", None)
        if record is not None:
            record.extend(ordered)
    return track.audio(length), gaps


def duck_envelope(plan, length, gaps):
    """Light, fast-recovering transient sidechain so BGM stays bright, wide, and dominant.

    Aftermath valleys are skipped (stitch.py already fades the outgoing music into a reverb tail).
    """
    env = np.ones(length, dtype=np.float32)
    t_long = np.arange(int(0.32 * RATE)) / RATE
    t_short = np.arange(int(0.18 * RATE)) / RATE
    aftermath_windows = [
        (float(s["t"]) - 0.05, float(s["t"]) + float(s.get("holdDuration") or 2.8))
        for s in (plan.get("musicSeams") or ())
        if _seam_kind(s) == "aftermath"
    ]

    def _in_aftermath(t_val):
        return any(a <= t_val <= b for a, b in aftermath_windows)

    seam_hits = [
        {"t": s["t"], "tier": 4, "kind": "seam", "mood": "climax"}
        for s in (plan.get("musicSeams") or ())
        if _seam_kind(s) != "aftermath"
    ]
    fb_hits_duck = [h for fb in (plan.get("flashbackWindows") or ()) for h in (fb.get("hits") or ())]
    for hit in plan["hits"] + fb_hits_duck + seam_hits + [{"t": plan["tEnd"], "tier": 5, "mood": "climax"}]:
        if _in_aftermath(float(hit["t"])):
            continue
        kind = hit.get("kind")
        mood_mul = MOOD_DUCK.get(hit.get("mood") or "calm", 1.0)
        if kind == "pulse":
            depth = 0.03 * mood_mul
            t = t_short
            decay = 0.06
        elif kind == "cascade":
            pos = max(0, int(hit.get("cascadePos") or 1) - 1)
            depth = min(0.56, (0.38 + 0.035 * pos) * mood_mul)
            c = int(round(float(hit["t"]) * RATE))
            pre = int(round(0.008 * RATE))
            hold = int(round(0.045 * RATE))
            rel = int(round(0.135 * RATE))
            g_min = 1.0 - depth
            s0, s1, s2 = max(0, c - pre), min(length, c + hold), min(length, c + hold + rel)
            if c > s0:
                env[s0:c] = np.minimum(env[s0:c], np.linspace(1.0, g_min, c - s0, dtype=np.float32))
            if s1 > c:
                env[c:s1] = np.minimum(env[c:s1], g_min)
            if s2 > s1:
                env[s1:s2] = np.minimum(env[s1:s2], g_min + (1.0 - g_min) * (np.linspace(0.0, 1.0, s2 - s1, dtype=np.float32) ** 0.85))
            continue
        elif kind == "cascade_finisher":
            depth = min(0.68, 0.58 * mood_mul)
            c = int(round(float(hit["t"]) * RATE))
            pre = int(round(0.065 * RATE))
            hold = int(round(0.105 * RATE))
            rel = int(round(0.280 * RATE))
            g_min = 1.0 - depth
            s0, s1, s2 = max(0, c - pre), min(length, c + hold), min(length, c + hold + rel)
            if c > s0:
                env[s0:c] = np.minimum(env[s0:c], np.linspace(1.0, g_min, c - s0, dtype=np.float32))
            if s1 > c:
                env[c:s1] = np.minimum(env[c:s1], g_min)
            if s2 > s1:
                env[s1:s2] = np.minimum(env[s1:s2], g_min + (1.0 - g_min) * (np.linspace(0.0, 1.0, s2 - s1, dtype=np.float32) ** 0.85))
            continue
        elif kind == "seam":
            depth = 0.22
            t = t_long
            decay = 0.10
        else:
            depth = min(0.24, DUCK[int(hit["tier"])] * mood_mul)
            t = t_long
            decay = 0.11
        shape = 1 - depth * np.minimum(1, t / 0.005) * np.exp(-t / decay)
        start = int(hit["t"] * RATE)
        end = min(length, start + len(shape))
        if end > start:
            env[start:end] = np.minimum(env[start:end], shape[: end - start])
    for a, b in gaps:
        i, j = int(a * RATE), int(b * RATE)
        if j - i > 16 and j <= length:
            fade = np.linspace(1, 0.55, j - i) ** 1.3
            env[i:j] = np.minimum(env[i:j], fade)
    return env


def _aftermath_windows(plan):
    return [
        (float(s["t"]) - 0.05, float(s["t"]) + float(s.get("holdDuration") or 2.8))
        for s in (plan.get("musicSeams") or ())
        if _seam_kind(s) == "aftermath"
    ]


def sub_duck_envelope(plan, length):
    """Surgical <120 Hz BGM sub-bass ducking during combo strikes so studio war-drums & Ping-Boom never phase-clash."""
    env = np.ones(length, dtype=np.float32)
    aftermath_windows = _aftermath_windows(plan)
    fb_hits_sub = [h for fb in (plan.get("flashbackWindows") or ()) for h in (fb.get("hits") or ())]
    for hit in list(plan.get("hits") or ()) + fb_hits_sub:
        kind = hit.get("kind")
        if kind not in ("cascade", "cascade_finisher"):
            continue
        ht = float(hit["t"])
        if any(a <= ht <= b for a, b in aftermath_windows):
            continue
        is_fin = (kind == "cascade_finisher")
        trapezoid_duck(
            env,
            int(round(ht * RATE)),
            int(round((0.020 if is_fin else 0.010) * RATE)),
            int(round((0.480 if is_fin else 0.170) * RATE)),
            int(round((0.180 if is_fin else 0.150) * RATE)),
            0.10,
        )
    return env


def encode_sfx_stem(sfx, output, scratch):
    """Write isolated solo SFX stem to ``output`` (M4A AAC) for timeline audition."""
    from rhythm_env import find_ffmpeg

    solo = soft_clip(sfx * db(0.5))
    raw = Path(scratch) / "hype-sfx.f32"
    solo.astype("<f4").tofile(raw)
    subprocess.run([
        find_ffmpeg(), "-nostdin", "-v", "error", "-y",
        "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw),
        "-map_metadata", "-1",
        "-af", "alimiter=limit=0.95:level=false:latency=1",
        *aac_encoder_args("128k", "160k"), "-movie_timescale", "1000", "-movflags", "+faststart", str(output),
    ], check=True, capture_output=True)


def master(music, plan, music_info, output, scratch, volume=None, *, sfx_palette=DEFAULT_PALETTE,
           sfx_events=None, sfx_stem=None, sfx_peaks_out=None, sfx_bank_dir=None,
           master_alac_out=None, html_aac_out=None):
    """Mix BGM-first audio + cinema SFX, transparently mastered to -10.5 LUFS, write AAC ``output``."""
    length = len(music)
    if volume:
        music = music * envelope_gain(volume, length)[:, None]
    # Smooth cosine tail fade-out across the settled #01 freeze-frame of a closing ranking outro.
    rk_windows = plan.get("rankingWindows") or ()
    total_sec = length / RATE if length > 0 else 0.0
    if rk_windows and total_sec > 2.0:
        last_rw = rk_windows[-1]
        if float(last_rw.get("t1", 0.0)) >= total_sec - 0.25:
            rw_span = max(1.0, float(last_rw["t1"]) - float(last_rw["t0"]))
            fade_sec = min(1.35, max(0.65, rw_span * 0.12))
            fo_n = min(length, int(round(fade_sec * RATE)))
            if fo_n > 16:
                music = music.copy()
                music[-fo_n:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo_n, dtype=np.float32))[:, None]
    sfx, gaps = render_sfx(
        plan, music_info, length, sfx_palette=sfx_palette,
        record=sfx_events, sfx_bank_dir=sfx_bank_dir,
    )
    if sfx_peaks_out is not None and len(sfx):
        sfx_peaks_out.extend(waveform_peaks(sfx, bins=900))
    duck = duck_envelope(plan, length, gaps)
    sub_duck = sub_duck_envelope(plan, length)
    if sfx_stem is not None:
        # Overlap solo SFX AAC encoding with main mix mastering to hide ~1.4s latency!
        with ThreadPoolExecutor(max_workers=1) as pool:
            stem_fut = pool.submit(encode_sfx_stem, sfx, sfx_stem, scratch)
            report = _finalize_mix(music, sfx, duck, gaps, output, scratch, sub_duck=sub_duck,
                                   master_alac_out=master_alac_out, html_aac_out=html_aac_out)
            stem_fut.result()
    else:
        report = _finalize_mix(music, sfx, duck, gaps, output, scratch, sub_duck=sub_duck,
                               master_alac_out=master_alac_out, html_aac_out=html_aac_out)
    report["sfxPalette"] = sfx_palette
    return report


def _finalize_mix(music, sfx, duck, gaps, output, scratch, sub_duck=None, master_alac_out=None, html_aac_out=None):
    # BGM leads clearly at 0 dB while cinema impacts & combos punch right over BGM & metronome at +0.5 dB!
    if sub_duck is not None and float(np.min(sub_duck)) < 0.99:
        music_sub = biquad_lowpass(music, 120.0, q=0.707)
        music_rest = music - music_sub
        music_ducked = music_rest * duck[:, None] + music_sub * (duck * sub_duck)[:, None]
    else:
        music_ducked = music * duck[:, None]
    mix = soft_clip(music_ducked + sfx * db(0.5), knee=0.88, headroom=0.11)
    measured_lufs = measure_lufs(mix, rate=RATE)
    adj_db = float(np.clip(-10.5 - measured_lufs, -14.0, 14.0))
    raw = Path(scratch) / "hype-mix.f32"
    mix.astype("<f4").tofile(raw)
    # Single-pass transparent mastering glue + linear BS.1770 loudness gain + zero-latency -1 dBTP limiter (~7x faster than 2-pass loudnorm!).
    chain = (
        f"acompressor=threshold=0.72:ratio=1.3:attack=15:release=90:makeup=1.0,"
        f"volume={adj_db:.3f}dB,alimiter=limit=0.891:level=false:latency=1,aresample={RATE}"
    )
    extra_outputs = []
    if html_aac_out is not None:
        extra_outputs.append(("a_web", [*html_aac_encoder_args()], html_aac_out))
    if master_alac_out is not None:
        extra_outputs.append(("a_alac", ["-c:a", "alac"], master_alac_out))

    if extra_outputs:
        from rhythm_env import find_ffmpeg

        labels = ["a_aac"] + [lbl for lbl, _, _ in extra_outputs]
        split_expr = f"[0:a]{chain},asplit={len(labels)}" + "".join(f"[{lbl}]" for lbl in labels)
        cmd = [
            find_ffmpeg(), "-nostdin", "-v", "error", "-y",
            "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw),
            "-filter_complex", split_expr,
            "-map", "[a_aac]", "-map_metadata", "-1",
            *aac_encoder_args("320k", "320k"), "-movie_timescale", "1000", "-movflags", "+faststart", str(output),
        ]
        for lbl, codec_args, dest in extra_outputs:
            cmd.extend([
                "-map", f"[{lbl}]", "-map_metadata", "-1",
                *codec_args, "-movie_timescale", "1000", "-movflags", "+faststart", str(dest),
            ])
        subprocess.run(cmd, check=True, capture_output=True)
    else:
        from rhythm_env import find_ffmpeg

        subprocess.run([
            find_ffmpeg(), "-nostdin", "-v", "error", "-y",
            "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw),
            "-map_metadata", "-1",
            "-af", chain, *aac_encoder_args("320k", "320k"), "-movie_timescale", "1000", "-movflags", "+faststart", str(output),
        ], check=True, capture_output=True)
    return {"loudness": round(measured_lufs, 2), "target": -10.5, "gaps": len(gaps), "bitrate": "320k"}


def _fade_clip(arr, fade_in_s=0.02, fade_out_s=0.25):
    return apply_fades(arr, fade_in_s=fade_in_s, fade_out_s=fade_out_s)


class _ScaledTrack:
    """Zero-copy wrapper that scales every ``add()`` into an underlying ``Track``."""

    def __init__(self, inner, scale):
        self._inner = inner
        self._scale = float(scale)

    def event(self, **kwargs):
        return self._inner.event(**kwargs)

    def add(self, at, signal, gain=1.0, pan=0.0, tag=None, parts=None):
        scaled_parts = None
        if parts:
            scaled_parts = [(arr, g * self._scale, p, t_name) for arr, g, p, t_name in parts]
        self._inner.add(at, signal, gain * self._scale, pan, tag=tag, parts=scaled_parts)


def _add_cinema_bridge(track, gaps, seam, rng, idx=0, *, palette=DEFAULT_PALETTE, braam_budget=None):
    """Dispatch seam audio transition by emotional ``seam['kind']``."""
    kind = _seam_kind(seam)
    if seam.get("intoRanking"):
        _seam_into_ranking(track, gaps, seam, rng, idx=idx)
    elif kind == "aftermath":
        _seam_aftermath(track, seam, rng, idx=idx)
    elif kind == "ignite":
        _seam_ignite(track, gaps, seam, rng, idx=idx, braam_budget=braam_budget)
    elif kind == "rewind":
        _seam_rewind(track, gaps, seam, rng, idx=idx)
    else:
        _seam_pivot(track, seam, rng, idx=idx)
