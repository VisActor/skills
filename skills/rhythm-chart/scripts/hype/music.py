"""Thin hype-engine facade over the decoupled ``rhythm_music`` analyzer."""

import numpy as np
from rhythm_music import (
    INTENSITY_STEP,
    NOTE_NAMES,
    RATE,
    analyze_audio,
    estimate_key,
    has_structural_analysis,
    onset_envelope,
)
from rhythm_music import (
    decode_audio as decode,
)


def _reuse_precomputed(rhythm, duration, audio, rate):
    beats = [dict(b) for b in rhythm["beats"]]
    for beat in beats:
        beat.setdefault("down", beat.get("role") in ("downbeat", "climax") or bool(beat.get("accent", False)))
        beat.setdefault("drop", beat.get("turn") == "drop" or beat.get("role") == "climax")
        beat.setdefault("mood", "calm")
    times = np.array([b["at"] for b in beats], dtype=np.float64)
    period = float(rhythm.get("period") or (np.median(np.diff(times)) if len(times) > 2 else 0.5))
    key = rhythm.get("key")
    if key is None and audio is not None and len(audio):
        mono = audio.mean(axis=1) if audio.ndim == 2 else audio
        key = estimate_key(mono, rate)
    intensity = list(rhythm.get("intensity") or [])
    step = float(rhythm.get("intensityStep", INTENSITY_STEP))
    if not intensity and len(times) > 1:
        grid = np.arange(0.0, duration, step)
        hype = np.array([float(b.get("hype", 0.5)) for b in beats], dtype=np.float32)
        curve = np.interp(grid, times, hype)
        curve = np.convolve(curve, np.ones(8) / 8, mode="same") if len(curve) > 8 else curve
        intensity = [round(float(v), 3) for v in curve]
    return {
        "duration": float(duration),
        "period": period,
        "beats": beats,
        "key": key,
        "moodSections": list(rhythm.get("moodSections") or []),
        "turningPoints": list(rhythm.get("turningPoints") or []),
        "intensity": intensity,
        "intensityStep": step,
    }


def analyse(audio, rhythm=None, rate=RATE):
    """Consume precomputed one-pass rhythm analysis when present, else run ``rhythm_music``."""
    duration = (len(audio) / rate) if audio is not None else float((rhythm or {}).get("duration", 0.0))
    if has_structural_analysis(rhythm):
        return _reuse_precomputed(rhythm, duration, audio, rate)
    return analyze_audio(audio, rate, rhythm=rhythm)


__all__ = ["NOTE_NAMES", "RATE", "analyse", "decode", "estimate_key", "onset_envelope"]
