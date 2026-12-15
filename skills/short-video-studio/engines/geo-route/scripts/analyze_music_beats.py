"""Measure transient onsets and regularized BPM beat grid from a local track."""

import argparse
import array
import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path


def estimate_beat_grid(flux, hop_sec, offset, start, duration_sec):
    """Estimate dominant BPM (70-160) and phase via autocorrelation of energy flux."""
    n = len(flux)
    min_lag = max(1, int(round(60.0 / (160.0 * hop_sec))))
    max_lag = min(n // 3, int(round(60.0 / (70.0 * hop_sec))))
    if max_lag <= min_lag:
        return None, None, []
    best_lag, best_score = min_lag, -1.0
    for lag in range(min_lag, max_lag + 1):
        s1 = sum(flux[i] * flux[i + lag] for i in range(n - lag))
        s2 = sum(flux[i] * flux[i + 2 * lag] for i in range(n - 2 * lag)) if 2 * lag < n else 0.0
        score = s1 + 0.5 * s2
        if score > best_score:
            best_score, best_lag = score, lag
    period = best_lag * hop_sec
    bpm = round(60.0 / period, 1)
    best_phase, best_p_score = 0, -1.0
    for phase in range(best_lag):
        ps = sum(flux[i] for i in range(phase, n, best_lag))
        if ps > best_p_score:
            best_p_score, best_phase = ps, phase
    grid = []
    idx = best_phase
    while idx < n:
        t = (idx + 1) * hop_sec
        if t <= duration_sec:
            lo, hi = max(0, idx - 3), min(n, idx + 4)
            local_strength = max(flux[lo:hi]) if hi > lo else 0.0
            grid.append(
                {
                    "sourceSeconds": round(offset + t, 4),
                    "timelineSeconds": round(start + t, 4),
                    "strength": round(local_strength, 4),
                    "grid": True,
                }
            )
        idx += best_lag
    return bpm, round(period, 4), grid


def analyze(file, offset=0, duration=None, start=0):
    file = Path(file).resolve()
    ff = shutil.which("ffmpeg")
    if not ff:
        raise ValueError("ffmpeg is required to decode the actual music file")
    if not file.is_file() or offset < 0 or start < 0 or (duration is not None and duration <= 0):
        raise ValueError("Use a real audio file and a positive selected interval")
    cmd = [ff, "-v", "error", "-ss", str(offset), "-i", str(file)]
    if duration is not None:
        cmd += ["-t", str(duration)]
    raw = subprocess.check_output(
        cmd + ["-vn", "-ac", "1", "-ar", "11025", "-f", "f32le", "pipe:1"]
    )
    samples = array.array("f")
    samples.frombytes(raw)
    hop = 110
    hop_sec = hop / 11025.0
    energy = [
        sum(x * x for x in samples[i : i + hop]) / len(samples[i : i + hop])
        for i in range(0, len(samples), hop)
    ]
    if len(energy) < 3:
        raise ValueError("Audio interval is too short to analyze")
    flux = [
        max(0.0, math.log1p(5000 * energy[i]) - math.log1p(5000 * energy[i - 1]))
        for i in range(1, len(energy))
    ]
    candidates = []
    for i in range(2, len(flux) - 2):
        local = flux[max(0, i - 20) : min(len(flux), i + 21)]
        threshold = sum(local) / len(local) * 1.7 + 0.02
        if flux[i] > threshold and flux[i] >= max(flux[i - 2 : i + 3]):
            t = (i + 1) * hop_sec
            if candidates and offset + t - candidates[-1]["sourceSeconds"] < 0.22:
                if candidates[-1]["strength"] >= flux[i]:
                    continue
                candidates.pop()
            candidates.append(
                {
                    "sourceSeconds": round(offset + t, 4),
                    "timelineSeconds": round(start + t, 4),
                    "strength": round(flux[i], 4),
                }
            )
    analyzed_sec = len(samples) / 11025.0
    bpm, period, grid_beats = estimate_beat_grid(flux, hop_sec, offset, start, analyzed_sec)
    return {
        "audioSha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "offset": offset,
        "start": start,
        "analyzedSeconds": analyzed_sec,
        "estimatedBpm": bpm,
        "beatPeriodSeconds": period,
        "method": "short-time log-energy onset + autocorrelation BPM beat grid",
        "candidates": candidates,
        "gridBeats": grid_beats,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio", type=Path)
    p.add_argument("--offset", type=float, default=0)
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--seconds", type=float)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        r = analyze(a.audio, a.offset, a.seconds, a.start)
        a.out.write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "estimatedBpm": r["estimatedBpm"],
                    "candidates": len(r["candidates"]),
                    "gridBeats": len(r["gridBeats"]),
                    "out": str(a.out),
                }
            )
        )
    except ValueError as e:
        p.exit(2, str(e) + "\n")
