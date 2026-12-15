#!/usr/bin/env python3
"""Render an AI-authored original note score locally; no service, key or stock tune."""

import argparse
import hashlib
import json
import math
import random
import sys
import wave
from array import array
from pathlib import Path


def synthesize(score_path, output, seconds):
    raw = score_path.read_bytes()
    score = json.loads(raw)
    if score.get("version") != 1 or not score.get("reason"):
        raise ValueError("An authored v1 score and topic/mood rationale are required")
    bpm, bars = score.get("bpm"), score.get("bars")
    if (
        not isinstance(bpm, (int, float))
        or not math.isfinite(bpm)
        or not 40 <= bpm <= 200
        or not isinstance(bars, int)
        or not 1 <= bars <= 64
    ):
        raise ValueError("Invalid tempo or phrase length")
    if not math.isfinite(seconds) or not 0 < seconds <= 1200:
        raise ValueError("Invalid requested synthesis duration")
    sr = 22050
    beat = 60 / bpm
    phrase = bars * 4 * beat
    n = math.ceil(seconds * sr)
    samples = array("f", [0]) * n
    rng = random.Random(score.get("seed", 0))
    events = score.get("events", [])
    if not events:
        raise ValueError("AI must author note events; no built-in melody")
    for e in events:
        if e.get("instrument") not in {"pluck", "pad", "bass", "kick", "hat"}:
            raise ValueError("Unknown synthesizer instrument")
        for k in ["beat", "beats", "velocity"]:
            if not isinstance(e.get(k), (int, float)) or not math.isfinite(e[k]):
                raise ValueError("Invalid event " + k)
        if (
            not 0 <= e["beat"] < bars * 4
            or not 0 < e["beats"] <= bars * 4
            or not 0 < e["velocity"] <= 1
        ):
            raise ValueError("Invalid event timing or gain")
        if e["instrument"] not in {"kick", "hat"} and (
            not e.get("notes")
            or any(not isinstance(p, int) or not 24 <= p <= 96 for p in e["notes"])
        ):
            raise ValueError("Author MIDI pitches for every pitched event")
    for cycle in range(math.ceil(seconds / phrase)):
        for e in events:
            start = round((cycle * phrase + e["beat"] * beat) * sr)
            length = max(1, round(e["beats"] * beat * sr))
            if start >= n:
                continue
            inst = e["instrument"]
            frequencies = [440 * 2 ** ((p - 69) / 12) for p in e.get("notes", [])]
            gain = e["velocity"] / (max(1, len(frequencies)) ** 0.7)
            for j in range(min(length, n - start)):
                t = j / sr
                u = j / length
                attack = min(1, t / (0.07 if inst == "pad" else 0.008))
                env = attack * max(0, 1 - u) ** (0.6 if inst == "pad" else 2)
                if inst == "hat":
                    value = (rng.random() * 2 - 1) * math.exp(-t * 55) * 0.16
                elif inst == "kick":
                    value = (
                        math.sin(2 * math.pi * (48 * t + 5 * (1 - math.exp(-t * 18))))
                        * math.exp(-t * 16)
                        * 0.65
                    )
                else:
                    value = 0
                    for f in frequencies:
                        a = 2 * math.pi * f * t
                        if inst == "pluck":
                            value += (
                                math.sin(a)
                                + 0.23 * math.sin(a * 2) * math.exp(-t * 6)
                                + 0.08 * math.sin(a * 3) * math.exp(-t * 12)
                            ) * math.exp(-t * 1.6)
                        elif inst == "bass":
                            value += 0.75 * math.sin(a) + 0.12 * math.sin(a * 2)
                        else:
                            value += (
                                0.65 * math.sin(a)
                                + 0.22 * math.sin(a * 1.002)
                                + 0.08 * math.sin(a * 2)
                            )
                samples[start + j] += value * env * gain
    peak = max(abs(x) for x in samples)
    if peak < 1e-6:
        raise ValueError("Authored score rendered silence")
    output.parent.mkdir(parents=True, exist_ok=True)
    pcm = array(
        "h",
        (
            round(32767 * 0.68 * x / peak * min(1, i / (sr * 0.08), (n - i) / (sr * 0.7)))
            for i, x in enumerate(samples)
        ),
    )
    if sys.byteorder != "little":
        pcm.byteswap()
    with wave.open(str(output), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())
    receipt = {
        "method": "local score synthesis",
        "score_sha256": hashlib.sha256(raw).hexdigest(),
        "bpm": bpm,
        "seconds": seconds,
        "peak": 0.68,
        "audio_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "reason": score["reason"],
    }
    output.with_suffix(".receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2)
    )
    return receipt


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("score", type=Path)
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    try:
        print(json.dumps(synthesize(a.score, a.out, a.seconds), ensure_ascii=False))
    except (ValueError, KeyError) as e:
        ap.exit(2, str(e) + "\n")
