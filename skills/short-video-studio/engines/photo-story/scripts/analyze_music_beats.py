"""Measure transient/onset candidates from a local track; listening determines usable beats."""

import argparse
import array
import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path


def analyze(file, offset=0, duration=None, start=0):
    file = Path(file).resolve()
    ff = shutil.which("ffmpeg")
    if not ff:
        raise ValueError("ffmpeg is required to decode the actual music file")
    if not file.is_file() or offset < 0 or start < 0 or duration is not None and duration <= 0:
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
    energy = [
        sum(x * x for x in samples[i : i + hop]) / len(samples[i : i + hop])
        for i in range(0, len(samples), hop)
    ]
    if len(energy) < 3:
        raise ValueError("Audio interval is too short to analyze")
    flux = [
        max(0, math.log1p(5000 * energy[i]) - math.log1p(5000 * energy[i - 1]))
        for i in range(1, len(energy))
    ]
    candidates = []
    for i in range(2, len(flux) - 2):
        local = flux[max(0, i - 20) : min(len(flux), i + 21)]
        threshold = sum(local) / len(local) * 1.7 + 0.02
        if flux[i] > threshold and flux[i] >= max(flux[i - 2 : i + 3]):
            t = (i + 1) * hop / 11025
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
    return {
        "audioSha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "offset": offset,
        "start": start,
        "analyzedSeconds": len(samples) / 11025,
        "method": "short-time log-energy onset candidates; not verified musical beats",
        "requiresListening": True,
        "candidates": candidates,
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
                {"candidates": len(r["candidates"]), "requiresListening": True, "out": str(a.out)}
            )
        )
    except ValueError as e:
        p.exit(2, str(e) + "\n")
