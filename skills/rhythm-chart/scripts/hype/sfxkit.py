"""Curated, pre-trimmed cinema percussion & orchestral glue kit backed by ``assets/sounds/``.

Every one-shot is DC-removed, leading-silence-trimmed, peak-normalized, smoothly faded out,
and cached in memory so combo ladders, aftermath crashes, and ignite impacts stay crisp,
weighty, and zero-overhead across renders.
"""

import subprocess
from functools import lru_cache

import numpy as np

from hype import soundlib
from hype.audio_dsp import RATE, apply_fades, bandpass_fft, resample_audio

ONESHOT_IDS = {
    "battle_drum": "drum/one-shot/battle-drum",
    "percussive_hit": "drum/one-shot/percussive-hit-one-shot",
    "industrial_hit": "drum/one-shot/industrial-hit-one-shot",
    "distortion_hit": "drum/one-shot/distortion-hit-one-shot",
    "punch_kick": "drum/one-shot/punch-kick-one-shot",
    "crunch_snare": "drum/one-shot/crunch-snare-one-shot",
    "crunch_stutter": "drum/one-shot/crunch-hit-stutter-one-shot",
    "dumpster_hit": "drum/one-shot/dumpster-hit-one-shot",
    "timpani_roll": "drum/one-shot/timpani-roll-one-shot",
    "tom_roll_1": "drum/one-shot/tom-roll-1-one-shot",
    "tom_roll_2": "drum/one-shot/tom-roll-2-one-shot",
    "tom_roll_3": "drum/one-shot/tom-roll-3-one-shot",
}

ORCHESTRAL_FAMILIES = {
    "strings_minor": ("transition", "strings-chord", "minor"),
    "low_haunting": ("transition", "low-haunting", "minor"),
    "strain_minor": ("transition", "strain", "minor"),
    "dusk_minor": ("transition", "dusk", "minor"),
}


def _resample_stereo(arr, target_n):
    """Linearly resample stereo ``(N, 2)`` array to ``target_n`` frames."""
    n = len(arr)
    if n == 0 or target_n <= 0:
        return np.zeros((max(0, target_n), 2), dtype=np.float32)
    if n == target_n:
        return arr.astype(np.float32, copy=True)
    res = resample_audio(arr, max(1e-6, (n - 1) / max(1, target_n - 1)))
    if len(res) > target_n:
        return res[:target_n]
    if len(res) < target_n:
        return np.pad(res, ((0, target_n - len(res)), (0, 0)))
    return res


def _clean_clip(arr, *, rate=RATE, trim_threshold=0.03, max_seconds=None, fade_in=0.002, fade_out=0.08, target_peak=0.90):
    """Remove DC offset, trim leading silence, cap duration, fade edges, and peak-normalize."""
    if arr is None or len(arr) == 0:
        return None
    out = arr.astype(np.float32, copy=True)
    if out.ndim == 1:
        out = np.stack([out, out], axis=1)
    # Remove DC offset per channel.
    out -= np.mean(out, axis=0, keepdims=True)
    mono = np.max(np.abs(out), axis=1)
    peak = float(np.max(mono))
    if peak < 1e-5:
        return None
    if trim_threshold > 0:
        above = np.where(mono >= peak * trim_threshold)[0]
        if len(above) > 0:
            start = max(0, int(above[0]) - int(0.002 * rate))
            out = out[start:]
    if max_seconds is not None:
        max_n = max(16, int(round(max_seconds * rate)))
        if len(out) > max_n:
            out = out[:max_n]
    out = apply_fades(out, fade_in_s=fade_in, fade_out_s=fade_out, rate=rate, cosine_out=True)
    peak2 = float(np.max(np.abs(out)))
    if peak2 > 1e-5:
        out *= float(target_peak / peak2)
    return out.astype(np.float32)


@lru_cache(maxsize=64)
def _load_oneshot_cached(name, max_ms, fade_out_ms, rate):
    sid = ONESHOT_IDS.get(name)
    if not sid:
        return None
    try:
        raw = soundlib.load(sid, rate=rate)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    max_s = None if max_ms <= 0 else (max_ms / 1000.0)
    return _clean_clip(raw, rate=rate, trim_threshold=0.03, max_seconds=max_s,
                       fade_in=0.002, fade_out=fade_out_ms / 1000.0)


