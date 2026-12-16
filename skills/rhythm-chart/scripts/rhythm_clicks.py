"""Short synthesized metronome strikes for the workbench."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Noise:
    """A band-limited noise burst with strike times and decay in seconds."""

    level: float
    low: float
    high: float
    decay: float
    strikes: tuple[float, ...] = (0.,)


@dataclass(frozen=True)
class Voice:
    """A short hit with normal and accented pitches and weighted partial ratios."""

    length: float
    decay: float
    pitch: tuple[float, float] = (0., 0.)
    partials: tuple[tuple[float, float], ...] = ((1., 1.),)
    sweep: tuple[float, float] = (0., .015)
    noise: Noise | None = None


DEFAULT_CLICK_TIMBRE = "classic"
_GROUPS = {
    "经典与电子": {
        DEFAULT_CLICK_TIMBRE: ("经典", None),
        "electronic": ("电子脉冲", Voice(.048, .015, (440, 610), ((1., 1.), (3., .50), (4., .22)))),
        "bit": ("8 位蜂鸣", Voice(.060, .019, (705, 940), ((1., 1.), (3., .34), (5., .18)), (370, .007))),
        "sonar": ("声呐", Voice(.114, .040, (1310, 1660), sweep=(-1030, .030))),
    },
    "木质敲击": {
        "wood": ("木鱼", Voice(.048, .012, (760, 1020), ((1., 1.), (1.58, .45), (2.42, .17)))),
        "claves": ("响棒", Voice(.028, .005, (1820, 2320), ((1., 1.), (1.44, .28)),
                               noise=Noise(.32, 1250, 4600, .003))),
        "marimba": ("马林巴", Voice(.136, .047, (370, 490), ((1., 1.), (4., .16), (6.8, .10)))),
    },
    "鼓与手打": {
        "drum": ("鼓点", Voice(.090, .023, (84, 115), ((1., 1.), (2.1, .32)), (65, .015))),
        "rim": ("鼓边", Voice(.034, .007, (1090, 1480), ((1., .66), (1.84, .54), (2.62, .19)),
                             noise=Noise(.42, 1000, 5400, .004))),
        "snare": ("军鼓", Voice(.100, .027, (178, 230), ((1., .42), (1.70, .24)),
                               noise=Noise(1.25, 520, 6700, .024))),
        "clap": ("拍手", Voice(.090, .015, (280, 340), ((1., .17),),
                              noise=Noise(1.4, 870, 6600, .014, (0., .011, .021)))),
        "snap": ("指响", Voice(.047, .008, (1970, 2250), ((1., .25),),
                              noise=Noise(1.2, 1450, 6100, .006, (0., .009)))),
    },
    "金属与铃": {
        "bell": ("清铃", Voice(.160, .061, (710, 930), ((1., 1.), (2.19, .54), (2.82, .22)))),
        "cowbell": ("牛铃", Voice(.084, .026, (555, 695), ((1., 1.), (1.49, .91), (2.78, .17)))),
        "hihat": ("踩镲", Voice(.056, .013, partials=(), noise=Noise(1., 3000, 12000, .012))),
        "triangle": ("三角铁", Voice(.120, .037, (1780, 2090), ((1., .75), (1.35, 1.), (1.92, .41), (2.54, .32)))),
    },
}
CLICK_TIMBRES = {key: label for entries in _GROUPS.values() for key, (label, _) in entries.items()}
CLICK_TIMBRE_GROUPS = {group: {key: label for key, (label, _) in entries.items()} for group, entries in _GROUPS.items()}
_VOICES = {key: voice for entries in _GROUPS.values() for key, (_, voice) in entries.items()}


def _lowpass(samples, cutoff, rate):
    import numpy as np

    step = math.tau * cutoff / rate
    kernel = np.exp(-step * np.arange(math.ceil(4 / step)))
    kernel /= kernel.sum()
    return np.convolve(samples, kernel, mode="full")[:len(samples)]


def _noise_strike(time, rate, profile, accent):
    import numpy as np

    white = np.random.default_rng(542 + int(accent)).standard_normal(len(time))
    high = min(profile.high, rate * .45)
    low = min(profile.low, high * .60)
    band = _lowpass(white, high, rate) - _lowpass(white, low, rate)
    envelope = np.zeros_like(time)
    for number, strike in enumerate(profile.strikes):
        at = round(strike * rate)
        elapsed = time[:len(time) - at]
        envelope[at:] += .85 ** number * np.minimum(1., elapsed / .0006) * np.exp(-elapsed / profile.decay)
    return profile.level * band * envelope


def _classic_click_sound(rate, accent):
    """Short, band-limited two-tone tick with a sharp attack and a damped tail (migrated from music-metronome)."""
    import numpy as np

    time = np.arange(max(2, round(rate * (0.047 if accent else 0.034)))) / rate
    pitch = min(1750 if accent else 1280, 0.22 * rate)
    signal = np.sin(2 * np.pi * pitch * time) + 0.42 * np.sin(2 * np.pi * pitch * 1.83 * time)
    envelope = np.minimum(1.0, time / 0.0009) * np.exp(-time / (0.011 if accent else 0.0075))
    envelope *= np.minimum(1.0, (time[-1] - time) / 0.003)
    peak = float(np.max(np.abs(signal * envelope)))
    return (signal * envelope / peak if peak else signal * envelope).astype("float32")


def click_wave(rate, accent, timbre):
    import numpy as np

    voice = _VOICES[timbre]
    if voice is None:
        return _classic_click_sound(rate, bool(accent))

    time = np.arange(max(3, round(rate * voice.length))) / rate
    wave = np.zeros_like(time)
    if voice.partials:
        sweep, sweep_decay = voice.sweep
        highest_ratio = max(ratio for ratio, _ in voice.partials)
        highest_pitch = max(voice.pitch) + max(0., sweep)
        scale = min(1., rate * .46 / (highest_ratio * highest_pitch))
        pitch = voice.pitch[accent] * scale
        start_pitch = max(0., voice.pitch[accent] + sweep) * scale
        phase = math.tau * (pitch * time - (start_pitch - pitch) * sweep_decay * np.expm1(-time / sweep_decay))
        for ratio, weight in voice.partials:
            wave += weight * np.sin(ratio * phase)
        wave *= np.exp(-time / voice.decay)
    if voice.noise:
        wave += _noise_strike(time, rate, voice.noise, accent)

    wave *= np.minimum(1., time / .0009) * np.minimum(1., (time[-1] - time) / .003)
    peak = np.max(np.abs(wave))
    return (wave / peak if peak else wave).astype("float32")
