"""Shared pure-NumPy audio DSP, loudness metering, and mastering helpers for hype."""

import math
import subprocess
import sys
from functools import lru_cache

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

RATE = 44100


@lru_cache(maxsize=1)
def _has_aac_at():
    if sys.platform != "darwin":
        return False
    try:
        from rhythm_env import find_ffmpeg

        res = subprocess.run(
            [
                find_ffmpeg(), "-nostdin", "-v", "error",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.05",
                "-c:a", "aac_at", "-b:a", "112k", "-f", "mp4",
                "-movflags", "frag_keyframe+empty_moov", "-",
            ],
            capture_output=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


@lru_cache(maxsize=1)
def _has_he_aac_at():
    if sys.platform != "darwin":
        return False
    try:
        from rhythm_env import find_ffmpeg

        res = subprocess.run(
            [
                find_ffmpeg(), "-nostdin", "-v", "error",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.05",
                "-c:a", "aac_at", "-profile:a", "4", "-b:a", "68k", "-f", "mp4",
                "-movflags", "frag_keyframe+empty_moov", "-",
            ],
            capture_output=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


def aac_encoder_args(bitrate_at="112k", bitrate_native="128k"):
    """Prefer Apple AudioToolbox ``aac_at`` on macOS (higher quality at lower bitrate), else FFmpeg ``aac``."""
    if _has_aac_at():
        return ("-c:a", "aac_at", "-b:a", bitrate_at)
    return ("-c:a", "aac", "-b:a", bitrate_native)


def html_aac_encoder_args():
    """Crisp offline HTML soundtrack encoder: 160k AAC-LC (full 20 kHz bandwidth, zero HE-AAC SBR dullness)."""
    return aac_encoder_args("160k", "160k")


def db(value):
    return 10.0 ** (float(value) / 20.0)


def envelope_gain(points, length):
    """Linear gain per sample from the workbench volume curve ([[0..1, 0..1], ...])."""
    if not points:
        return np.ones(length, dtype=np.float32)
    xs = np.array([p[0] for p in points], dtype=float) * max(1, length - 1)
    ys = np.array([p[1] for p in points], dtype=float)
    return np.interp(np.arange(length), xs, ys).astype(np.float32)


def soft_clip(arr, knee=0.85, headroom=0.14):
    """Sanitize NaNs and gently tanh-compress peaks above ``knee`` while keeping linear core clean."""
    clean = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32, copy=False)
    abs_m = np.abs(clean)
    over = abs_m > knee
    if np.any(over):
        clean = np.where(
            over,
            np.sign(clean) * (knee + headroom * np.tanh((abs_m - knee) / headroom)),
            clean,
        ).astype(np.float32)
    return clean


def waveform_peaks(samples, bins=900):
    """Return compact 0..100 mono peak envelope for NLE timeline tracks (vectorized O(N))."""
    if samples is None or len(samples) == 0:
        return []
    mono = np.max(np.abs(samples), axis=1) if samples.ndim == 2 else np.abs(samples)
    n = len(mono)
    count = min(int(bins), n)
    if count <= 0:
        return []
    edges = np.linspace(0, n, count + 1, dtype=np.int64)
    starts = edges[:-1]
    peaks = np.maximum.reduceat(mono, starts)
    top = float(np.max(peaks)) or 1.0
    scaled = np.round(np.minimum(1.0, peaks / top) * 100.0).astype(np.int32)
    return scaled.tolist()


def apply_fades(arr, fade_in_s=0.02, fade_out_s=0.25, *, rate=RATE, cosine_out=False):
    """Apply smooth edge fades to a 1D or 2D float32 audio array (returns a copy)."""
    n = len(arr)
    if n < 8:
        return arr
    out = np.asarray(arr, dtype=np.float32).copy()
    fi = min(n // 2, int(fade_in_s * rate))
    fo = min(n // 2, int(fade_out_s * rate))
    is_2d = out.ndim == 2
    if fi > 1:
        ramp = np.linspace(0.0, 1.0, fi, dtype=np.float32)
        out[:fi] *= ramp[:, None] if is_2d else ramp
    if fo > 1:
        ramp = (
            np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))
            if cosine_out
            else np.linspace(1.0, 0.0, fo, dtype=np.float32)
        )
        out[-fo:] *= ramp[:, None] if is_2d else ramp
    return out


def resample_audio(x, ratio):
    """Play ``x`` ``ratio`` times faster (pitch up when ratio > 1). Handles mono & stereo."""
    if abs(ratio - 1.0) < 1e-4 or len(x) < 2:
        return x
    positions = np.arange(0, len(x) - 1, ratio)
    idx = np.arange(len(x))
    if x.ndim == 2:
        return np.stack([np.interp(positions, idx, x[:, c]) for c in range(x.shape[1])], axis=1).astype(np.float32)
    return np.interp(positions, idx, x).astype(np.float32)


def bandpass_fft(x, lo, hi, soft=0.25, rate=RATE):
    """Smooth Butterworth-shaped frequency-domain bandpass (handles 1D mono or 2D stereo)."""
    if not len(x):
        return x
    arr = np.asarray(x, dtype=np.float32)
    n = len(arr)
    size = 1 << int(math.ceil(math.log2(max(16, n * 2))))
    freqs = np.fft.rfftfreq(size, 1.0 / rate)
    mask = np.ones_like(freqs)
    if lo > 0:
        mask *= 1.0 / (1.0 + (lo / np.maximum(freqs, 1.0)) ** (2.0 / soft))
    if hi < rate / 2.0:
        mask *= 1.0 / (1.0 + (freqs / hi) ** (2.0 / soft))
    if arr.ndim == 2:
        spec = np.fft.rfft(arr, size, axis=0)
        return np.fft.irfft(spec * mask[:, None], size, axis=0)[:n].astype(np.float32)
    return np.fft.irfft(np.fft.rfft(arr, size) * mask, size)[:n].astype(np.float32)


def _apply_tf_overlap_add(work, H, block):
    """Apply precomputed complex transfer function ``H`` (fft_n = 2*block) to 2D ``work`` via contiguous OLA."""
    fft_n = block * 2
    n, ch = work.shape
    n_blk = (n + block - 1) // block
    pad = n_blk * block - n
    xp = np.pad(work, ((0, pad), (0, 0))) if pad else work
    frames = np.ascontiguousarray(xp.T, dtype=np.float32).reshape(ch, n_blk, block)
    spec = np.fft.rfft(frames, n=fft_n, axis=-1)
    spec *= H[None, None, :]
    filt = np.fft.irfft(spec, n=fft_n, axis=-1)
    out_t = np.zeros((ch, n_blk * block + block), dtype=np.float32)
    out_t[:, :n_blk * block] = filt[:, :, :block].reshape(ch, -1)
    out_t[:, block:n_blk * block + block] += filt[:, :, block:].reshape(ch, -1)
    return np.ascontiguousarray(out_t[:, :n].T)


@lru_cache(maxsize=64)
def _fft_z_grid(fft_n, rate):
    freqs = np.fft.rfftfreq(fft_n, 1.0 / rate)
    z1 = np.exp(-1j * 2.0 * np.pi * freqs / rate).astype(np.complex64)
    return z1, (z1 * z1).astype(np.complex64)


@lru_cache(maxsize=16)
def _k_weight_tf(rate, block=32768):
    """Exact ITU-R BS.1770-4 K-weighting Stage 1 (high-shelf) + Stage 2 (RLB high-pass) transfer function."""
    z1, z2 = _fft_z_grid(block * 2, rate)
    # Stage 1: pre-filter high shelf (+4 dB above ~1681.97 Hz)
    db_g, q1, f0_1 = 3.999843853973347, 0.7071752369554196, 1681.974450955533
    K1 = math.tan(math.pi * f0_1 / rate)
    Vh = 10.0 ** (db_g / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0_1 = 1.0 + K1 / q1 + K1 * K1
    b1 = ((Vh + Vb * K1 / q1 + K1 * K1) / a0_1, 2.0 * (K1 * K1 - Vh) / a0_1, (Vh - Vb * K1 / q1 + K1 * K1) / a0_1)
    a1 = (1.0, 2.0 * (K1 * K1 - 1.0) / a0_1, (1.0 - K1 / q1 + K1 * K1) / a0_1)
    # Stage 2: RLB high-pass (~38.135 Hz)
    q2, f0_2 = 0.5003270373238773, 38.13547087602444
    K2 = math.tan(math.pi * f0_2 / rate)
    a0_2 = 1.0 + K2 / q2 + K2 * K2
    b2 = (1.0, -2.0, 1.0)
    a2 = (1.0, 2.0 * (K2 * K2 - 1.0) / a0_2, (1.0 - K2 / q2 + K2 * K2) / a0_2)
    H1 = (b1[0] + b1[1] * z1 + b1[2] * z2) / (a1[0] + a1[1] * z1 + a1[2] * z2)
    H2 = (b2[0] + b2[1] * z1 + b2[2] * z2) / (a2[0] + a2[1] * z1 + a2[2] * z2)
    return (H1 * H2).astype(np.complex64)


def biquad_lowpass(x, fc_curve, q=0.707, rate=RATE):
    """Smooth constant or time-varying RBJ 2nd-order low-pass filter (batched OLA, zero comb notches).

    ``x`` may be 1D ``(N,)`` or stereo 2D ``(N, 2)``. ``fc_curve`` may be a scalar cutoff Hz
    or a 1D array of length ``N`` giving per-sample cutoff frequency in Hz.
    """
    arr = np.asarray(x, dtype=np.float32)
    n = len(arr)
    if n < 8:
        return arr.copy()
    is_mono = arr.ndim == 1
    work = arr[:, None] if is_mono else arr
    q_safe = max(0.25, float(q))

    if np.ndim(fc_curve) == 0:
        fc = float(np.clip(float(fc_curve), 40.0, rate * 0.47))
        w0 = 2.0 * math.pi * fc / rate
        cw = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * q_safe)
        b0 = (1.0 - cw) * 0.5
        b1 = 1.0 - cw
        a0 = 1.0 + alpha
        a1 = -2.0 * cw
        a2 = 1.0 - alpha
        if n <= 32768:
            fft_n = 1 << int(math.ceil(math.log2(max(256, n + 1024))))
            z1, z2 = _fft_z_grid(fft_n, rate)
            H = ((b0 + b1 * z1 + b0 * z2) / (a0 + a1 * z1 + a2 * z2)).astype(np.complex64)
            spec = np.fft.rfft(work, n=fft_n, axis=0)
            res = np.fft.irfft(spec * H[:, None], n=fft_n, axis=0)[:n].astype(np.float32)
        else:
            # Batched 32k-block OLA avoids multi-hundred-MB full-track FFT allocations.
            block = 32768
            z1, z2 = _fft_z_grid(block * 2, rate)
            H = ((b0 + b1 * z1 + b0 * z2) / (a0 + a1 * z1 + a2 * z2)).astype(np.complex64)
            res = _apply_tf_overlap_add(work, H, block)
        return res[:, 0] if is_mono else res

    fc_arr = np.asarray(fc_curve, dtype=np.float64)
    if len(fc_arr) != n:
        fc_arr = np.interp(np.linspace(0.0, 1.0, n), np.linspace(0.0, 1.0, len(fc_arr)), fc_arr)
    fc_arr = np.clip(fc_arr, 40.0, rate * 0.47)

    # Vectorized batched Hann STFT overlap-add (single 2D rfft/irfft across all frames!).
    block = 1024
    hop = block // 2
    fft_n = 2048
    win = np.hanning(block).astype(np.float32)
    z1, z2 = _fft_z_grid(fft_n, rate)

    starts = np.arange(0, n, hop, dtype=np.int64)
    mids = np.minimum(n - 1, starts + hop)
    w0 = (2.0 * math.pi / rate) * fc_arr[mids]
    cw = np.cos(w0)
    alpha = np.sin(w0) / (2.0 * q_safe)
    b0 = ((1.0 - cw) * 0.5).astype(np.float32)[:, None]
    b1 = (1.0 - cw).astype(np.float32)[:, None]
    a0 = (1.0 + alpha).astype(np.float32)[:, None]
    a1 = (-2.0 * cw).astype(np.float32)[:, None]
    a2 = (1.0 - alpha).astype(np.float32)[:, None]
    H = ((b0 + b1 * z1[None, :] + b0 * z2[None, :]) / (a0 + a1 * z1[None, :] + a2 * z2[None, :])).astype(np.complex64)

    need_len = int(starts[-1]) + block
    pad_in = np.zeros((need_len, work.shape[1]), dtype=np.float32)
    pad_in[:n] = work
    # Shape (n_frames, block, ch) via zero-copy strided view
    frames = sliding_window_view(pad_in, block, axis=0)[::hop].transpose(0, 2, 1) * win[None, :, None]
    spec = np.fft.rfft(frames, n=fft_n, axis=1)
    filt = np.fft.irfft(spec * H[:, :, None], n=fft_n, axis=1).astype(np.float32)

    out_len = int(starts[-1]) + fft_n
    out = np.zeros((out_len, work.shape[1]), dtype=np.float32)
    w_acc = np.zeros(out_len, dtype=np.float32)
    # Accumulate 4 non-overlapping phases (since fft_n = 4 * hop) in vectorized reshape slices!
    for phase in range(4):
        idx = starts[phase::4]
        if len(idx) == 0:
            continue
        p0 = int(idx[0])
        p1 = p0 + len(idx) * fft_n
        out[p0:p1] += filt[phase::4].reshape(-1, work.shape[1])
    for phase in range(2):
        idx = starts[phase::2]
        if len(idx) == 0:
            continue
        p0 = int(idx[0])
        p1 = p0 + len(idx) * block
        w_acc[p0:p1] += np.tile(win, len(idx))

    norm = np.maximum(w_acc[:n], 0.5)
    res = (out[:n] / norm[:, None]).astype(np.float32)
    return res[:, 0] if is_mono else res


def measure_lufs(samples, rate=RATE):
    """Fast pure-NumPy ITU-R BS.1770-4 integrated LUFS meter (~0.15 dB vs FFmpeg loudnorm, zero I/O)."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr[:, None]
    n = len(arr)
    blk_n = int(round(0.4 * rate))
    if n < blk_n:
        rms = float(np.sqrt(np.mean(arr.astype(np.float64) ** 2) + 1e-12))
        return max(-60.0, 20.0 * math.log10(rms + 1e-12) - 0.691)
    block = 32768
    H = _k_weight_tf(rate, block)
    kw = _apply_tf_overlap_add(arr, H, block)
    hop = max(1, int(round(0.1 * rate)))
    sq = np.sum(kw.astype(np.float64) ** 2, axis=1)
    cs = np.empty(n + 1, dtype=np.float64)
    cs[0] = 0.0
    np.cumsum(sq, out=cs[1:])
    starts = np.arange(0, n - blk_n + 1, hop, dtype=np.int64)
    z_blocks = (cs[starts + blk_n] - cs[starts]) / float(blk_n)
    l_blocks = -0.691 + 10.0 * np.log10(np.maximum(z_blocks, 1e-15))
    mask1 = l_blocks > -70.0
    if not np.any(mask1):
        rms = float(np.sqrt(np.mean(arr.astype(np.float64) ** 2) + 1e-12))
        return max(-60.0, 20.0 * math.log10(rms + 1e-12) - 0.691)
    g1 = -0.691 + 10.0 * math.log10(float(np.mean(z_blocks[mask1])))
    mask2 = mask1 & (l_blocks > g1 - 10.0)
    if not np.any(mask2):
        return max(-60.0, g1)
    val = -0.691 + 10.0 * math.log10(float(np.mean(z_blocks[mask2])))
    if not math.isfinite(val) or val <= -65.0:
        rms = float(np.sqrt(np.mean(arr.astype(np.float64) ** 2) + 1e-12))
        return max(-60.0, 20.0 * math.log10(rms + 1e-12) - 0.691)
    return float(val)


def parse_key(key_obj):
    """Extract ``(tonic_name, mode)`` from a key metadata dict."""
    if not isinstance(key_obj, dict):
        return None, "major"
    name = key_obj.get("name") or ""
    tonic = name.split()[0] if name else None
    mode = "minor" if key_obj.get("mode") == "minor" else "major"
    return tonic, mode


def trapezoid_duck(env, center, pre, hold, rel, floor):
    """Apply an attack-hold-release ducking trapezoid in-place onto 1D float32 ``env``."""
    length = len(env)
    p0 = max(0, center - pre)
    p1 = min(length, center + hold)
    p2 = min(length, center + hold + rel)
    if center > p0:
        env[p0:center] = np.minimum(env[p0:center], np.linspace(1.0, floor, center - p0, dtype=np.float32))
    if p1 > center:
        env[center:p1] = np.minimum(env[center:p1], floor)
    if p2 > p1:
        env[p1:p2] = np.minimum(env[p1:p2], np.linspace(floor, 1.0, p2 - p1, dtype=np.float32))
