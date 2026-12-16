"""Decoupled one-pass music analysis: beat grid, key, mood sections, and turning points."""

import math
import subprocess
from bisect import bisect_left

import numpy as np
from rhythm_meter import analysis_mono, downbeats, tempo_sections

RATE = 44100
INTENSITY_STEP = 0.25
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTE_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")

MOOD_LABELS = {
    "calm": "铺垫",
    "buildup": "蓄力",
    "climax": "燃点",
    "breakdown": "喘息",
    "outro": "尾声",
}

TURNING_POINT_META = {
    "drop": ("climax", "高潮爆发"),
    "buildup_start": ("emotion", "蓄力起势"),
    "breakdown": ("emotion", "情绪回落"),
    "reentry": ("emotion", "情绪回升"),
    "tempo_change": ("rhythm", "节奏变速"),
    "rhythm_shift": ("rhythm", "节奏转折"),
    "mood_shift": ("emotion", "情绪转折"),
    "fade_out": ("emotion", "尾声衰弱"),
}

TURNING_TO_SOUND_CUE = {
    "drop": "drop",
    "buildup_start": "build",
    "breakdown": "break",
    "reentry": "reentry",
}


def decode_audio(path, clip=None, rate=RATE):
    """Decode any FFmpeg-readable file to float32 stereo (frames x 2) with sample-exact clipping."""
    from rhythm_env import find_ffmpeg

    command = [find_ffmpeg(), "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0"]
    if clip:
        first = max(0, round(float(clip["start"]) * rate))
        last = first + max(1, round(float(clip["duration"]) * rate))
        command += ["-af", f"aresample={rate},atrim=start_sample={first}:end_sample={last},asetpts=N/SR/TB"]
    command += ["-ac", "2", "-ar", str(rate), "-f", "f32le", "-"]
    raw = subprocess.run(command, check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(np.float32)
    if not len(audio):
        raise ValueError("音乐解码后为空。")
    return audio


def fixed_beat_grid(bpm, start, end):
    """Return evenly spaced beat times in [start, end)."""
    if bpm <= 0 or start >= end:
        return np.zeros(0, dtype=np.float64)
    period = 60.0 / bpm
    count = int(math.floor((end - start) / period + 1e-9)) + 1
    times = start + np.arange(max(0, count), dtype=np.float64) * period
    return times[times < end - 1e-9]


def estimate_key(mono, rate=RATE):
    """Krumhansl-Schmuckler key estimate: {'tonic', 'mode', 'name', 'confidence'}."""
    size = 8192
    hop = size * 2
    if len(mono) < size:
        return {"tonic": 9, "mode": "minor", "name": "A minor", "confidence": 0.0}
    freqs = np.fft.rfftfreq(size, 1.0 / rate)
    valid = (freqs >= 65.0) & (freqs <= 2100.0)
    pitch = np.round(12 * np.log2(freqs[valid] / 440.0) + 69).astype(int) % 12
    chroma = np.zeros(12)
    window = np.hanning(size)
    for start in range(0, len(mono) - size, hop):
        mag = np.abs(np.fft.rfft(mono[start:start + size] * window))[valid]
        chroma += np.bincount(pitch, weights=np.sqrt(mag), minlength=12)
    if chroma.sum() <= 0:
        return {"tonic": 9, "mode": "minor", "name": "A minor", "confidence": 0.0}
    best = None
    scores = []
    for mode, profile in (("major", _MAJOR), ("minor", _MINOR)):
        for tonic in range(12):
            r = float(np.corrcoef(chroma, np.roll(profile, tonic))[0, 1])
            scores.append(r)
            if best is None or r > best[0]:
                best = (r, tonic, mode)
    r, tonic, mode = best
    runner = sorted(scores)[-2]
    return {
        "tonic": tonic,
        "mode": mode,
        "name": f"{NOTE_NAMES[tonic]} {mode}",
        "confidence": round(max(0.0, r - runner) * 10, 3),
    }


def onset_envelope(mono, rate=RATE, hop=512, size=2048):
    """Half-wave rectified log-spectral flux envelope."""
    frames = 1 + max(0, (len(mono) - size) // hop)
    if frames < 4:
        return np.zeros(1, dtype=np.float32), hop / rate
    index = np.arange(size)[None, :] + hop * np.arange(frames)[:, None]
    window = np.hanning(size).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(mono[index] * window, axis=1))
    logspec = np.log1p(100 * spectrum)
    flux = np.maximum(0, np.diff(logspec, axis=0)).sum(axis=1)
    flux = np.r_[0, flux]
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")
    return np.maximum(flux, 0).astype(np.float32), hop / rate


def build_beat_events(audio, rate):
    """Build segmented beat events and tempoSections in one pass using rhythm_meter."""
    duration = len(audio) / rate
    sections = tempo_sections(audio, rate)
    events = []
    section_number = 0
    previous_period = 0.0
    width = max(1, round(rate * 0.10))
    for section in sections:
        start = section.phase + math.ceil((section.start - section.phase) / section.period - 1e-9) * section.period
        grid = fixed_beat_grid(section.bpm, max(0.0, start), section.end)
        if not len(grid):
            continue
        clicks = []
        for at in grid:
            sample = int(round(float(at) * rate))
            if 0 <= sample < len(audio):
                clicks.append({
                    "time_sec": float(at),
                    "sample": sample,
                    "kind": "beat",
                })
        if not clicks:
            continue
        if (len(events) >= 2 and events[-2]["section"] == section_number
                and clicks[0]["time_sec"] - events[-1]["time_sec"] < 0.55 * min(previous_period, section.period)):
            events.pop()
        section_number += 1
        levels = [float(np.mean(audio[click["sample"]:click["sample"] + width] ** 2)) for click in clicks]
        for index, click in enumerate(clicks):
            baseline = float(np.median(levels[max(0, index - 3):index + 4]))
            accent = levels[index] > 1.5 * max(baseline, 1e-8)
            events.append({
                **click,
                "accent": accent,
                "section": section_number,
                "bpm": f"{section.bpm:.4f}",
                "beat_index": len(events) + 1,
            })
        previous_period = section.period

    mono = analysis_mono(audio, rate)
    by_section = {}
    for event in events:
        by_section.setdefault(event["section"], []).append(event)
    tempo_meta = []
    for sec_id in sorted(by_section):
        group = by_section[sec_id]
        times = np.array([beat["time_sec"] for beat in group], dtype=np.float64)
        bpm = float(group[0]["bpm"])
        starts = downbeats(mono, times, 60.0 / bpm)
        for index, beat in enumerate(group):
            beat["downbeat"] = index in starts
        sec_from = 0.0 if not tempo_meta else round(float(group[0]["time_sec"]), 6)
        if tempo_meta:
            tempo_meta[-1]["to"] = sec_from
        tempo_meta.append({
            "from": sec_from,
            "to": round(duration, 6),
            "bpm": round(bpm, 4),
            "firstBeat": round(float(group[0]["time_sec"]), 6),
        })
    return events, tempo_meta


def _norm01(values, *, max_span=None):
    if not len(values):
        return np.zeros(0, dtype=np.float32)
    hi = float(np.quantile(values, 0.95))
    if max_span is not None:
        audible = values[values >= hi - max_span * 1.35]
        lo = float(np.quantile(audible, 0.08)) if len(audible) >= 8 else float(np.quantile(values, 0.05))
        lo = max(lo, hi - max_span)
    else:
        lo = float(np.quantile(values, 0.05))
    if hi - lo < 1e-6:
        return np.full(len(values), 0.5, dtype=np.float32)
    return np.clip((values - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def extract_beat_features(mono, times, period, duration, rate=RATE):
    """Extract per-beat RMS energy, bass, mid, bright, onset activity, and pre-beat contrast."""
    n = len(times)
    if not n:
        empty = np.zeros(0, dtype=np.float32)
        return {
            "energy": empty, "bass": empty, "mid": empty, "bright": empty,
            "activity": empty, "hype": empty, "pre_dip": empty,
        }
    n_fft = 4096
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / rate)
    bass_mask = (freqs >= 30.0) & (freqs <= 160.0)
    mid_mask = (freqs >= 220.0) & (freqs <= 1800.0)
    bright_mask = (freqs >= 2000.0) & (freqs <= 10000.0)

    env, env_step = onset_envelope(mono, rate)
    energy_db = np.zeros(n, dtype=np.float32)
    bass_db = np.zeros(n, dtype=np.float32)
    mid_db = np.zeros(n, dtype=np.float32)
    bright_db = np.zeros(n, dtype=np.float32)
    activity = np.zeros(n, dtype=np.float32)
    pre_dip = np.zeros(n, dtype=np.float32)

    half_win = max(1, int(round(0.45 * period * rate)))
    for k, t in enumerate(times):
        t_next = float(times[k + 1]) if k + 1 < n else min(duration, float(t) + period)
        span = min(max(period * 0.5, t_next - float(t)), period * 1.35)
        a = int(round(float(t) * rate))
        b = int(round(min(duration, float(t) + span) * rate))
        chunk = mono[a:max(a + 1, b)]
        cur_pow = float(np.mean(chunk ** 2))
        energy_db[k] = 10.0 * math.log10(cur_pow + 1e-10)

        if len(chunk) >= n_fft:
            frame = chunk[:n_fft] * win
        else:
            frame = np.zeros(n_fft, dtype=np.float32)
            if len(chunk) >= 2:
                frame[:len(chunk)] = chunk * np.hanning(len(chunk))
            elif len(chunk) == 1:
                frame[0] = chunk[0]
        spec = np.abs(np.fft.rfft(frame)) ** 2
        bass_db[k] = 10.0 * math.log10(float(np.mean(spec[bass_mask])) + 1e-10)
        mid_db[k] = 10.0 * math.log10(float(np.mean(spec[mid_mask])) + 1e-10)
        bright_db[k] = 10.0 * math.log10(float(np.mean(spec[bright_mask])) + 1e-10)

        ea = int(float(t) / max(env_step, 1e-6))
        eb = max(ea + 1, int(min(duration, float(t) + span) / max(env_step, 1e-6)))
        if ea < len(env):
            activity[k] = float(np.mean(env[ea:min(len(env), eb)]))

        # Measure immediate pre-beat breath/dip vs immediate post-beat impact.
        pre_a = max(0, a - half_win)
        post_b = min(len(mono), a + half_win)
        if a > pre_a and post_b > a:
            pre_rms = math.sqrt(float(np.mean(mono[pre_a:a] ** 2)) + 1e-10)
            post_rms = math.sqrt(float(np.mean(mono[a:post_b] ** 2)) + 1e-10)
            pre_dip[k] = max(0.0, min(1.0, (post_rms - pre_rms) / max(post_rms, 1e-4)))

    energy = _norm01(energy_db, max_span=16.0)
    bass = _norm01(bass_db, max_span=22.0)
    mid = _norm01(mid_db, max_span=18.0)
    bright = _norm01(bright_db, max_span=24.0)
    act = _norm01(activity)
    hype = np.clip(0.42 * energy + 0.34 * bass + 0.14 * act + 0.10 * bright, 0.0, 1.0).astype(np.float32)
    return {
        "energy": energy,
        "bass": bass,
        "mid": mid,
        "bright": bright,
        "activity": act,
        "hype": hype,
        "pre_dip": pre_dip,
    }


def _make_tp(times, k, kind, intensity, detail=""):
    category, label = TURNING_POINT_META[kind]
    item = {
        "at": round(float(times[k]), 4),
        "beat": int(k),
        "kind": kind,
        "category": category,
        "intensity": round(float(np.clip(intensity, 0.0, 1.0)), 3),
        "label": label,
    }
    if detail:
        item["detail"] = detail
    return item


def _refine_attack_beat(k, n, energy, bass, pre_dip, beats, after_e, after_bass):
    """Snap a sliding-window drop candidate onto the exact first sustained impact beat."""
    lo = max(2, k - 3)
    hi = min(n - 3, k + 2)
    best_k = k
    best_score = -1e9
    for c in range(lo, hi + 1):
        # Must hit post-drop intensity AND stay sustained on the following beat
        # (avoids snapping prematurely onto an isolated pre-drop fill hit before a gap).
        if energy[c] < after_e - 0.14 and bass[c] < after_bass - 0.18:
            continue
        if energy[c + 1] < after_e - 0.24 and bass[c + 1] < after_bass - 0.28:
            continue
        step_e = float(energy[c] - energy[c - 1])
        step_b = float(bass[c] - bass[c - 1])
        step2_b = float(bass[c] - min(bass[c - 1], bass[c - 2]))
        step2_e = float(energy[c] - min(energy[c - 1], energy[c - 2]))
        sustain = 0.25 * float(energy[c] + bass[c])
        down_bonus = 0.05 if beats[c].get("down") else 0.0
        score = (0.50 * max(0.0, step_e) + 0.60 * max(0.0, step_b)
                 + 0.25 * max(0.0, step2_e) + 0.30 * max(0.0, step2_b)
                 + 0.45 * float(pre_dip[c]) + sustain + down_bonus)
        if score > best_score:
            best_score = score
            best_k = c
    return best_k


def _refine_fall_beat(k, n, energy, bass):
    """Snap a breakdown candidate onto the exact first beat where energy/bass drops."""
    lo = max(2, k - 2)
    hi = min(n - 2, k + 1)
    best_k = k
    best_score = -1e9
    for c in range(lo, hi + 1):
        drop_e = float(energy[c - 1] - energy[c])
        drop_b = float(bass[c - 1] - bass[c])
        score = 0.55 * drop_e + 0.45 * drop_b
        if score > best_score:
            best_score = score
            best_k = c
    return best_k


def detect_structure(beats, times, feats, period, duration, *, tempo_sections_meta=None):
    """Detect macro mood sections and structural/emotional/rhythmic turning points."""
    n = len(beats)
    energy = feats["energy"]
    bass = feats["bass"]
    mid = feats["mid"]
    bright = feats["bright"]
    activity = feats["activity"]
    hype = feats["hype"]
    pre_dip = feats["pre_dip"]

    if n < 8:
        sections = [{
            "from": 0.0, "to": round(duration, 4),
            "mood": "climax" if duration <= 12 else "calm",
            "energy": round(float(np.mean(energy)) if n else 0.6, 3),
            "bass": round(float(np.mean(bass)) if n else 0.5, 3),
            "bright": round(float(np.mean(bright)) if n else 0.5, 3),
            "hype": round(float(np.mean(hype)) if n else 0.55, 3),
            "startBeat": 0, "endBeat": n,
        }]
        return sections, [], set()

    min_drop_gap = max(12, int(round(12.0 / max(period, 0.25))))
    smooth = np.convolve(hype, np.ones(3) / 3, mode="same") if n >= 5 else hype
    peak_hype = float(np.quantile(hype, 0.90))
    peak_bass = float(np.quantile(bass, 0.90))
    drop_hype_floor = max(0.56, peak_hype - 0.18) if duration >= 45.0 else 0.54
    drop_bass_floor = max(0.45, peak_bass - 0.25) if duration >= 45.0 else 0.40

    # 1. Detect structural Drops (sharp transition from non-climax or bass-cut buildup into peak climax).
    drop_candidates = []
    for k in range(8, n - 4):
        pre_w = min(k, 12)
        before = float(hype[k - 8:k].mean())
        before_long = float(hype[k - pre_w:k].mean())
        before_bass = float(bass[k - 8:k].mean())
        min_pre_bass = float(bass[max(0, k - 4):k].min())
        after = float(hype[k:k + 4].mean())
        after_long = float(hype[k:min(n, k + 8)].mean())
        after_bass = float(bass[k:k + 4].mean())
        after_e = float(energy[k:k + 4].mean())

        jump = after - before
        bass_jump = after_bass - before_bass
        # Reject spurious ripples inside an already-saturated climax plateau.
        if before >= 0.72 and before_bass >= 0.68 and min_pre_bass >= 0.50:
            continue
        is_macro_drop = (jump > 0.17 and after >= drop_hype_floor and after_long >= drop_hype_floor - 0.04
                         and (after_bass >= drop_bass_floor or after_e >= 0.72))
        is_bass_slam = (bass_jump > 0.24 and after_bass >= max(0.65, drop_bass_floor)
                        and after >= drop_hype_floor and before_long < 0.72)
        if is_macro_drop or is_bass_slam:
            pre_hollow = max(0.0, after_bass - min_pre_bass)
            bonus = (0.06 if beats[k].get("down") else 0.0) + 0.22 * float(pre_dip[k]) + 0.18 * pre_hollow
            score = jump + 0.30 * max(0.0, bass_jump) + 0.35 * after + bonus
            drop_candidates.append((score, k, after_e, after_bass))

    drop_candidates.sort(reverse=True)
    drops = []
    for score, k, after_e, after_bass in drop_candidates:
        snapped = _refine_attack_beat(k, n, energy, bass, pre_dip, beats, after_e, after_bass)
        if all(abs(snapped - prev) >= min_drop_gap for prev in drops):
            drops.append(snapped)
    drops.sort()

    # 2. Detect Breakdowns (sharp sustained drop out of active/climax section).
    breakdowns = []
    bd_candidates = []
    for k in range(6, n - 4):
        pre = min(k, 8)
        before = float(hype[k - pre:k].mean())
        after = float(hype[k:k + 4].mean())
        b_drop = float(bass[k - pre:k].mean() - bass[k:k + 4].mean())
        if before - after > 0.20 and before > 0.52 and (b_drop > 0.16 or before - after > 0.26):
            bd_candidates.append((before - after + 0.3 * max(0.0, b_drop), k))
    bd_candidates.sort(reverse=True)
    for _, k in bd_candidates:
        snapped = _refine_fall_beat(k, n, energy, bass)
        if all(abs(snapped - prev) >= min_drop_gap for prev in breakdowns):
            breakdowns.append(snapped)
    breakdowns.sort()

    # 3. Classify 4-beat bars into macro mood sections.
    bar_size = 4
    bar_starts = list(range(0, n, bar_size))
    m = len(bar_starts)
    bar_hype = np.array([float(hype[s:min(n, s + bar_size)].mean()) for s in bar_starts])
    bar_bass = np.array([float(bass[s:min(n, s + bar_size)].mean()) for s in bar_starts])
    bar_energy = np.array([float(energy[s:min(n, s + bar_size)].mean()) for s in bar_starts])
    bar_bright = np.array([float(bright[s:min(n, s + bar_size)].mean()) for s in bar_starts])

    hi_th = max(0.56, float(np.quantile(bar_hype, 0.62)))
    lo_th = min(0.42, float(np.quantile(bar_hype, 0.30)))
    labels = []
    for idx in range(m):
        if bar_hype[idx] >= hi_th and (bar_bass[idx] >= 0.34 or bar_energy[idx] >= 0.62):
            labels.append("climax")
        elif bar_hype[idx] <= lo_th:
            labels.append("calm")
        else:
            labels.append("mid")

    # Anchor climax & buildup around confirmed drops.
    for d in drops:
        bi = d // bar_size
        for j in range(bi, min(m, bi + 8)):
            if j == bi or j == bi + 1 or bar_hype[j] >= hi_th - 0.12:
                labels[j] = "climax"
            else:
                break
        # Mark 2-4 bars leading into the drop as buildup when not already climax.
        for j in range(max(0, bi - 4), bi):
            if labels[j] != "climax":
                if j >= bi - 2 or bar_bright[j] >= 0.42 or bar_hype[j] >= lo_th:
                    labels[j] = "buildup"

    for bd in breakdowns:
        bi = bd // bar_size
        rem = bd - bi * bar_size
        # If the breakdown lands mid-to-late inside a resolving climax bar (beat 3 or 4)
        # whose leading beats are still full climax energy, keep this final bar inside the
        # climax so 8-bar musical phrases aren't chopped off at bar 7 before their cadence hit.
        prev_is_hot = (
            bi > 0
            and (labels[bi - 1] == "climax" or (bar_hype[bi - 1] >= 0.56 and bar_energy[bi - 1] >= 0.70))
        )
        if prev_is_hot and labels[bi] != "climax" and rem >= 2:
            pre_s = bi * bar_size
            pre_h = float(hype[pre_s:bd].mean())
            pre_e = float(energy[pre_s:bd].mean())
            pre_b = float(bass[pre_s:bd].mean())
            if (pre_h >= max(0.60, hi_th - 0.14) and pre_e >= 0.72) or (
                pre_h >= max(0.60, hi_th - 0.06) and (pre_e >= 0.65 or pre_b >= 0.55)
            ):
                labels[bi] = "climax"
                bi += 1
        for j in range(bi, min(m, bi + 3)):
            if labels[j] != "climax":
                labels[j] = "breakdown"

    for idx in range(m):
        if labels[idx] != "mid":
            continue
        prev_h = bar_hype[max(0, idx - 1)]
        next_h = bar_hype[min(m - 1, idx + 1)]
        if (next_h - prev_h > 0.08 or (idx + 1 < m and labels[idx + 1] == "climax")) and bar_hype[idx] < 0.72:
            labels[idx] = "buildup"
        elif bar_hype[idx] >= 0.52 and bar_bass[idx] >= 0.40:
            labels[idx] = "climax"
        else:
            labels[idx] = "calm"

    if m >= 4 and bar_hype[-1] < 0.45 and labels[-1] != "climax":
        labels[-1] = "outro"
        if m >= 6 and bar_hype[-2] < 0.42 and labels[-2] != "climax":
            labels[-2] = "outro"

    # Merge contiguous bars and absorb tiny non-structural blips.
    raw_sections = []
    for idx, mood in enumerate(labels):
        s_beat = bar_starts[idx]
        e_beat = bar_starts[idx + 1] if idx + 1 < m else n
        t0 = 0.0 if idx == 0 else float(times[s_beat])
        t1 = float(duration) if idx == m - 1 else float(times[e_beat])
        if raw_sections and raw_sections[-1]["mood"] == mood:
            raw_sections[-1]["to"] = t1
            raw_sections[-1]["endBeat"] = e_beat
        else:
            raw_sections.append({"from": t0, "to": t1, "mood": mood, "startBeat": s_beat, "endBeat": e_beat})

    sections = []
    for sec in raw_sections:
        a, b = sec["startBeat"], max(sec["startBeat"] + 1, sec["endBeat"])
        sec_hype = float(hype[a:b].mean())
        sec_energy = float(energy[a:b].mean())
        if sec["mood"] == "climax" and sec_energy < 0.46 and sec_hype < 0.58:
            sec["mood"] = "calm"
        # Absorb brief buildup/calm blips inside a sustained high-energy climax.
        is_tiny = sec["to"] - sec["from"] < 3.2
        if sections and is_tiny and sec["mood"] != "breakdown":
            if sections[-1]["mood"] == "climax" and sec_hype > 0.65:
                sections[-1]["to"] = sec["to"]
                sections[-1]["endBeat"] = sec["endBeat"]
                continue
            if sec_hype < 0.65:
                sections[-1]["to"] = sec["to"]
                sections[-1]["endBeat"] = sec["endBeat"]
                continue
        if sections and sections[-1]["mood"] == sec["mood"]:
            sections[-1]["to"] = sec["to"]
            sections[-1]["endBeat"] = sec["endBeat"]
        else:
            sections.append(sec)

    for sec in sections:
        a, b = sec["startBeat"], max(sec["startBeat"] + 1, sec["endBeat"])
        sec["from"] = round(float(sec["from"]), 4)
        sec["to"] = round(float(sec["to"]), 4)
        sec["energy"] = round(float(energy[a:b].mean()), 3)
        sec["bass"] = round(float(bass[a:b].mean()), 3)
        sec["bright"] = round(float(bright[a:b].mean()), 3)
        sec["hype"] = round(float(hype[a:b].mean()), 3)

    # 4. Assemble rich structural, emotional, and rhythmic turningPoints.
    turning = []
    occupied_times = []

    def near_any(at, radius=4.0, kinds=None):
        return any(
            abs(at - t) < radius and (kinds is None or k in kinds)
            for t, k in occupied_times
        )

    def add_tp(k, kind, intensity, detail=""):
        item = _make_tp(times, k, kind, intensity, detail)
        turning.append(item)
        occupied_times.append((item["at"], kind))

    # 4a. Structural Drops (including sustained climax entries following a buildup/calm/breakdown)
    for k in drops:
        detail = "低频骤升与主旋律爆发" if bass[k] >= 0.65 else "能量跃升爆发"
        add_tp(k, "drop", float(smooth[k:min(n, k + 4)].mean()), detail)
    for prev_sec, sec in zip(sections, sections[1:]):
        if (sec["mood"] == "climax" and prev_sec["mood"] in ("buildup", "calm", "breakdown")
                and sec["to"] - sec["from"] >= 10.0 and sec["hype"] >= drop_hype_floor - 0.05
                and sec["bass"] >= drop_bass_floor - 0.05
                and not near_any(sec["from"], radius=10.0, kinds={"drop"})):
            # Search entry window (up to first 20 beats of climax) for the peak impact attack.
            s0 = int(sec["startBeat"])
            s1 = min(n - 3, int(sec["endBeat"]), s0 + 20)
            cand = max(
                range(max(2, s0), max(s0 + 1, s1)),
                key=lambda c: float(hype[c:min(n, c + 4)].mean() - hype[max(0, c - 8):c].mean())
                + 0.35 * float(energy[c] - energy[c - 1]) + 0.35 * float(bass[c] - bass[c - 1]),
            )
            snapped = _refine_attack_beat(
                cand, n, energy, bass, pre_dip, beats,
                float(energy[cand:min(n, cand + 4)].mean()),
                float(bass[cand:min(n, cand + 4)].mean()),
            )
            if not near_any(float(times[snapped]), radius=10.0, kinds={"drop"}):
                drops.append(snapped)
                add_tp(snapped, "drop", float(smooth[snapped:min(n, snapped + 4)].mean()), "渐进攀升至高潮")
    drops.sort()

    # 4b. Tempo / phase transitions from tempoSections
    for prev_sec, sec in zip(tempo_sections_meta or (), (tempo_sections_meta or ())[1:]):
        at = float(sec["from"])
        if at <= 0.5 or at >= duration - 0.5:
            continue
        idx = int(np.argmin(np.abs(times - at)))
        bpm_a, bpm_b = float(prev_sec["bpm"]), float(sec["bpm"])
        if abs(bpm_b - bpm_a) >= 1.5:
            detail = f"{bpm_a:.0f} → {bpm_b:.0f} BPM"
            strength = min(1.0, 0.55 + abs(bpm_b - bpm_a) / 40.0)
        else:
            detail = "节拍相位切换"
            strength = 0.58
        add_tp(idx, "tempo_change", strength, detail)

    # 4c. Breakdowns
    for k in breakdowns:
        if not near_any(float(times[k]), radius=3.0, kinds={"drop"}):
            add_tp(k, "breakdown", float(max(0.25, hype[max(0, k - 4):k].mean() - hype[k:min(n, k + 4)].mean() + 0.35)),
                   "低频与能量回落")

    # 4d. Buildup starts (only genuine buildups not already saturated in climax)
    for sec in sections:
        if sec["mood"] == "buildup" and sec["from"] > 0.5 and sec["hype"] < 0.72:
            if not near_any(sec["from"], radius=3.5, kinds={"drop", "buildup_start"}):
                add_tp(int(sec["startBeat"]), "buildup_start", sec["hype"], "张力抬升铺垫")

    # 4e. Re-entries / Emotional lifts (non-drop surges: beat/vocal/melody re-entering after calm/bridge)
    reentry_candidates = []
    for k in range(8, n - 6):
        before = float(hype[k - 8:k].mean())
        after = float(hype[k:k + 6].mean())
        before_b = float(bass[k - 8:k].mean())
        after_b = float(bass[k:k + 6].mean())
        before_m = float(mid[k - 8:k].mean())
        after_m = float(mid[k:k + 6].mean())
        lift = after - before
        if before < 0.62 and (lift > 0.15 or (after_b - before_b > 0.22 and after > 0.42)
                              or (after_m - before_m > 0.22 and after > 0.42)):
            score = lift + 0.25 * max(0.0, after_b - before_b) + 0.20 * max(0.0, after_m - before_m)
            reentry_candidates.append((score, k, after, after_b))
    reentry_candidates.sort(reverse=True)
    for _, k, after, after_b in reentry_candidates:
        snapped = _refine_attack_beat(k, n, energy, bass, pre_dip, beats, float(energy[k:k + 4].mean()), after_b)
        t_at = float(times[snapped])
        if not near_any(t_at, radius=6.0, kinds={"drop", "reentry", "buildup_start"}):
            add_tp(snapped, "reentry", max(0.45, after), "配器回升推进")

    # 4f. Rhythmic shifts (sustained 4-bar onset-activity / groove density step changes)
    rhythm_candidates = []
    win_beats = 16 if n >= 48 else 8
    for k in range(win_beats, n - win_beats, 2):
        if max(float(energy[k - win_beats:k].mean()), float(energy[k:k + win_beats].mean())) < 0.18:
            continue
        d_act = float(activity[k:k + win_beats].mean() - activity[k - win_beats:k].mean())
        d_bass = float(bass[k:k + win_beats].mean() - bass[k - win_beats:k].mean())
        if abs(d_act) > 0.22 or (abs(d_act) > 0.15 and abs(d_bass) > 0.22):
            score = abs(d_act) + 0.4 * abs(d_bass) + (0.06 if beats[k].get("down") else 0.0)
            rhythm_candidates.append((score, k, d_act))
    rhythm_candidates.sort(reverse=True)
    for score, k, d_act in rhythm_candidates:
        t_at = float(times[k])
        if not near_any(t_at, radius=12.0):
            detail = "律动加密提速感" if d_act > 0 else "律动放缓减密"
            add_tp(k, "rhythm_shift", min(0.95, 0.45 + score), detail)

    # 4g. Emotional / Timbral mood shifts (4-bar mid/brightness balance turns even inside sustained sections)
    mood_candidates = []
    for k in range(win_beats, n - win_beats, 2):
        if max(float(energy[k - win_beats:k].mean()), float(energy[k:k + win_beats].mean())) < 0.18:
            continue
        d_mid = float(mid[k:k + win_beats].mean() - mid[k - win_beats:k].mean())
        d_bri = float(bright[k:k + win_beats].mean() - bright[k - win_beats:k].mean())
        delta = abs(d_mid) + abs(d_bri)
        if delta > 0.32 and max(abs(d_mid), abs(d_bri)) > 0.18:
            score = delta + (0.06 if beats[k].get("down") else 0.0)
            mood_candidates.append((score, k, d_mid, d_bri))
    mood_candidates.sort(reverse=True)
    for score, k, d_mid, d_bri in mood_candidates:
        t_at = float(times[k])
        if not near_any(t_at, radius=10.0):
            detail = "音色转亮铺开" if (d_mid + d_bri) > 0 else "音色沉潜收敛"
            add_tp(k, "mood_shift", min(0.95, 0.42 + 0.7 * score), detail)

    turning.sort(key=lambda item: item["at"])
    return sections, turning, set(drops)


def detect_tail_fade(audio, rate=RATE):
    """Detect trailing natural decay & silence so volume fade-out tracks the real tail.

    Returns ``{"from": float, "to": float, "silentFrom": float}`` in seconds,
    or ``None`` when the audio stays full-level right up to the end.
    """
    duration = len(audio) / rate
    if duration < 4.0 or not len(audio):
        return None
    step = 0.25
    block = max(1, int(round(rate * step)))
    count = len(audio) // block
    if count < 12:
        return None
    trimmed = audio[:count * block]
    if trimmed.ndim == 2:
        power = np.einsum("ij,ij->i", trimmed, trimmed).reshape(count, block).mean(axis=1) / trimmed.shape[1]
    else:
        power = (trimmed ** 2).reshape(count, block).mean(axis=1)
    rms = np.sqrt(np.maximum(power, 0.0))
    db = 20.0 * np.log10(rms + 1e-9)

    audible = db[db > -68.0]
    if len(audible) < 8:
        return None
    ref_db = float(np.quantile(audible, 0.80))
    silence_floor = max(-58.0, ref_db - 40.0)
    above = np.flatnonzero(db >= silence_floor)
    if not len(above):
        return None
    last_audible = int(above[-1])
    silent_from = min(duration, (last_audible + 1) * step + 0.25)

    # 1-second smoothed dB curve to follow natural outro decay without beat-to-beat jitter.
    smooth = np.convolve(db, np.ones(4) / 4.0, mode="same")
    end_idx = min(count - 1, last_audible)
    horizon_blocks = int(round(min(36.0, duration * 0.40) / step))
    min_idx = max(int(round(count * 0.50)), end_idx - horizon_blocks)

    # Walk backward from the end of audible audio until we hit the stable pre-decay plateau.
    plateau_idx = end_idx
    plateau_db = float(smooth[end_idx])
    lookback = max(4, int(round(2.5 / step)))  # 2.5s stability check
    for i in range(end_idx - 1, min_idx - 1, -1):
        val = float(smooth[i])
        if val > plateau_db + 0.6:
            plateau_db = val
            plateau_idx = i
        # Once clearly above the silence floor and stable for 2.5s earlier, stop climbing.
        if plateau_db >= silence_floor + 12.0 and i <= plateau_idx - lookback:
            earlier_max = float(np.max(smooth[max(min_idx, i - lookback):i + 1]))
            if earlier_max <= plateau_db + 2.2:
                break

    # Walk forward from the plateau peak to the exact break-away point into continuous decay.
    decay_idx = plateau_idx
    for j in range(plateau_idx, end_idx):
        if float(smooth[j]) >= plateau_db - 1.5:
            decay_idx = j
        elif float(smooth[min(end_idx, j + 2)]) < plateau_db - 2.5:
            break

    decay_start = decay_idx * step
    fade_to = silent_from
    has_silent_tail = (duration - silent_from) >= 0.75
    has_natural_decay = (plateau_db - float(smooth[end_idx]) >= 8.0) and (fade_to - decay_start >= 1.5)
    if not (has_silent_tail or has_natural_decay):
        return None

    # Ensure a smooth minimum fade span when audio drops abruptly into a silent tail.
    min_fade = min(2.5, max(1.0, fade_to * 0.25))
    if fade_to - decay_start < min_fade:
        decay_start = max(0.0, fade_to - min_fade)
    if fade_to - decay_start < 0.4 or fade_to <= 0.5:
        return None
    return {
        "from": round(float(decay_start), 3),
        "to": round(float(fade_to), 3),
        "silentFrom": round(float(silent_from), 3),
    }


def analyze_audio(audio, rate=RATE, *, events=None, rhythm=None, tempo_sections_meta=None):
    """Run unified music analysis on decoded stereo PCM audio.

    Returns a self-contained analysis dict with beats, bpm, tempoSections, key,
    moodSections, turningPoints, intensity, intensityStep, and duration.
    """
    mono = audio.mean(axis=1) if audio.ndim == 2 else audio
    duration = len(mono) / rate

    derived_tempo_sections = tempo_sections_meta
    if events is not None:
        beats = []
        for ev in events:
            at = float(ev["time_sec"])
            if 0.0 <= at < duration:
                is_down = bool(ev.get("downbeat"))
                beats.append({
                    "at": round(at, 6),
                    "strength": 1.0 if is_down else 0.7,
                    "role": "downbeat" if is_down else "drum",
                    "accent": bool(ev.get("accent", False)),
                    "down": is_down or bool(ev.get("accent", False)),
                })
    elif rhythm is not None and rhythm.get("beats"):
        beats = [dict(b) for b in rhythm["beats"] if 0.0 <= b["at"] < duration]
        for beat in beats:
            beat["down"] = beat.get("role") in ("downbeat", "climax") or bool(beat.get("accent", False))
        if derived_tempo_sections is None:
            derived_tempo_sections = rhythm.get("tempoSections")
    else:
        built_events, built_sections = build_beat_events(audio, rate)
        derived_tempo_sections = built_sections
        beats = []
        for ev in built_events:
            at = float(ev["time_sec"])
            if 0.0 <= at < duration:
                is_down = bool(ev.get("downbeat"))
                beats.append({
                    "at": round(at, 6),
                    "strength": 1.0 if is_down else 0.7,
                    "role": "downbeat" if is_down else "drum",
                    "accent": bool(ev.get("accent", False)),
                    "down": is_down or bool(ev.get("accent", False)),
                })

    if not beats:
        beats = [{"at": 0.0, "strength": 1.0, "role": "downbeat", "down": True}]

    times = np.array([b["at"] for b in beats], dtype=np.float64)
    period = float(np.median(np.diff(times))) if len(times) > 2 else 0.5
    bpm = round(60.0 / period, 4) if period > 0 else 120.0
    if derived_tempo_sections:
        tempos = {round(float(s["bpm"]), 4) for s in derived_tempo_sections}
        bpm = next(iter(tempos)) if len(tempos) == 1 else None

    feats = extract_beat_features(mono, times, period, duration, rate)
    hype = feats["hype"]
    for k, beat in enumerate(beats):
        beat["energy"] = round(float(feats["energy"][k]), 3)
        beat["bass"] = round(float(feats["bass"][k]), 3)
        beat["bright"] = round(float(feats["bright"][k]), 3)
        beat["hype"] = round(float(hype[k]), 3)
        beat["down"] = beat.get("role") in ("downbeat", "climax") or bool(beat.get("accent", False))

    mood_sections, turning_points, drop_set = detect_structure(
        beats, times, feats, period, duration, tempo_sections_meta=derived_tempo_sections,
    )

    tail_fade = detect_tail_fade(audio, rate)
    if tail_fade is not None and len(times):
        fade_idx = int(np.argmin(np.abs(times - tail_fade["from"])))
        to_sec = tail_fade["to"]
        to_clock = f"{int(to_sec // 60)}:{to_sec % 60:04.1f}"
        turning_points.append({
            "at": round(float(tail_fade["from"]), 4),
            "beat": fade_idx,
            "kind": "fade_out",
            "category": TURNING_POINT_META["fade_out"][0],
            "intensity": round(float(np.clip((duration - tail_fade["from"]) / max(duration, 1.0) + 0.55, 0.5, 0.95)), 3),
            "label": TURNING_POINT_META["fade_out"][1],
            "detail": f"进入尾声淡出至 {to_clock}",
        })
        turning_points.sort(key=lambda item: item["at"])

    for k, beat in enumerate(beats):
        beat["drop"] = k in drop_set
        beat["mood"] = "calm"
        if k in drop_set:
            beat["role"] = "climax"
            beat["strength"] = 1.0
            beat["down"] = True

    for sec in mood_sections:
        for k in range(sec["startBeat"], min(len(beats), sec["endBeat"])):
            beats[k]["mood"] = sec["mood"]

    for tp in turning_points:
        idx = tp.get("beat")
        if isinstance(idx, int) and 0 <= idx < len(beats):
            if tp["kind"] == "drop":
                beats[idx]["drop"] = True
                beats[idx]["role"] = "climax"
                beats[idx]["strength"] = 1.0
                beats[idx]["down"] = True
            # Keep the highest-priority turn label if multiple share a beat (drop wins).
            if "turn" not in beats[idx] or tp["kind"] == "drop":
                beats[idx]["turn"] = tp["kind"]

    grid = np.arange(0.0, duration, INTENSITY_STEP)
    curve = np.interp(grid, times, hype) if len(times) > 1 else np.full(len(grid), 0.6)
    curve = np.convolve(curve, np.ones(8) / 8, mode="same") if len(curve) > 8 else curve

    clean_sections = [
        {
            "from": s["from"], "to": s["to"], "mood": s["mood"],
            "energy": s["energy"], "bass": s["bass"], "bright": s["bright"], "hype": s["hype"],
        }
        for s in mood_sections
    ]

    result = {
        "version": 1,
        "duration": round(float(duration), 6),
        "period": round(float(period), 6),
        "bpm": bpm,
        "key": estimate_key(mono, rate),
        "beats": beats,
        "moodSections": clean_sections,
        "turningPoints": turning_points,
        "intensity": [round(float(v), 3) for v in curve],
        "intensityStep": INTENSITY_STEP,
    }
    if derived_tempo_sections:
        result["tempoSections"] = derived_tempo_sections
    if tail_fade is not None:
        result["tailFade"] = tail_fade
    return result


def analyze_file(path, *, clip=None, rhythm=None, rate=RATE):
    """Decode and analyze an audio file in a single call."""
    audio = decode_audio(path, clip=clip, rate=rate)
    return analyze_audio(audio, rate, rhythm=rhythm)


def has_structural_analysis(rhythm):
    """Return True when a rhythm dict already carries full one-pass structural analysis."""
    if not isinstance(rhythm, dict):
        return False
    beats = rhythm.get("beats")
    return (
        isinstance(beats, list) and bool(beats)
        and "moodSections" in rhythm
        and "turningPoints" in rhythm
        and "energy" in beats[0]
        and "hype" in beats[0]
    )


def trim_structural_fields(rhythm, start, duration, trimmed_beats):
    """Clip moodSections, turningPoints, intensity, and key onto [start, start + duration)."""
    end = round(start + duration, 6)
    extra = {}
    if "key" in rhythm and rhythm["key"] is not None:
        extra["key"] = dict(rhythm["key"])
    if "moodSections" in rhythm:
        sections = []
        for sec in rhythm["moodSections"]:
            left = round(max(0.0, sec["from"] - start), 4)
            right = round(min(duration, sec["to"] - start), 4)
            if right - left > 1e-4:
                sections.append({**sec, "from": left, "to": right})
        extra["moodSections"] = sections
    if "turningPoints" in rhythm:
        beat_times = [b["at"] for b in trimmed_beats]
        tps = []
        for tp in rhythm["turningPoints"]:
            at = tp["at"]
            if start - 1e-6 <= at < end:
                rel = round(max(0.0, at - start), 4)
                idx = 0
                if beat_times:
                    pos = bisect_left(beat_times, rel)
                    if pos >= len(beat_times):
                        idx = len(beat_times) - 1
                    elif pos > 0 and abs(beat_times[pos - 1] - rel) <= abs(beat_times[pos] - rel):
                        idx = pos - 1
                    else:
                        idx = pos
                tps.append({**tp, "at": rel, "beat": idx})
        extra["turningPoints"] = tps
    if "intensity" in rhythm and rhythm["intensity"]:
        step = float(rhythm.get("intensityStep", INTENSITY_STEP))
        values = rhythm["intensity"]
        i0 = max(0, int(round(start / step)))
        i1 = min(len(values), max(i0 + 1, int(math.ceil(end / step))))
        extra["intensity"] = list(values[i0:i1])
        extra["intensityStep"] = step
    tail = rhythm.get("tailFade")
    if isinstance(tail, dict) and "from" in tail and "to" in tail:
        rel_from = round(max(0.0, float(tail["from"]) - start), 3)
        rel_to = round(min(duration, float(tail["to"]) - start), 3)
        rel_silent = round(min(duration, float(tail.get("silentFrom", tail["to"])) - start), 3)
        # Only carry tailFade into the clip if the clip actually reaches into the tail decay.
        if float(tail["from"]) < end - 0.25 and rel_to - rel_from >= 0.4 and rel_to > 0.5:
            extra["tailFade"] = {"from": rel_from, "to": rel_to, "silentFrom": max(rel_to, rel_silent)}
    return extra
