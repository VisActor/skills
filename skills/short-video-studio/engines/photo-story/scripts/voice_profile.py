"""Apply a saved register preset to speech; tempo never changes the music bus."""

import hashlib
import json
import math
import subprocess
from pathlib import Path


def read_profile(path):
    path = Path(path).resolve()
    profile = json.loads(path.read_text(encoding="utf-8"))
    for key in ("reference_audio", "reference_text"):
        source = (path.parent / profile[key]).resolve()
        if not source.is_file():
            raise ValueError(f"voice preset is missing {key}: {source}")
        profile[key] = str(source)
    expected = profile.get("reference_sha256")
    if (
        expected
        and hashlib.sha256(Path(profile["reference_audio"]).read_bytes()).hexdigest() != expected
    ):
        raise ValueError("voice reference differs from the selected preset")
    return profile


def median_pitch(sound, settings):
    import numpy as np

    pitch = sound.to_pitch_ac(
        time_step=0.01,
        pitch_floor=settings["floor_hz"],
        pitch_ceiling=settings["ceiling_hz"],
        voicing_threshold=0.6,
    )
    voiced = pitch.selected_array["frequency"]
    voiced = voiced[voiced > 0]
    return float(np.median(voiced)) if voiced.size else None


def process_voice(source, target, profile, speed=1.0):
    import tempfile

    import numpy as np
    import parselmouth
    from parselmouth.praat import call

    if not 0.5 <= speed <= 2:
        raise ValueError("speech speed must be between 0.5 and 2")
    sound = parselmouth.Sound(str(source))
    settings = profile["pitch"]
    median = median_pitch(sound, settings)
    if median is None:
        raise ValueError("no voiced frames in generated speech; do not deliver silence")
    factor = min(
        1,
        max(
            2 ** (-settings["max_register_lowering_semitones"] / 12),
            settings["reference_median_hz"] / median,
        ),
    )
    factor *= 2 ** (-settings["extra_lowering_semitones"] / 12)
    if factor < 0.999:
        manipulation = call(
            sound, "To Manipulation", 0.01, settings["floor_hz"], settings["ceiling_hz"]
        )
        tier = call(manipulation, "Extract pitch tier")
        call(tier, "Multiply frequencies", sound.xmin, sound.xmax, factor)
        call([tier, manipulation], "Replace pitch tier")
        sound = call(manipulation, "Get resynthesis (overlap-add)")
    peak = float(np.max(np.abs(sound.values)))
    if peak >= 1:
        sound.values[:] *= 0.999 / peak
    target = Path(target)
    with tempfile.TemporaryDirectory(prefix=".pitch-", dir=target.parent) as tmp:
        pitched = Path(tmp) / "pitched.wav"
        sound.save(str(pitched), "WAV")
        # Always start from the original take; never lower an already processed take.
        filters = ([] if speed == 1 else [f"atempo={speed}"]) + ["loudnorm=I=-18:TP=-2:LRA=8"]
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(pitched),
                "-af",
                ",".join(filters),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s24le",
                str(target),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            # Fallback for stripped ffmpeg builds without loudnorm: RMS-normalize to -18 dBFS with -2 dBTP cap.
            arr = sound.values.astype(np.float64)
            active = arr[np.abs(arr) > 1e-3]
            rms = (
                float(np.sqrt(np.mean(active**2)))
                if active.size
                else float(np.sqrt(np.mean(arr**2)))
            )
            if rms > 1e-6:
                gain = (10 ** (-18.0 / 20.0)) / rms
                max_gain = (10 ** (-2.0 / 20.0)) / max(float(np.max(np.abs(arr))), 1e-6)
                sound.values[:] = arr * min(gain, max_gain)
            sound.save(str(pitched), "WAV")
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(pitched)]
            if speed != 1:
                cmd += ["-af", f"atempo={speed}"]
            cmd += ["-ar", "24000", "-ac", "1", "-c:a", "pcm_s24le", str(target)]
            subprocess.run(cmd, check=True)
    return {
        "source_median_hz": median,
        "pitch_factor": factor,
        "semitones": 12 * math.log2(factor),
        "speed": speed,
        "method": "one PSOLA pass from raw take; independent speech tempo",
    }
