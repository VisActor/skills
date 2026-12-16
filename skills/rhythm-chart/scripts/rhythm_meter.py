"""Estimate stable tempo and beat phase from local periodicity in a soundtrack."""

import math
from dataclasses import dataclass

import numpy as np

RATE = 12000
HOP = 60
STEP = HOP / RATE
BANDS = ((35, 145), (145, 400), (400, 1600), (1600, 5000))
WEIGHTS = np.array([.55, .21, .16, .08])
WINDOW = round(16 / STEP)
STRIDE = round(4 / STEP)


@dataclass(frozen=True)
class TempoSection:
    start: float
    end: float
    bpm: float
    phase: float

    @property
    def period(self):
        return 60 / self.bpm


def onset_bands(audio, rate):
    mono = analysis_mono(audio, rate)
    size = 960
    window = np.hanning(size).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(mono, size // 2), size)[::HOP]
    frequencies = np.fft.rfftfreq(size, 1 / RATE)
    bands = [(frequencies >= low) & (frequencies < high) for low, high in BANDS]

    def spectrum(batch):
        return np.abs(np.fft.rfft(batch * window, axis=1)) / window.sum()

    floor = np.percentile(spectrum(frames[::max(1, len(frames) // 4096)]), 80, axis=0) + 1e-5
    onsets = np.empty((len(BANDS), len(frames)), dtype=np.float32)
    previous = None
    for start in range(0, len(frames), 2048):
        power = np.log1p(spectrum(frames[start:start + 2048]) / floor)
        flux = np.maximum(0, np.diff(power, axis=0, prepend=power[:1] if previous is None else previous))
        onsets[:, start:start + len(flux)] = [flux[:, mask].mean(axis=1) for mask in bands]
        previous = power[-1:]
    return onsets


def _resample_numpy(mono, rate, target_rate):
    if rate == target_rate or not len(mono):
        return mono.astype(np.float32, copy=False)
    signal = mono.astype(np.float64, copy=False)
    if target_rate < rate:
        # Anti-alias low-pass before decimation (Blackman-windowed sinc).
        cutoff = 0.45 * (target_rate / rate)
        half = max(8, int(round(4.0 * rate / target_rate)))
        n = np.arange(-half, half + 1, dtype=np.float64)
        kernel = np.sinc(2.0 * cutoff * n) * np.blackman(len(n))
        kernel /= kernel.sum()
        signal = np.convolve(signal, kernel, mode="same")
    out_len = max(1, int(round(len(signal) * target_rate / rate)))
    positions = np.arange(out_len, dtype=np.float64) * (rate / target_rate)
    return np.interp(positions, np.arange(len(signal), dtype=np.float64), signal).astype(np.float32)


def analysis_mono(audio, rate):
    mono = audio.mean(axis=1)
    loudest = np.max(np.abs(audio), axis=0)
    if np.max(np.abs(mono)) < .1 * loudest.max():
        mono = audio[:, loudest.argmax()]
    if rate == RATE:
        return mono.astype(np.float32, copy=False)
    try:
        from scipy.signal import resample_poly
    except ImportError:
        return _resample_numpy(mono, rate, RATE)
    divisor = math.gcd(rate, RATE)
    return resample_poly(mono, RATE // divisor, rate // divisor)


def weighted_onsets(onsets):
    normal = np.percentile(onsets, 94, axis=1, keepdims=True) + 1e-5
    return np.minimum(onsets / normal, 3.5)


def tempo_scores(onsets, bpm):
    weighted = weighted_onsets(onsets) * np.hanning(onsets.shape[1])
    length = 1 << max(16, (8 * weighted.shape[1] - 1).bit_length())
    spectrum = np.abs(np.fft.rfft(weighted, n=length, axis=1))
    spectrum = WEIGHTS @ (spectrum / (weighted.sum(axis=1, keepdims=True) + 1e-9))
    frequencies = np.fft.rfftfreq(length, STEP) * 60

    def strength(ratio):
        return np.interp(bpm * ratio, frequencies, spectrum)

    # Harmonics support the beat when only its subdivisions carry an attack.
    # The lower companion helps reject a strong 3:2 subdivision as the main tempo.
    unusual = .36 * np.maximum(0., np.log2(60 / bpm)) + .80 * np.maximum(0., np.log2(bpm / 165))
    fast = np.clip((bpm - 165) / 40, 0, 1)
    return (strength(1) + .55 * strength(2) + .20 * strength(3)
            - (.42 + 1.10 * fast) * strength(.5) - .30 * strength(2 / 3) - unusual)


def local_tempo_scores(onsets, bpm):
    score = tempo_scores(onsets, bpm)
    if onsets.shape[1] >= 2 * STRIDE:
        middle = onsets.shape[1] // 2
        # Shorter windows retain power when a phase reset cancels the full window.
        score = .35 * score + .325 * (tempo_scores(onsets[:, :middle], bpm)
                                      + tempo_scores(onsets[:, middle:], bpm))
    return score


def tempo_path(scores, switch_cost=.32):
    """Keep a tempo until a sustained alternative outweighs changing the grid."""
    total = scores[0].copy()
    states = np.arange(len(total))
    previous = []
    for score in scores[1:]:
        best = int(total.argmax())
        switch = total[best] - switch_cost
        previous.append(np.where(switch > total, best, states))
        total = np.maximum(total, switch) + score
    path = [int(total.argmax())]
    for row in reversed(previous):
        path.append(int(row[path[-1]]))
    return np.array(path[::-1])


def beat_phase(onsets, start, period):
    weights = WEIGHTS @ weighted_onsets(onsets)
    positions = (start + np.arange(len(weights))) * STEP
    bins = round(period / STEP)
    folded = np.bincount(np.rint(positions / period * bins).astype(int) % bins, weights, minlength=bins)
    # Smooth across adjacent analysis frames to locate one repeatable attack.
    smoothed = 3 * folded + 2 * (np.roll(folded, 1) + np.roll(folded, -1))
    smoothed += np.roll(folded, 2) + np.roll(folded, -2)
    return int(smoothed.argmax()) * period / bins


def phase_resets(onsets, start, end, period):
    """Separate sustained phase changes even when the BPM stays the same."""
    size = 2 * STRIDE
    phases = []
    for at in range(start, end - size + 1, size):
        weights = WEIGHTS @ weighted_onsets(onsets[:, at:at + size])
        angle = 2 * np.pi * np.arange(at, at + size) * STEP / period
        phase = np.dot(weights, np.exp(1j * angle)) / (weights.sum() + 1e-9)
        phases.append(phase)

    def gap(left, right):
        return abs(np.angle(right * left.conjugate())) / (2 * np.pi)

    resets = []
    for index in range(2, len(phases) - 1):
        a, b, c, d = phases[index - 2:index + 2]
        if min(abs(a), abs(b), abs(c), abs(d)) < .10:
            continue
        if gap(a, b) < .08 and gap(c, d) < .08 and gap(a + b, c + d) > .2:
            resets.append(start + index * size)
    return resets


def transition_time(onsets, split, left, right, start, end):
    t = np.arange(start, end) * STEP
    weights = WEIGHTS @ weighted_onsets(onsets[:, start:end])

    def support(section):
        period = section.period
        distance = (t - section.phase + period / 2) % period - period / 2
        return np.exp(-.5 * (distance / .045)**2)

    scores = np.cumsum(weights * (support(left) - support(right)))
    # Prefer the observed tempo switch when neither grid has clear evidence nearby.
    scores -= np.abs(np.arange(start, end) - split) / STRIDE * weights.max()
    return (start + int(scores.argmax())) * STEP


def tempo_sections(audio, rate):
    duration = len(audio) / rate
    if duration < 2 or np.max(np.abs(audio)) < .0002:
        return [TempoSection(0., duration, 120., 0.)]
    return fit_sections(onset_bands(audio, rate), duration)


def fit_sections(onsets, duration):
    count = onsets.shape[1]
    candidates = np.arange(36., 251., .2)
    centers = np.arange(STRIDE, count, STRIDE)
    if not len(centers):
        centers = np.array([count // 2])
    scores = np.array([local_tempo_scores(onsets[:, max(0, center - WINDOW // 2):center + WINDOW // 2], candidates)
                       for center in centers])
    if scores.max() < .075:
        return [TempoSection(0., duration, 120., 0.)]
    path = tempo_path(scores)
    changes = np.flatnonzero(np.diff(path)) + 1
    edges = [0, *(int(centers[index] - STRIDE // 2) for index in changes), count]
    sections = []
    for start, end, index in zip(edges[:-1], edges[1:], [0, *changes]):
        coarse = candidates[path[index]]
        fine = np.arange(coarse - .8, coarse + .81, .01)
        phase_edges = [start, end]
        size = 2 * STRIDE
        if end - start >= 4 * size:
            # Estimate the frequency independent of phase before looking for a reset.
            scores = sum(tempo_scores(onsets[:, at:at + size], fine)
                         for at in range(start, end - size + 1, size))
            period = 60 / fine[scores.argmax()]
            phase_edges[1:1] = phase_resets(onsets, start, end, period)
        for a, b in zip(phase_edges, phase_edges[1:]):
            fitted = float(fine[local_tempo_scores(onsets[:, a:b], fine).argmax()])
            sections.append(TempoSection(a * STEP, min(duration, b * STEP), fitted,
                                         beat_phase(onsets[:, a:b], a, 60 / fitted)))
    edges = [*(round(section.start / STEP) for section in sections), count]
    borders = [0.]
    for index, (left, right) in enumerate(zip(sections, sections[1:]), 1):
        split = edges[index]
        start = max(split - STRIDE, (edges[index - 1] + split) // 2)
        end = min(split + STRIDE, (split + edges[index + 1]) // 2)
        borders.append(transition_time(onsets, split, left, right, start, end))
    borders.append(duration)
    return [TempoSection(start, end, section.bpm, section.phase)
            for start, end, section in zip(borders[:-1], borders[1:], sections)]


def harmonic_changes(audio, times, period):
    """Compare the pitch classes inside consecutive beats, independent of loudness."""
    width = round(RATE * min(.40, .62 * period))
    fft = 1 << (2 * width - 1).bit_length()
    window = np.hanning(width)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(audio, (0, width)), width)
    starts = np.rint((times + .08 * period) * RATE).astype(int).clip(max=len(audio))
    frequencies = np.fft.rfftfreq(fft, 1 / RATE)
    valid = (frequencies >= 50) & (frequencies < 2100)
    hz = frequencies[valid]
    pitches = 69 + 12 * np.log2(hz / 440)
    notes = np.arange(math.floor(pitches.min()) - 1, math.ceil(pitches.max()) + 2)
    uncertainty = np.maximum(.25, 12 / np.log(2) * (RATE / fft) / hz)
    weights = np.exp(-.5 * ((pitches[:, None] - notes) / uncertainty[:, None]) ** 2)
    weights /= weights.sum(axis=1, keepdims=True)
    projection = weights @ np.eye(12)[notes % 12]
    projections = [projection * ((hz >= low) & (hz < high))[:, None]
                   for low, high in ((50, 220), (220, 1300), (150, 2100))]
    levels = np.empty(len(starts))
    chroma = np.empty((len(projections), len(starts), 12))
    for left in range(0, len(starts), 128):
        batch = slice(left, left + 128)
        chunks = frames[starts[batch]]
        spectrum = np.abs(np.fft.rfft(chunks * window, n=fft, axis=1)[:, valid])
        levels[batch] = np.sqrt(np.einsum('ij,ij->i', chunks, chunks) / width)
        chroma[:, batch] = [spectrum @ band for band in projections]
    changes = []
    for band in chroma:
        band /= np.linalg.norm(band, axis=1, keepdims=True) + 1e-7
        changes.append(np.clip(1 - (band[1:] * band[:-1]).sum(axis=1), 0, 1))
    changes = np.array(changes)
    novelty = np.log1p(changes / (np.quantile(changes, .70, axis=1, keepdims=True) + 1e-5)).mean(axis=0)
    audible = levels >= max(1e-4, .004 * np.quantile(levels, .80))
    novelty[~(audible[:-1] & audible[1:])] = np.nan
    return np.r_[np.nan, novelty]


def bar_phase(novelty):
    """Use recurring harmonic changes to select a beat grouping and its phase."""
    indices = np.flatnonzero(np.isfinite(novelty))
    if len(indices) < 20:
        return None

    def contrast(indices):
        values = novelty[indices]
        values = np.minimum(values, np.quantile(values, .90))
        return (values - values.mean()) / max(values.std(), .025)

    def profile(indices, values, meter):
        phases = indices % meter
        sizes = np.bincount(phases, minlength=meter)
        return np.bincount(phases, weights=values, minlength=meter) / np.maximum(1, sizes)

    values = contrast(indices)
    windows = [(part, contrast(part)) for part in np.array_split(indices, max(3, len(indices) // 40))]
    candidates = []
    for meter in range(2, 8):
        if len(indices) < 4 * meter:
            continue
        pulses = profile(indices, values, meter)
        phase = int(pulses.argmax())
        peak = pulses[phase]
        if peak < .25 or peak - np.partition(pulses, -2)[-2] < .12:
            continue
        support = 0
        for part, contrasts in windows:
            if np.bincount(part % meter, minlength=meter).min() < 2:
                continue
            local = profile(part, contrasts, meter)
            support += local[phase] >= .14 and local.max() - local[phase] <= .14
        if support >= .7 * len(windows):
            # Prefer the shorter pattern when a multiple adds little evidence.
            candidates.append((peak - .025 * (meter - 2), meter, phase))
    if candidates:
        _, meter, phase = max(candidates)
        return meter, phase


def downbeats(mono, times, period):
    if len(times) < 21:
        return set()
    grouping = bar_phase(harmonic_changes(mono, times, period))
    if not grouping:
        return set()
    meter, phase = grouping
    return set(range(phase, len(times), meter))