def get_oneshot(name, *, max_seconds=0.60, fade_out=0.09, rate=RATE):
    """Return a cleaned stereo cinema percussion one-shot (or ``None`` if unavailable)."""
    max_ms = 0 if max_seconds is None else int(round(max_seconds * 1000))
    fo_ms = int(round(fade_out * 1000))
    arr = _load_oneshot_cached(str(name), max_ms, fo_ms, int(rate))
    return None if arr is None else arr.copy()


def _filt_band(x, lo=None, hi=None, order=3, rate=RATE):
    """Zero-phase smooth Butterworth-like FFT bandpass/highpass/lowpass (1D or stereo 2D)."""
    return bandpass_fft(x, float(lo or 0.0), float(hi if hi is not None else rate / 2.0),
                        soft=1.0 / max(1, order), rate=rate)


@lru_cache(maxsize=24)
def _load_stem_raw_cached(sound_id, rate):
    """Decode and cache a full studio stem stereo buffer with DC offset removed."""
    try:
        raw = soundlib.load(sound_id, rate=rate)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    if raw is None or len(raw) < 64:
        return None
    arr = raw.astype(np.float32, copy=True)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    arr -= np.mean(arr, axis=0, keepdims=True)
    return arr


@lru_cache(maxsize=128)
def _slice_studio_cached(sound_id, start_ms, dur_ms, fi_ms, fo_ms, ratio_milli, lp_hz, hp_hz, rms_milli, peak_milli, rate):
    raw = _load_stem_raw_cached(sound_id, rate)
    if raw is None:
        return None
    ratio = ratio_milli / 1000.0
    t_start = start_ms / 1000.0
    dur_s = dur_ms / 1000.0
    s0 = max(0, int(round(t_start * rate)))
    need = int(round(dur_s * max(1.0, ratio) * rate)) + 128
    chunk = raw[s0:min(len(raw), s0 + need)].copy()
    if len(chunk) < 64:
        return None
    if abs(ratio - 1.0) > 1e-3:
        target_len = max(64, int(round(len(chunk) / ratio)))
        chunk = _resample_stereo(chunk, target_len)
    n_out = min(len(chunk), max(64, int(round(dur_s * rate))))
    out = chunk[:n_out].copy()
    if lp_hz > 0 or hp_hz > 0:
        out = _filt_band(out, lo=(hp_hz if hp_hz > 0 else None), hi=(lp_hz if lp_hz > 0 else None), order=3, rate=rate)
    fi = min(n_out // 4, max(2, int(round((fi_ms / 1000.0) * rate))))
    fo = min(n_out // 2, max(12, int(round((fo_ms / 1000.0) * rate))))
    out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    out[-fo:] *= (np.maximum(0.0, np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))) ** 1.5)[:, None]
    out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    if rms_milli > 0:
        rms = float(np.sqrt(np.mean(out ** 2))) + 1e-9
        out *= (rms_milli / 1000.0) / rms
        pk = float(np.max(np.abs(out)))
        if pk > 0.95:
            out = (np.tanh(out / pk * 1.15) / np.tanh(1.15) * 0.95).astype(np.float32)
    else:
        pk = float(np.max(np.abs(out))) + 1e-9
        out *= (peak_milli / 1000.0) / pk
    return out.astype(np.float32)


def slice_studio(sound_id, t_start, dur_s, *, fade_in_ms=1.2, fade_out_ms=45.0, ratio=1.0,
                 lp_hz=None, hp_hz=None, rms_target=None, target_peak=0.92, rate=RATE):
    """Return a cached, millisecond-accurate stereo slice from a verified studio WAV stem."""
    arr = _slice_studio_cached(
        str(sound_id),
        max(0, int(round(float(t_start) * 1000))),
        max(20, int(round(float(dur_s) * 1000))),
        max(1, int(round(float(fade_in_ms)))),
        max(4, int(round(float(fade_out_ms)))),
        max(250, int(round(float(ratio) * 1000))),
        int(round(float(lp_hz))) if lp_hz else 0,
        int(round(float(hp_hz))) if hp_hz else 0,
        int(round(float(rms_target) * 1000)) if rms_target else 0,
        int(round(float(target_peak) * 1000)),
        int(rate),
    )
    return None if arr is None else arr.copy()


def _resolve_key(key_obj=None, *, major_relief=False):
    """Extract canonical ``(tonic, mode)`` and optionally resolve minor keys to their relative Major."""
    tonic = None
    mode = "minor"
    if isinstance(key_obj, dict):
        name = (key_obj.get("name") or "").strip()
        if name:
            tonic = soundlib.normalize_key(name.split()[0])
        if not tonic and "tonic" in key_obj and key_obj["tonic"] is not None:
            tonic = soundlib.CANONICAL_KEYS[int(key_obj["tonic"]) % 12]
        mode = "minor" if key_obj.get("mode") == "minor" else "major"
    elif isinstance(key_obj, str) and key_obj.strip():
        parts = key_obj.strip().split()
        tonic = soundlib.normalize_key(parts[0])
        if len(parts) > 1 and "maj" in parts[1].lower():
            mode = "major"
    if major_relief and tonic and mode == "minor":
        tonic, mode = soundlib.relative_key(tonic, "minor")
    elif major_relief:
        mode = "major"
    return tonic, mode


def get_ping_boom_sub(key_obj=None, *, dur_s=1.55, lp_hz=185.0, rate=RATE):
    """Return a key-matched Hollywood studio Ping-Boom sub-impact slice (starting cleanly at 2.999s)."""
    tonic, mode = _resolve_key(key_obj, major_relief=False)
    sid = None
    try:
        entry = soundlib.pick("transition", tonic, mode, family="ping-boom", seed=0)
        if entry is not None:
            sid = entry.id
    except (OSError, ValueError):
        sid = None
    for cand in (sid, "transition/ping-boom/Bb", "transition/ping-boom/E"):
        if not cand:
            continue
        arr = slice_studio(cand, 2.999, dur_s, fade_in_ms=1.5, fade_out_ms=450.0,
                           lp_hz=lp_hz, target_peak=0.92, rate=rate)
        if arr is not None:
            return arr
    return None


def get_ping_boom_full(key_obj=None, *, pre_s=0.38, post_s=2.10, major_relief=True, rate=RATE):
    """Return full-spectrum studio Ping-Boom sliced around its 3.000s apex (built-in harmonic swell -> crystal ping + boom)."""
    tonic, mode = _resolve_key(key_obj, major_relief=major_relief)
    sid = None
    try:
        entry = soundlib.pick("transition", tonic, mode, family="ping-boom", seed=0)
        if entry is not None:
            sid = entry.id
    except (OSError, ValueError):
        sid = None
    pre_s = float(np.clip(pre_s, 0.0, 0.75))
    t_start = max(0.0, 3.000 - pre_s)
    dur_s = pre_s + max(0.35, float(post_s))
    fi_ms = 35.0 if pre_s >= 0.06 else 1.2
    for cand in (sid, "transition/ping-boom/Bb", "transition/ping-boom/C"):
        if not cand:
            continue
        arr = slice_studio(cand, t_start, dur_s, fade_in_ms=fi_ms, fade_out_ms=560.0,
                           lp_hz=None, hp_hz=32.0, target_peak=0.92, rate=rate)
        if arr is not None:
            return arr
    return None


def get_piano_ping(key_obj=None, *, dur_s=2.40, major_relief=True, hp_hz=175.0, rate=RATE):
    """Return a crystalline concert grand Piano Ping in key (relative Major when ``major_relief=True``)."""
    tonic, mode = _resolve_key(key_obj, major_relief=major_relief)
    sid = None
    try:
        entry = soundlib.pick("transition", tonic, mode, family="piano-ping", seed=0)
        if entry is not None:
            sid = entry.id
    except (OSError, ValueError):
        sid = None
    fallbacks = [f"transition/piano-pings/{tonic}"] if tonic else []
    for cand in (sid, *fallbacks, "transition/piano-pings/Bb", "transition/piano-pings/C"):
        if not cand:
            continue
        arr = slice_studio(cand, 0.000, dur_s, fade_in_ms=1.0, fade_out_ms=620.0,
                           hp_hz=hp_hz, target_peak=0.92, rate=rate)
        if arr is not None:
            return arr
    return None


@lru_cache(maxsize=24)
def _load_reverse_piano_cached(tonic, mode, dur_ms, rate):
    sid = None
    try:
        entry = soundlib.pick("transition", tonic, mode, family="reverse-piano", seed=0)
        if entry is not None:
            sid = entry.id
    except (OSError, ValueError):
        sid = None
    raw = None
    for cand in (sid, f"transition/reverse-piano/{tonic}" if tonic else None, "transition/reverse-piano/Bb", "transition/reverse-piano/C"):
        if not cand:
            continue
        raw = _load_stem_raw_cached(cand, rate)
        if raw is not None and len(raw) > int(1.2 * rate):
            break
    if raw is None or len(raw) < int(0.8 * rate):
        return None
    # Locate the exact crescendo crest (~3.18s in Reverse Piano stems) so the riser peaks right at t!
    mono_sq = np.mean(raw ** 2, axis=1)
    win = max(64, int(0.045 * rate))
    env_rms = np.convolve(mono_sq, np.ones(win, dtype=np.float32) / win, mode="same")
    s_lo = min(len(raw) - 1, int(0.8 * rate))
    s_hi = min(len(raw), int(4.5 * rate))
    peak_idx = int(s_lo + np.argmax(env_rms[s_lo:s_hi])) if s_hi > s_lo else int(np.argmax(env_rms))
    n_want = max(128, int(round((dur_ms / 1000.0) * rate)))
    if peak_idx >= n_want:
        chunk = raw[peak_idx - n_want:peak_idx].copy()
    else:
        chunk = _resample_stereo(raw[:max(64, peak_idx)], n_want)
    chunk = _filt_band(chunk, lo=165.0, hi=14500.0, order=3, rate=rate)
    u = np.linspace(0.0, 1.0, len(chunk), dtype=np.float32)
    shape = 0.08 + 0.92 * (u ** 1.45)
    fi = min(len(chunk) // 3, max(8, int(0.09 * rate)))
    shape[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    cut = min(len(chunk) // 10, max(4, int(0.005 * rate)))
    shape[-cut:] *= np.linspace(1.0, 0.22, cut, dtype=np.float32)
    chunk *= shape[:, None]
    chunk = np.nan_to_num(chunk, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    pk = float(np.max(np.abs(chunk)))
    if pk < 1e-5:
        return None
    chunk *= 0.90 / pk
    return chunk.astype(np.float32)


def get_reverse_piano_riser(key_obj=None, *, seconds=1.50, major_relief=True, rate=RATE):
    """Return a harmonic Reverse Piano riser sliced to crest cleanly at its exact sample end."""
    tonic, mode = _resolve_key(key_obj, major_relief=major_relief)
    arr = _load_reverse_piano_cached(tonic, mode, max(250, int(round(float(seconds) * 1000))), int(rate))
    return None if arr is None else arr.copy()


@lru_cache(maxsize=24)
def _load_cathartic_bloom_cached(tonic, dur_ms, rate):
    dur_s = dur_ms / 1000.0
    n_out = max(128, int(round(dur_s * rate)))
    out = np.zeros((n_out, 2), dtype=np.float32)
    has_layer = False
    for role, fam, t0, gain, hp in (
        ("transition", "gentle", 1.15, 0.78, 155.0),
        ("sting", "high-string-harmonics", 0.30, 0.46, 420.0),
    ):
        sid = None
        try:
            entry = soundlib.pick(role, tonic, "major", family=fam, seed=0)
            if entry is not None:
                sid = entry.id
        except (OSError, ValueError):
            sid = None
        if not sid:
            continue
        sl = slice_studio(sid, t0, dur_s, fade_in_ms=55.0, fade_out_ms=780.0,
                          hp_hz=hp, target_peak=0.88, rate=rate)
        if sl is not None and len(sl) > 64:
            m = min(n_out, len(sl))
            out[:m] += gain * sl[:m]
            has_layer = True
    if not has_layer:
        return None
    pk = float(np.max(np.abs(out)))
    if pk < 1e-5:
        return None
    out *= 0.88 / pk
    return out.astype(np.float32)


def get_cathartic_bloom(key_obj=None, *, dur_s=2.55, rate=RATE):
    """Return a warm, weightless Major-key relief bloom (Gentle Major pad + High String Harmonics)."""
    tonic, _ = _resolve_key(key_obj, major_relief=True)
    arr = _load_cathartic_bloom_cached(tonic, max(400, int(round(float(dur_s) * 1000))), int(rate))
    return None if arr is None else arr.copy()


@lru_cache(maxsize=16)
def _load_reverse_cymbal_cached(dur_ms, rate):
    """Genuine studio reverse-air swish: ambient-reverse-groove + reversed orchestral concert-hall tail."""
    target_n = max(64, int(round((dur_ms / 1000.0) * rate)))
    sw1 = _load_stem_raw_cached("drum/120-bpm/ambient-reverse-groove", rate)
    sw2 = _load_stem_raw_cached("drum/120-bpm/suspenseful-orchestral-drums", rate)
    if sw1 is None and sw2 is None:
        return None
    out = np.zeros((target_n, 2), dtype=np.float32)
    if sw1 is not None:
        s0, s1 = int(round(2.460 * rate)), int(round(2.785 * rate))
        if s1 > s0 + 32 and s1 <= len(sw1):
            p1 = _resample_stereo(sw1[s0:s1], target_n)
            p1 = _filt_band(p1, lo=1800.0, hi=16500.0, order=3, rate=rate)
            p1 /= (float(np.max(np.abs(p1))) + 1e-9)
            out += 0.76 * p1
    if sw2 is not None:
        t0, t1 = int(round(0.220 * rate)), int(round(0.820 * rate))
        if t1 > t0 + 32 and t1 <= len(sw2):
            p2 = _resample_stereo(sw2[t0:t1][::-1].copy(), target_n)
            p2 = _filt_band(p2, lo=1500.0, hi=16000.0, order=3, rate=rate)
            p2 /= (float(np.max(np.abs(p2))) + 1e-9)
            out += 0.44 * p2
    u = np.linspace(0.0, 1.0, target_n, dtype=np.float32)
    env = (0.10 + 0.90 * (u ** 1.85))
    cut = min(target_n // 10, max(2, int(0.003 * rate)))
    env[-cut:] *= np.linspace(1.0, 0.35, cut, dtype=np.float32)
    out *= env[:, None]
    out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    peak = float(np.max(np.abs(out)))
    if peak < 1e-5:
        return None
    out *= 0.90 / peak
    return out.astype(np.float32)


def get_reverse_cymbal(seconds=0.55, *, rate=RATE):
    """Return a clean reverse cymbal swell ending right at its peak (``seconds`` long)."""
    dur_ms = max(120, int(round(seconds * 1000)))
    arr = _load_reverse_cymbal_cached(dur_ms, int(rate))
    return None if arr is None else arr.copy()


@lru_cache(maxsize=48)
def _load_orchestral_cached(kind, tonic, mode, dur_ms, fade_in_ms, fade_out_ms, seed, rate):
    spec = ORCHESTRAL_FAMILIES.get(kind)
    if not spec:
        return None
    role, family, pref_mode = spec
    eff_mode = pref_mode or mode or "minor"
    try:
        entry = soundlib.pick(role, tonic, eff_mode, family=family, seed=seed)
        if entry is None:
            return None
        # Decode extra seconds up front so trimming leading silence still leaves full duration.
        raw = soundlib.load(entry, rate=rate, seconds=(dur_ms / 1000.0) + 3.2)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    return _clean_clip(
        raw, rate=rate, trim_threshold=0.035, max_seconds=dur_ms / 1000.0,
        fade_in=fade_in_ms / 1000.0, fade_out=fade_out_ms / 1000.0, target_peak=0.86,
    )


def get_orchestral_glue(kind, key_obj=None, *, seconds=2.8, fade_in=0.04, fade_out=0.55, seed=0, rate=RATE):
    """Return key-matched orchestral glue (e.g. ``strings_minor``, ``low_haunting``)."""
    tonic, mode = _resolve_key(key_obj, major_relief=False)
    arr = _load_orchestral_cached(
        str(kind), tonic, mode,
        max(200, int(round(seconds * 1000))),
        max(5, int(round(fade_in * 1000))),
        max(20, int(round(fade_out * 1000))),
        int(seed), int(rate),
    )
    return None if arr is None else arr.copy()
