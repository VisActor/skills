"""Multi-track & in-track music range resolution, downbeat snapping, loudness matching, and stitching."""

import hashlib
import json
import math
import re
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np
from rhythm_music import (
    INTENSITY_STEP,
    RATE,
    analyze_file,
    decode_audio,
    fixed_beat_grid,
    has_structural_analysis,
)
from story import require

from hype import soundlib
from hype.audio_dsp import biquad_lowpass, measure_lufs
from hype.audio_dsp import db as _db

ANALYSIS_CACHE_DIR = Path.home() / ".cache" / "rhythm-chart" / "analysis"
_BARS_RE = re.compile(r"^\+(\d+)bars$")

TARGET_CLIP_LUFS = -14.0


def extract_landmarks(info):
    """Build deterministic landmark table ``{'start': 0.0, 'drop:1': 57.93, ...}`` from music analysis."""
    duration = float(info.get("duration") or 0.0)
    lm = {"start": 0.0, "end": round(duration, 4)}
    counts = {}
    kind_alias = {
        "drop": "drop",
        "buildup_start": "buildup",
        "breakdown": "breakdown",
        "reentry": "reentry",
        "fade_out": "fade",
    }
    for tp in info.get("turningPoints") or ():
        alias = kind_alias.get(tp.get("kind"))
        if not alias:
            continue
        counts[alias] = counts.get(alias, 0) + 1
        lm[f"{alias}:{counts[alias]}"] = round(float(tp["at"]), 4)
    # Fallback fade:1 from tailFade if turningPoints didn't emit fade_out.
    tail = info.get("tailFade")
    if "fade:1" not in lm and isinstance(tail, dict) and tail.get("start") is not None:
        lm["fade:1"] = round(float(tail["start"]), 4)
    # Mood section landmarks: calm:k, climax:k, plus buildup/breakdown fallback if missing from turningPoints.
    sec_counts = {}
    for sec in info.get("moodSections") or ():
        mood = sec.get("mood")
        if mood not in ("calm", "climax", "buildup", "breakdown"):
            continue
        sec_counts[mood] = sec_counts.get(mood, 0) + 1
        key = f"{mood}:{sec_counts[mood]}"
        if key not in lm:
            lm[key] = round(float(sec["from"]), 4)
    return lm


def _file_sig(path: Path):
    st = path.stat()
    raw = f"{path.resolve()}:{st.st_size}:{st.st_mtime_ns}:v4"
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def _extract_percussive_onsets(audio_path, beats, rate=RATE):
    """Extract crisp sub-beat percussive transients & per-beat kick activity via fast numpy STFT."""
    try:
        audio = decode_audio(audio_path)
    except Exception:
        return []
    if audio is None or len(audio) < 4096:
        return []
    mono = audio.mean(axis=1) if audio.ndim == 2 else audio
    mono = np.asarray(mono, dtype=np.float32)
    n_fft = 2048 if rate <= 24000 else 4096
    hop = max(128, int(round(rate * 0.0116)))
    if len(mono) <= n_fft + hop * 4:
        return []
    win = np.hanning(n_fft).astype(np.float32)
    n_frames = (len(mono) - n_fft) // hop
    frames = np.lib.stride_tricks.as_strided(
        mono,
        shape=(n_frames, n_fft),
        strides=(mono.strides[0] * hop, mono.strides[0]),
    ) * win
    spec = np.abs(np.fft.rfft(frames, axis=1))
    freqs = np.fft.rfftfreq(n_fft, 1.0 / rate)

    kick_mask = (freqs >= 42.0) & (freqs <= 145.0)
    mid_mask = (freqs >= 350.0) & (freqs <= 4200.0)
    kick_e = spec[:, kick_mask].mean(axis=1) if np.any(kick_mask) else np.zeros(n_frames, dtype=np.float32)
    mid_e = spec[:, mid_mask].mean(axis=1) if np.any(mid_mask) else np.zeros(n_frames, dtype=np.float32)

    kick_flux = np.maximum(0.0, np.diff(kick_e, prepend=kick_e[0]))
    mid_flux = np.maximum(0.0, np.diff(mid_e, prepend=mid_e[0]))
    p96_k = float(np.percentile(kick_flux, 96)) + 1e-9
    p96_m = float(np.percentile(mid_flux, 96)) + 1e-9
    kick_norm = np.clip(kick_flux / p96_k, 0.0, 2.5)
    mid_norm = np.clip(mid_flux / p96_m, 0.0, 2.5)
    flux = kick_norm + 0.65 * mid_norm

    frame_dt = hop / float(rate)
    center_offset = 0.5 * n_fft / float(rate)

    # Annotate every beat with local kick strength (±85 ms) so kick-less vocal breaks are detected.
    win_half = max(1, int(round(0.085 / frame_dt)))
    for b in beats or ():
        bt = float(b.get("at", 0.0))
        fi = int(round((bt - center_offset) / frame_dt))
        lo = max(0, fi - win_half)
        hi = min(n_frames, fi + win_half + 1)
        k_val = float(np.max(kick_norm[lo:hi])) if hi > lo else 0.0
        b["kick"] = round(min(1.5, k_val), 3)

    min_d = max(4, int(round(0.104 / frame_dt)))
    beat_ts = np.asarray([float(b.get("at", 0.0)) for b in (beats or ())], dtype=np.float64)
    onsets = []
    last_i = -min_d - 1
    for i in range(2, n_frames - 2):
        v = float(flux[i])
        if v < 0.48:
            continue
        lo = max(0, i - min_d)
        hi = min(n_frames, i + min_d + 1)
        if v >= float(np.max(flux[lo:hi])) and (i - last_i) >= min_d:
            t_sec = i * frame_dt + center_offset
            # Snap beat-proximate transients (±42 ms) onto exact beat timestamps to eliminate STFT window lag.
            if len(beat_ts):
                bi = int(np.searchsorted(beat_ts, t_sec))
                best_bt = None
                best_err = 0.042
                for cand_bi in (bi - 1, bi):
                    if 0 <= cand_bi < len(beat_ts):
                        err = abs(float(beat_ts[cand_bi]) - t_sec)
                        if err <= best_err:
                            best_err = err
                            best_bt = float(beat_ts[cand_bi])
                if best_bt is not None:
                    t_sec = best_bt
            if onsets and t_sec <= onsets[-1]["at"] + 0.06:
                continue
            onsets.append({
                "at": round(float(t_sec), 6),
                "s": round(min(3.0, v), 3),
                "k": round(float(min(1.8, kick_norm[i])), 3),
            })
            last_i = i
    return onsets


def _analyze_soundlib_track(track_id):
    entry = soundlib.get(track_id)
    require(entry is not None, f"找不到音效库音轨：{track_id}")
    bpm = float(entry.bpm or 120.0)
    period = 60.0 / bpm
    duration = max(float(entry.seconds), 4 * period)
    raw_beats = fixed_beat_grid(bpm, 0.0, duration)
    beats = []
    for idx, b in enumerate(raw_beats):
        bt = float(b["at"]) if isinstance(b, dict) else float(b)
        beats.append({
            "at": round(bt, 6),
            "strength": 1.0 if idx % 4 == 0 else 0.72,
            "role": "downbeat" if idx % 4 == 0 else "drum",
            "down": idx % 4 == 0,
            "kick": 0.85 if idx % 4 == 0 else 0.72,
            "energy": 0.78, "bass": 0.78, "hype": 0.78,
            "mood": "climax", "drop": idx == 0,
        })
    key_obj = None
    if entry.key and entry.key in soundlib.CANONICAL_KEYS:
        key_obj = {
            "tonic": soundlib.CANONICAL_KEYS.index(entry.key),
            "mode": "minor" if entry.mode == "minor" else "major",
            "name": f"{entry.key} {'minor' if entry.mode == 'minor' else 'major'}",
            "confidence": 1.0,
        }
    info = {
        "track": track_id,
        "source": "soundlib",
        "entry": entry,
        "path": soundlib.SOUNDS_DIR / entry.path,
        "duration": duration,
        "bpm": bpm,
        "period": period,
        "tempoSections": [{"from": 0.0, "to": duration, "bpm": bpm, "firstBeat": 0.0}],
        "beats": beats,
        "onsets": [{"at": round(b["at"], 4), "s": b["strength"], "k": b["kick"]} for b in beats],
        "key": key_obj,
        "moodSections": [{"from": 0.0, "to": duration, "mood": "climax", "energy": 0.78, "bass": 0.78, "hype": 0.78}],
        "turningPoints": [{"at": 0.0, "beat": 0, "kind": "drop", "intensity": 0.8}],
        "intensity": [0.78] * max(1, int(math.ceil(duration / INTENSITY_STEP))),
        "intensityStep": INTENSITY_STEP,
    }
    info["landmarks"] = extract_landmarks(info)
    return info


def analyze_track(track_id, *, uploads=None, base_dir=None, use_cache=True):
    """Analyze a catalogue track, uploaded/local audio file, or ``sounds:...`` loop."""
    if str(track_id).startswith("sounds:"):
        return _analyze_soundlib_track(track_id)

    from rhythm_catalogue import TRACKS, track_beats, track_path

    from hype.cli import song_rhythm

    uploads = uploads or {}
    beatmap = None
    if track_id in TRACKS:
        audio_path = track_path(track_id)
        beatmap = track_beats(track_id)
    elif track_id in uploads:
        audio_path = Path(uploads[track_id])
    elif track_id.startswith("upload:") and track_id.removeprefix("upload:") in uploads:
        audio_path = Path(uploads[track_id.removeprefix("upload:")])
    else:
        cand = Path(track_id)
        if not cand.is_absolute() and base_dir:
            cand = Path(base_dir) / cand
        audio_path = cand
    require(audio_path.is_file(), f"找不到音乐文件：{track_id}")

    cache_file = ANALYSIS_CACHE_DIR / f"{_file_sig(audio_path)}.json"
    if use_cache and cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["track"] = track_id
            cached["source"] = "file"
            cached["path"] = audio_path
            cached["landmarks"] = extract_landmarks(cached)
            return cached
        except (OSError, ValueError, KeyError):
            pass

    with TemporaryDirectory() as folder:
        _, rhythm = song_rhythm(audio_path, beatmap, None, Path(folder), timbre="none")
    if has_structural_analysis(rhythm):
        info = dict(rhythm)
    else:
        info = analyze_file(audio_path, rhythm=rhythm)
    beats = [dict(b) for b in info.get("beats") or ()]
    for b in beats:
        b.setdefault("down", b.get("role") in ("downbeat", "climax") or bool(b.get("accent", False)))
        b.setdefault("drop", b.get("turn") == "drop" or b.get("role") == "climax")
        b.setdefault("mood", "calm")
    times = [b["at"] for b in beats]
    period = float(info.get("period") or (float(np.median(np.diff(times))) if len(times) > 2 else 0.5))
    bpm = info.get("bpm") or (round(60.0 / period, 2) if period > 0 else 120.0)
    onsets = _extract_percussive_onsets(audio_path, beats)
    result = {
        "track": track_id,
        "source": "file",
        "path": audio_path,
        "duration": float(info["duration"]),
        "bpm": float(bpm),
        "period": period,
        "tempoSections": list(info.get("tempoSections") or []),
        "beats": beats,
        "onsets": onsets,
        "key": info.get("key"),
        "tailFade": info.get("tailFade"),
        "moodSections": list(info.get("moodSections") or []),
        "turningPoints": list(info.get("turningPoints") or []),
        "intensity": list(info.get("intensity") or []),
        "intensityStep": float(info.get("intensityStep", INTENSITY_STEP)),
    }
    if use_cache:
        try:
            ANALYSIS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            serializable = {k: v for k, v in result.items() if k not in ("path", "track", "source")}
            cache_file.write_text(json.dumps(serializable, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    result["landmarks"] = extract_landmarks(result)
    return result


def _period_at(info, t):
    for sec in info.get("tempoSections") or ():
        if sec["from"] <= t <= sec["to"] and sec.get("bpm", 0) > 0:
            return 60.0 / float(sec["bpm"])
    return float(info.get("period") or 0.5)


def _snap_downbeat(info, t, *, max_beats=1.25):
    """Snap ``t`` to the nearest downbeat within ``max_beats`` beats of ``info``."""
    beats = info.get("beats") or ()
    period = _period_at(info, t)
    limit = max_beats * period
    downs = [float(b["at"]) for b in beats if b.get("down") or b.get("role") in ("downbeat", "climax")]
    if not downs:
        downs = [float(b["at"]) for b in beats]
    if not downs:
        return round(float(t), 6)
    best = min(downs, key=lambda x: abs(x - t))
    return round(best if abs(best - t) <= limit else float(t), 6)


def resolve_time_token(info, token, *, ref_from=None, prev_to=None, allow_loop=False):
    """Resolve a numeric seconds value, landmark, or ``+Nbars`` token into track seconds."""
    if isinstance(token, (int, float)):
        val = float(token)
        if not allow_loop:
            require(0.0 <= val <= info["duration"] + 0.05,
                    f"音乐时刻 {val:.2f}s 超出曲目 {info['track']} 时长 {info['duration']:.2f}s。")
            val = min(val, info["duration"])
        return val
    s = str(token).strip()
    m_bars = _BARS_RE.match(s)
    if m_bars:
        bars = int(m_bars.group(1))
        if bars == 0:
            require(prev_to is not None, "首段不能使用 from: '+0bars'。")
            return float(prev_to)
        require(ref_from is not None, "'+Nbars' 只能用于 to 字段。")
        period = _period_at(info, ref_from)
        target = ref_from + bars * 4.0 * period
        if not allow_loop and target > info["duration"]:
            target = info["duration"]
        return target
    lm = info["landmarks"]
    if s in lm:
        return float(lm[s])
    raise ValueError(f"曲目 {info['track']} 无法解析音乐地标：{s}（可用：{', '.join(sorted(lm.keys()))}）")


def resolve_music_plan(sections, *, uploads=None, base_dir=None, track_cache=None):
    """Resolve all sections' ``music`` ranges onto one contiguous film timeline.

    Returns ``{"segments": [...], "tracks": {...}, "duration": float, "beats": [...],
               "moodSections": [...], "turningPoints": [...], "seams": [...], "intensity": [...]}``.
    """
    tracks = dict(track_cache or {})
    segments = []
    seams = []
    film_cursor = 0.0
    prev_seg = None

    for idx, sec in enumerate(sections):
        m = sec["music"]
        tid = m["track"]
        if tid not in tracks:
            tracks[tid] = analyze_track(tid, uploads=uploads, base_dir=base_dir)
        info = tracks[tid]
        allow_loop = info["source"] == "soundlib"

        from_tok = m["from"]
        to_tok = m["to"]
        same_as_prev = prev_seg is not None and prev_seg["track"] == tid

        if from_tok == "+0bars":
            require(same_as_prev, f"章节 {sec['id']} 使用 from: '+0bars' 时，必须与上一段使用同一曲目。")
            src_from = prev_seg["src_to"]
            snapped_from = src_from
        else:
            raw_from = resolve_time_token(info, from_tok, allow_loop=allow_loop)
            if from_tok == "start" or raw_from <= 0.05:
                snapped_from = 0.0
            elif same_as_prev and abs(raw_from - prev_seg["src_to"]) < 0.05:
                snapped_from = prev_seg["src_to"]
            else:
                snapped_from = _snap_downbeat(info, raw_from)

        raw_to = resolve_time_token(info, to_tok, ref_from=snapped_from, allow_loop=allow_loop)
        if to_tok == "end" or (not allow_loop and abs(raw_to - info["duration"]) < 0.05):
            snapped_to = info["duration"]
        elif allow_loop and raw_to > info["duration"]:
            # Exact bar multiple for looped soundlib clips
            period = _period_at(info, snapped_from)
            bars_n = max(1, round((raw_to - snapped_from) / (4.0 * period)))
            snapped_to = round(snapped_from + bars_n * 4.0 * period, 6)
        else:
            snapped_to = _snap_downbeat(info, raw_to)

        seg_len = snapped_to - snapped_from
        period = _period_at(info, snapped_from)
        require(seg_len >= max(1.5, 1.5 * period),
                f"章节 {sec['id']} 音乐区间过短（{snapped_from:.2f}s → {snapped_to:.2f}s，仅 {seg_len:.2f}s）。")

        if prev_seg is None:
            seam_kind = "start"
        elif same_as_prev and abs(snapped_from - prev_seg["src_to"]) < 0.05:
            seam_kind = "continue"
        elif same_as_prev:
            seam_kind = "jump"
        else:
            seam_kind = "switch"

        t0 = round(film_cursor, 6)
        t1 = round(film_cursor + seg_len, 6)
        film_cursor = t1

        # Slice & shift beats, moods, turning points into absolute film time [t0, t1]
        seg_beats = []
        if allow_loop and snapped_to > info["duration"]:
            t_b = 0.0
            k_b = 0
            while t_b < seg_len - 1e-4:
                seg_beats.append({
                    "at": round(t0 + t_b, 6),
                    "strength": 1.0 if k_b % 4 == 0 else 0.72,
                    "role": "downbeat" if k_b % 4 == 0 else "drum",
                    "down": k_b % 4 == 0,
                    "energy": 0.78, "bass": 0.78, "hype": 0.78,
                    "mood": "climax", "drop": k_b == 0,
                })
                k_b += 1
                t_b = k_b * period
        else:
            for b in info["beats"]:
                if snapped_from - 1e-4 <= b["at"] < snapped_to - 1e-4:
                    nb = dict(b)
                    nb["at"] = round(t0 + (b["at"] - snapped_from), 6)
                    seg_beats.append(nb)

        seg_onsets = []
        if allow_loop and snapped_to > info["duration"]:
            seg_onsets = [{"at": round(b["at"], 6), "s": b["strength"], "k": b.get("kick", 0.78)} for b in seg_beats]
        else:
            for o in info.get("onsets") or ():
                if snapped_from - 0.03 <= o["at"] < snapped_to - 0.03:
                    seg_onsets.append({
                        "at": round(t0 + (o["at"] - snapped_from), 6),
                        "s": o["s"],
                        "k": o["k"],
                    })

        seg_moods = []
        for ms in info.get("moodSections") or ():
            a = max(snapped_from, float(ms["from"]))
            b = min(snapped_to, float(ms["to"]))
            if b > a + 0.05:
                seg_moods.append({
                    **ms,
                    "from": round(t0 + (a - snapped_from), 4),
                    "to": round(t0 + (b - snapped_from), 4),
                })
        if not seg_moods:
            seg_moods.append({"from": round(t0, 4), "to": round(t1, 4), "mood": "climax", "energy": 0.7, "bass": 0.7, "hype": 0.7})

        seg_tps = []
        for tp in info.get("turningPoints") or ():
            if snapped_from - 0.05 <= tp["at"] <= snapped_to + 0.05:
                seg_tps.append({**tp, "at": round(t0 + (tp["at"] - snapped_from), 4)})

        # Resolve section-relative landmark times (for peak.on)
        seg_landmarks = {}
        for k_lm, v_lm in info["landmarks"].items():
            if snapped_from - 0.05 <= v_lm <= snapped_to + 0.05:
                seg_landmarks[k_lm] = round(t0 + (v_lm - snapped_from), 6)

        seg = {
            "index": idx,
            "sectionId": sec["id"],
            "track": tid,
            "source": info["source"],
            "path": info["path"],
            "src_from": round(snapped_from, 6),
            "src_to": round(snapped_to, 6),
            "t0": t0,
            "t1": t1,
            "duration": round(seg_len, 6),
            "gain": float(m.get("gain", 0.0)),
            "seam": seam_kind,
            "transition": sec.get("transition") or ("cut" if idx == 0 else "breath"),
            "enter": sec.get("enter") or "drop",
            "exit": sec.get("exit") or "pivot",
            "igniteGap": float(sec.get("igniteGap") or 0.0),
            "aftermathDur": float(sec.get("aftermathDur") or 0.0),
            "rewindDur": float(sec.get("rewindDur") or 0.0),
            "freezeDur": float(sec.get("freezeDur") or 0.0),
            "intoRanking": bool(sec.get("intoRanking")),
            "holdOutro": float(sec.get("holdOutro") or 0.0),
            "period": round(period, 6),
            "bpm": round(60.0 / period, 2),
            "key": info.get("key"),
            "beats": seg_beats,
            "onsets": seg_onsets,
            "moodSections": seg_moods,
            "turningPoints": seg_tps,
            "landmarks": seg_landmarks,
        }
        segments.append(seg)
        if idx > 0 and seam_kind != "continue":
            seams.append({
                "at": t0, "kind": seam_kind, "transition": seg["transition"],
                "fromSection": prev_seg["sectionId"], "toSection": sec["id"],
                "fromTrack": prev_seg["track"], "toTrack": tid,
                "fromKey": (prev_seg["key"] or {}).get("name"),
                "toKey": (seg["key"] or {}).get("name"),
            })
        prev_seg = seg

    # Merge beats across segments, deduplicating near-coincident seam beats (< 60 ms).
    merged_beats = []
    for seg in segments:
        for b in seg["beats"]:
            if merged_beats and abs(b["at"] - merged_beats[-1]["at"]) < 0.06:
                if b.get("down") and not merged_beats[-1].get("down"):
                    merged_beats[-1] = b
                continue
            merged_beats.append(b)
    merged_moods = [m for seg in segments for m in seg["moodSections"]]
    merged_tps = [tp for seg in segments for tp in seg["turningPoints"]]

    # Build unified intensity curve on INTENSITY_STEP grid.
    total_dur = round(film_cursor, 6)
    grid = np.arange(0.0, total_dur, INTENSITY_STEP)
    if len(merged_beats) >= 2 and len(grid):
        bt = np.array([b["at"] for b in merged_beats], dtype=np.float64)
        bh = np.array([float(b.get("hype", b.get("energy", 0.6))) for b in merged_beats], dtype=np.float32)
        curve = np.interp(grid, bt, bh)
        if len(curve) > 6:
            curve = np.convolve(curve, np.ones(6) / 6.0, mode="same")
        intensity = [round(float(v), 3) for v in curve]
    else:
        intensity = [0.6] * max(1, len(grid))

    return {
        "duration": total_dur,
        "segments": segments,
        "seams": seams,
        "tracks": tracks,
        "beats": merged_beats,
        "moodSections": merged_moods,
        "turningPoints": merged_tps,
        "intensity": intensity,
        "intensityStep": INTENSITY_STEP,
        "period": segments[0]["period"] if segments else 0.5,
    }


def loudness_match(samples, target_lufs=TARGET_CLIP_LUFS, extra_db=0.0, rate=RATE):
    """Scale stereo ``samples`` to ``target_lufs + extra_db`` (clamped to ±14 dB adjustment)."""
    if len(samples) == 0:
        return samples, target_lufs
    measured = measure_lufs(samples, rate=rate)
    adj_db = float(np.clip(target_lufs - measured, -14.0, 14.0)) + float(extra_db)
    return (samples * _db(adj_db)).astype(np.float32), measured


def _bridge_exit(tail_samples, rate=RATE):
    """Short, full-energy exit (~0.40s) before a beat-locked cinema Hit + BGM drop (RBJ biquad)."""
    n = len(tail_samples)
    if n < 64:
        return tail_samples
    breath = max(16, min(n // 2, int(0.08 * rate)))
    body_n = n - breath
    fc = np.geomspace(16000.0, 1400.0, n)
    filtered = biquad_lowpass(tail_samples, fc, q=0.707, rate=rate)
    u_body = np.linspace(0.0, 1.0, body_n, dtype=np.float32)
    env_body = 1.0 - 0.18 * (u_body ** 1.4)
    u_br = np.cos(np.linspace(0.0, np.pi / 2.0, breath, dtype=np.float32))
    env = np.concatenate([env_body, float(env_body[-1] if body_n else 1.0) * u_br])[:, None]
    return (filtered * env).astype(np.float32)


def _pivot_exit(tail_samples, rate=RATE):
    """Smooth RBJ biquad low-pass sweep (16 kHz -> 420 Hz) for pivot chapter seams."""
    n = len(tail_samples)
    if n < 64:
        return tail_samples
    fc = np.geomspace(16000.0, 420.0, n)
    filtered = biquad_lowpass(tail_samples, fc, q=0.707, rate=rate)
    u = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = np.maximum(0.0, np.cos(u * (np.pi / 2.0))) ** 1.25
    return (filtered * env[:, None]).astype(np.float32)


def _melt_tail(tail_samples, rate=RATE):
    """Smooth progressive RBJ biquad low-pass + exponential melt into a cinematic breath."""
    n = len(tail_samples)
    if n < 64:
        return tail_samples
    fc = np.geomspace(16000.0, 480.0, n)
    filtered = biquad_lowpass(tail_samples, fc, q=0.707, rate=rate)
    inhale = max(16, int(min(0.18 * rate, n * 0.12)))
    ramp_n = n - inhale
    ramp = np.linspace(1.0, 0.10, ramp_n, dtype=np.float32) ** 1.5
    tail_env = np.linspace(0.10, 0.0, inhale, dtype=np.float32) ** 1.4
    env = np.concatenate([ramp, tail_env])[:, None]
    return (filtered * env).astype(np.float32)


def tape_stop(tail_samples, rate=RATE):
    """Apply a vinyl/tape slow-down & gentle low-pass effect over ``tail_samples``."""
    n = len(tail_samples)
    if n < 64:
        return tail_samples
    u = np.linspace(0.0, 1.0, n, dtype=np.float64)
    # Instantaneous playback speed decelerates from 1.0 down to 0.08: integral of (1 - 0.92 u^1.5)
    pos = (u - 0.92 * (u ** 2.5) / 2.5) * (n - 1)
    pos = np.clip(pos, 0.0, n - 1.001)
    idx = pos.astype(np.int64)
    frac = (pos - idx).astype(np.float32)[:, None]
    out = tail_samples[idx] * (1.0 - frac) + tail_samples[idx + 1] * frac
    fade = np.linspace(1.0, 0.05, n, dtype=np.float32) ** 1.4
    return (out * fade[:, None]).astype(np.float32)


_CLIP_PCM_CACHE = OrderedDict()
_CLIP_PCM_LOCK = Lock()
_CLIP_PCM_MAX = 24


def _decode_segment(seg, rate=RATE):
    """Decode exact sample count for ``seg`` (looping seamlessly if it's a short soundlib loop)."""
    target_n = int(round(seg["duration"] * rate))
    if seg["source"] == "soundlib":
        full = soundlib.load(seg["track"], rate=rate)
        if len(full) == 0:
            return np.zeros((target_n, 2), dtype=np.float32)
        start_s = int(round(seg["src_from"] * rate)) % len(full)
        chunks = []
        need = target_n
        pos = start_s
        while need > 0:
            avail = len(full) - pos
            take = min(need, avail)
            chunks.append(full[pos:pos + take])
            need -= take
            pos = 0
        arr = np.concatenate(chunks, axis=0)
    else:
        p = Path(seg["path"])
        cache_key = None
        try:
            st = p.stat()
            cache_key = (
                str(p.resolve()), st.st_mtime_ns, st.st_size,
                round(float(seg["src_from"]), 3), round(float(seg["duration"]), 3), int(rate),
            )
        except OSError:
            cache_key = None
        if cache_key is not None:
            with _CLIP_PCM_LOCK:
                hit = _CLIP_PCM_CACHE.get(cache_key)
                if hit is not None:
                    _CLIP_PCM_CACHE.move_to_end(cache_key)
                    return hit
        arr = decode_audio(seg["path"], clip={"start": seg["src_from"], "duration": seg["duration"]}, rate=rate)
        if len(arr) > target_n:
            arr = arr[:target_n]
        elif len(arr) < target_n:
            pad = np.zeros((target_n - len(arr), 2), dtype=np.float32)
            arr = np.concatenate([arr, pad], axis=0)
        arr = np.ascontiguousarray(arr, dtype=np.float32)
        if cache_key is not None:
            with _CLIP_PCM_LOCK:
                _CLIP_PCM_CACHE[cache_key] = arr
                _CLIP_PCM_CACHE.move_to_end(cache_key)
                while len(_CLIP_PCM_CACHE) > _CLIP_PCM_MAX:
                    _CLIP_PCM_CACHE.popitem(last=False)
        return arr
    if len(arr) > target_n:
        arr = arr[:target_n]
    elif len(arr) < target_n:
        pad = np.zeros((target_n - len(arr), 2), dtype=np.float32)
        arr = np.concatenate([arr, pad], axis=0)
    return arr.astype(np.float32)


def _shape_chapter_hold_tail(tail_samples, rate=RATE):
    """Shape a chapter-end frozen hold window into an atmospheric RBJ-biquad breakdown valley."""
    n = len(tail_samples)
    if n < 256:
        return _melt_tail(tail_samples, rate=rate)
    punch_n = min(n // 5, int(0.18 * rate))
    dip_n = min(n // 4, int(0.48 * rate))
    inhale_n = min(n // 5, int(0.18 * rate))
    bed_n = max(0, n - punch_n - dip_n - inhale_n)

    env = np.ones(n, dtype=np.float32)
    fc = np.full(n, 16000.0, dtype=np.float64)
    bed_gain = 0.26  # ~ -11.7 dB warm breakdown bed

    p1 = punch_n
    p2 = p1 + dip_n
    p3 = p2 + bed_n
    if dip_n > 1:
        u_dip = np.linspace(0.0, 1.0, dip_n, dtype=np.float32)
        s_dip = u_dip * u_dip * (3.0 - 2.0 * u_dip)
        env[p1:p2] = 1.0 - (1.0 - bed_gain) * s_dip
        fc[p1:p2] = 16000.0 * ((420.0 / 16000.0) ** s_dip)
    if bed_n > 0:
        u_bed = np.linspace(0.0, 1.0, bed_n, dtype=np.float32)
        env[p2:p3] = bed_gain * (1.0 - 0.55 * (u_bed ** 1.4))
        fc[p2:p3] = 420.0
    if inhale_n > 0:
        end_gain = float(env[p3 - 1]) if p3 > 0 else bed_gain
        u_in = np.linspace(1.0, 0.0, inhale_n, dtype=np.float32) ** 1.5
        env[p3:] = end_gain * u_in
        fc[p3:] = 340.0

    filtered = biquad_lowpass(tail_samples, fc, q=0.707, rate=rate)
    return (filtered * env[:, None]).astype(np.float32)


def _overlay_segment_clicks(buf, seg, click_timbre, rate=RATE, *, skip_head_s=0.0):
    """Overlay metronome clicks onto a segment's beat grid (accents crisp, light beats subtle)."""
    if not click_timbre or click_timbre == "none":
        return buf
    try:
        from rhythm_clicks import click_wave
    except ImportError:
        return buf
    w_norm = click_wave(rate, False, click_timbre)
    w_down = click_wave(rate, True, click_timbre)
    gain_down = _db(-10.0)
    gain_norm = _db(-18.0)
    t0 = float(seg["t0"])
    skip_n = int(round(max(0.0, skip_head_s) * rate))
    n = len(buf)
    out = buf.copy()
    for b in seg.get("beats") or ():
        pos = int(round((float(b["at"]) - t0) * rate))
        if pos < skip_n or pos >= n:
            continue
        is_accent = bool(b.get("down") or b.get("accent"))
        w = w_down if is_accent else w_norm
        g = gain_down if is_accent else gain_norm
        end = min(n, pos + len(w))
        if end > pos:
            wave_slice = (w[:end - pos] * g).astype(np.float32)[:, None]
            out[pos:end] += wave_slice
    from hype.audio_dsp import soft_clip
    return soft_clip(out, knee=0.88, headroom=0.09)


def stitch_audio(music_plan, *, rate=RATE, click_timbre=None, pcm_cache=None):
    """Decode, loudness-match, apply seam envelopes, and concatenate all segments into one stereo track."""
    from hype.sfx import reverb_freeze

    segments = music_plan["segments"]
    if not segments:
        return np.zeros((0, 2), dtype=np.float32), []
    total_n = int(round(music_plan["duration"] * rate))
    out = np.zeros((total_n, 2), dtype=np.float32)
    clip_report = []

    # Decode each unique file track ONCE (or reuse caller-provided pcm_cache) when multiple chapters slice the same song.
    path_counts = {}
    for seg in segments:
        if seg.get("source") != "soundlib" and seg.get("path"):
            key = str(Path(seg["path"]))
            path_counts[key] = path_counts.get(key, 0) + 1
    decoded_tracks = {str(Path(k)): v for k, v in (pcm_cache or {}).items() if v is not None}

    # Decode uncached unique tracks & clip slices concurrently to hide FFmpeg subprocess startup.
    decode_full_keys = [
        key for key, cnt in path_counts.items()
        if cnt >= 2 and key not in decoded_tracks
    ]
    if decode_full_keys:
        if len(decode_full_keys) == 1:
            decoded_tracks[decode_full_keys[0]] = decode_audio(decode_full_keys[0], rate=rate)
        else:
            with ThreadPoolExecutor(max_workers=min(6, len(decode_full_keys))) as pool:
                futs = {pool.submit(decode_audio, k, rate=rate): k for k in decode_full_keys}
                for fut, k in futs.items():
                    decoded_tracks[k] = fut.result()

    gain_by_seg = []
    raw_clips = [None] * len(segments)
    pending_clip_idxs = []
    for idx, seg in enumerate(segments):
        if seg.get("source") != "soundlib" and seg.get("path"):
            key = str(Path(seg["path"]))
            if key in decoded_tracks:
                full = decoded_tracks[key]
                target_n = max(1, int(round(seg["duration"] * rate)))
                i0 = max(0, min(len(full), int(round(seg["src_from"] * rate))))
                arr = full[i0:i0 + target_n]
                if len(arr) < target_n:
                    pad = np.zeros((target_n - len(arr), 2), dtype=np.float32)
                    arr = np.concatenate([arr, pad], axis=0)
                raw_clips[idx] = arr.astype(np.float32, copy=False)
                continue
        pending_clip_idxs.append(idx)

    if len(pending_clip_idxs) == 1:
        i0 = pending_clip_idxs[0]
        raw_clips[i0] = _decode_segment(segments[i0], rate=rate)
    elif len(pending_clip_idxs) > 1:
        with ThreadPoolExecutor(max_workers=min(6, len(pending_clip_idxs))) as pool:
            futs = {pool.submit(_decode_segment, segments[i], rate): i for i in pending_clip_idxs}
            for fut, i in futs.items():
                raw_clips[i] = fut.result()
    for idx, (seg, arr) in enumerate(zip(segments, raw_clips)):
        if seg["seam"] == "continue" and idx > 0 and seg["gain"] == segments[idx - 1]["gain"]:
            prev_adj = gain_by_seg[idx - 1]
            scaled = (arr * _db(prev_adj)).astype(np.float32)
            measured = TARGET_CLIP_LUFS - prev_adj + seg["gain"]
            gain_by_seg.append(prev_adj)
        else:
            scaled, measured = loudness_match(arr, TARGET_CLIP_LUFS, seg["gain"], rate=rate)
            adj = float(np.clip(TARGET_CLIP_LUFS - measured, -14.0, 14.0)) + seg["gain"]
            gain_by_seg.append(adj)
        clip_report.append({
            "section": seg["sectionId"], "track": seg["track"], "seam": seg["seam"],
            "srcFrom": seg["src_from"], "srcTo": seg["src_to"],
            "t0": seg["t0"], "t1": seg["t1"],
            "measuredLufs": round(measured, 2), "appliedDb": round(gain_by_seg[-1], 2),
        })
        raw_clips[idx] = scaled

    # Apply seam shaping & place at exact sample offsets round(t0 * rate).
    for idx, (seg, clip) in enumerate(zip(segments, raw_clips)):
        start_n = int(round(seg["t0"] * rate))
        n = len(clip)
        end_n = min(total_n, start_n + n)
        n = end_n - start_n
        if n <= 0:
            continue
        buf = clip[:n].copy()
        tr_in = seg["transition"]
        enter_mode = seg.get("enter") or "drop"
        is_aftermath_in = (idx > 0 and seg["seam"] != "continue" and tr_in == "aftermath")
        aftermath_hold = float(seg.get("aftermathDur") or 2.8) if is_aftermath_in else 0.0
        skip_clicks_s = min(aftermath_hold * 0.72, 2.2) if is_aftermath_in else 0.0

        if click_timbre and click_timbre != "none":
            buf = _overlay_segment_clicks(buf, seg, click_timbre, rate=rate, skip_head_s=skip_clicks_s)

        # Shape entry: smooth anti-click fade when starting mid-track at film start,
        # or full cinematic seam entry on subsequent chapters.
        if idx == 0 and seg["src_from"] > 0.05:
            fade_n = min(n, int(0.030 * rate))
            if fade_n > 1:
                buf[:fade_n] *= np.sin(np.linspace(0, np.pi / 2, fade_n, dtype=np.float32))[:, None]
        elif idx > 0 and seg["seam"] != "continue":
            if seg.get("intoRanking"):
                # Ranking crown entry: lands at full energy on its downbeat, with a quick 0.3s filter bloom so the
                # spectrum opens instead of slamming in cold.
                bloom_n = min(n // 3, int(round(0.30 * rate)))
                if bloom_n > 64:
                    fc_b = np.geomspace(2400.0, 18000.0, bloom_n)
                    head = biquad_lowpass(buf[:bloom_n], fc_b, q=0.707, rate=rate)
                    u_b = np.linspace(0.0, 1.0, bloom_n, dtype=np.float32)
                    env_b = 0.72 + 0.28 * (u_b * u_b * (3.0 - 2.0 * u_b))
                    buf[:bloom_n] = head * env_b[:, None]
                fade_n = min(n, int(0.010 * rate))
                if fade_n > 1:
                    buf[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
            elif tr_in == "rewind":
                # Douyin-calibrated Day-1 genesis entry after flashback rewind:
                # 1) ~0.68s clean breathing pocket so the pure 62 Hz Origin Sub Drop clears the palate;
                # 2) ~1.55s velvety low-pass melodic bloom (320 Hz -> 18 kHz, 0% -> 100%) so Chapter 2
                #    emerges naturally like morning mist with zero tempo/key splice against Chapter 1.
                quiet_n = min(n // 4, int(round(0.68 * rate)))
                rise_s = float(np.clip(3.0 * seg["period"], 1.35, 1.80))
                rise_n = min(max(0, n - quiet_n), int(round(rise_s * rate)))
                if quiet_n > 0:
                    buf[:quiet_n] = 0.0
                if rise_n > 64:
                    seg_rise = buf[quiet_n:quiet_n + rise_n]
                    fc_in = np.geomspace(320.0, 18000.0, rise_n)
                    seg_rise = biquad_lowpass(seg_rise, fc_in, q=0.707, rate=rate)
                    u_in = np.linspace(0.0, 1.0, rise_n, dtype=np.float32)
                    env_in = (u_in * u_in * (3.0 - 2.0 * u_in))
                    buf[quiet_n:quiet_n + rise_n] = seg_rise * env_in[:, None]
            elif tr_in == "aftermath":
                # Hold silence across the aftermath valley so outgoing reverb freeze breathes,
                # then fade the incoming intro in over ~2 bars with a rising RBJ low-pass filter!
                quiet_n = min(n // 2, int(round(min(2.60, aftermath_hold * 0.78) * rate)))
                rise_s = min(3.4, max(1.6, 4.0 * seg["period"]))
                rise_n = min(n - quiet_n, int(round(rise_s * rate)))
                if quiet_n > 0:
                    buf[:quiet_n] = 0.0
                if rise_n > 64:
                    seg_rise = buf[quiet_n:quiet_n + rise_n]
                    fc_in = np.geomspace(380.0, 18000.0, rise_n)
                    seg_rise = biquad_lowpass(seg_rise, fc_in, q=0.707, rate=rate)
                    u_in = np.linspace(0.0, 1.0, rise_n, dtype=np.float32)
                    env_in = (u_in * u_in * (3.0 - 2.0 * u_in))
                    buf[quiet_n:quiet_n + rise_n] = seg_rise * env_in[:, None]
            elif enter_mode == "intro":
                rise_s = min(3.2, max(1.2, 4.0 * seg["period"]))
                rise_n = min(n // 2, int(round(rise_s * rate)))
                if rise_n > 64:
                    u_in = np.linspace(0.0, 1.0, rise_n, dtype=np.float32)
                    buf[:rise_n] *= (u_in * u_in * (3.0 - 2.0 * u_in))[:, None]
            elif tr_in == "cut":
                fade_n = min(n, int(0.010 * rate))
                if fade_n > 1:
                    buf[:fade_n] *= np.sin(np.linspace(0, np.pi / 2, fade_n, dtype=np.float32))[:, None]
            elif tr_in == "whip":
                fade_n = min(n, int(min(0.25, 0.5 * seg["period"]) * rate))
                if fade_n > 1:
                    buf[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
            else:
                # ignite / pivot / bridge / breath / flash / zoom: crisp 8ms anti-click on downbeat!
                fade_n = min(n, int(0.008 * rate))
                if fade_n > 1:
                    buf[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]

        # Shape exit if the NEXT segment has a seam.
        freeze_tail = None
        if idx + 1 < len(segments) and segments[idx + 1]["seam"] != "continue":
            nxt = segments[idx + 1]
            tr = nxt["transition"]
            if nxt.get("intoRanking"):
                # Into the ranking finale: 1-bar musical fade (low-pass 16k -> 1.8k, level to ~38%), plus a short
                # airy reverb wash that spills ~0.8s under the crown entry so the two songs overlap instead of colliding.
                bar_s = float(np.clip(4.0 * seg["period"], 1.2, 2.0))
                ex_n = min(n // 3, int(round(bar_s * rate)))
                if ex_n > 128:
                    fc_ex = np.geomspace(16000.0, 1800.0, ex_n)
                    tail = biquad_lowpass(buf[-ex_n:], fc_ex, q=0.707, rate=rate)
                    u_ex = np.linspace(0.0, 1.0, ex_n, dtype=np.float32)
                    env_ex = 1.0 - 0.62 * (u_ex ** 1.3)
                    cut_n = min(ex_n // 4, int(0.030 * rate))
                    if cut_n > 1:
                        env_ex[-cut_n:] *= np.cos(np.linspace(0.0, np.pi / 2.0, cut_n, dtype=np.float32))
                    buf[-ex_n:] = (tail * env_ex[:, None]).astype(np.float32)
                    freeze_tail = reverb_freeze(buf, seconds=0.85, damping=1600, rate=rate) * np.float32(0.18)
            elif tr == "aftermath":
                # Freeze outgoing music's final beat into a dark RBJ-lowpassed reverb tail ringing past t_seam!
                tail_dur = min(3.2, max(2.2, float(nxt.get("aftermathDur") or 2.8)))
                freeze_tail = reverb_freeze(buf, seconds=tail_dur, damping=720, rate=rate)
                # Attenuate reverb freeze so aftermath valley stays genuinely hushed (>= 18 dB drop).
                freeze_tail *= np.float32(0.20)
                fade_n = min(n, int(0.060 * rate))
                if fade_n > 1:
                    buf[-fade_n:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fade_n, dtype=np.float32))[:, None]
            elif tr == "ignite":
                explicit_gap = float(nxt.get("igniteGap") or 0.0)
                if explicit_gap > 0.0:
                    # Explicit hard silence pocket [t_seam - gap, t_seam] (<= -30 dBFS) when requested.
                    gap_n = min(n // 3, int(round(explicit_gap * rate)))
                    if gap_n > 64:
                        fade_n = min(n - gap_n, int(0.014 * rate))
                        if fade_n > 1:
                            cut_start = n - gap_n - fade_n
                            buf[cut_start:n - gap_n] *= np.cos(np.linspace(0.0, np.pi / 2.0, fade_n, dtype=np.float32))[:, None]
                        buf[n - gap_n:] = 0.0
                else:
                    # Default musical air-lift + crisp 135ms micro-breath so Riser + Whoosh + Hit flow without a 1s dead hole!
                    lift_s = float(np.clip(1.35 * seg["period"], 0.46, 0.72))
                    lift_n = min(n // 3, int(round(lift_s * rate)))
                    breath_n = min(lift_n // 2, int(round(0.135 * rate)))
                    glide_n = lift_n - breath_n
                    if glide_n > 128:
                        tail_seg = buf[n - lift_n:n - breath_n].copy()
                        # Sweep away low-end bass mud (180 -> 1350 Hz) while tapering level into the Riser/Whoosh crest.
                        fc_hp = np.geomspace(180.0, 1350.0, glide_n)
                        low_mud = biquad_lowpass(tail_seg, fc_hp, q=0.707, rate=rate)
                        airy_seg = tail_seg - 0.88 * low_mud
                        u_out = np.linspace(0.0, 1.0, glide_n, dtype=np.float32)
                        env_out = np.maximum(0.0, np.cos(u_out * (np.pi / 2.0))) ** 1.25
                        buf[n - lift_n:n - breath_n] = airy_seg * env_out[:, None]
                    if breath_n > 16:
                        buf[n - breath_n:] = 0.0
            elif tr == "pivot":
                piv_n = min(n, int(min(0.65, 1.2 * seg["period"]) * rate))
                if piv_n > 64:
                    buf[-piv_n:] = _pivot_exit(buf[-piv_n:], rate=rate)
            elif tr == "cut":
                fade_n = min(n, int(0.010 * rate))
                if fade_n > 1:
                    buf[-fade_n:] *= np.cos(np.linspace(0, np.pi / 2, fade_n, dtype=np.float32))[:, None]
            elif tr == "bridge":
                hold_s = float(seg.get("holdOutro") or 0.0)
                if hold_s >= 1.5:
                    hold_n = min(n, int(round(hold_s * rate)))
                    if hold_n > 256:
                        buf[-hold_n:] = _shape_chapter_hold_tail(buf[-hold_n:], rate=rate)
                else:
                    exit_n = min(n, int(min(0.42, 0.85 * seg["period"]) * rate))
                    if exit_n > 64:
                        buf[-exit_n:] = _bridge_exit(buf[-exit_n:], rate=rate)
            elif tr == "breath":
                melt_n = min(n, int(min(1.6, 3.0 * seg["period"]) * rate))
                if melt_n > 64:
                    buf[-melt_n:] = _melt_tail(buf[-melt_n:], rate=rate)
            elif tr in ("flash", "zoom"):
                fade_n = min(n, int(0.035 * rate))
                if fade_n > 1:
                    buf[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
            elif tr == "whip":
                fade_n = min(n, int(min(0.25, 0.5 * seg["period"]) * rate))
                if fade_n > 1:
                    buf[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
            elif tr == "rewind":
                # Minimalist band-separated flashback exit -> crisp ~1.0s rewind -> clean silence at t:
                # Phase 1 (Freeze, ~1.0s): deep vinyl slow-down + dark sub-reverb (<620 Hz) letting trough boom breathe.
                # Phase 2 (Rewind, ~1.0s): delicate mid-band reversed BGM whisper (420-2400 Hz) tucked behind
                # the analog tape-rewind whir, tapering cleanly to 0 across the final 160ms air-stop so Day 1 is spotless.
                rw_dur = min(2.2, max(0.75, float(nxt.get("rewindDur") or 1.10)))
                frz_dur = min(1.65, max(0.0, float(nxt.get("freezeDur") or 1.30)))
                rw_n = min(n // 2, int(round(rw_dur * rate)))
                frz_n = min(max(0, n - rw_n - int(1.0 * rate)), int(round(frz_dur * rate)))
                if rw_n > 128:
                    # Capture clean climax BGM slice BEFORE modifying the freeze tail, for subtle reversed texture.
                    vac_n = min(rw_n // 5, int(round(0.14 * rate)))
                    rev_n = rw_n - vac_n
                    src_end = max(rev_n, n - rw_n - frz_n)
                    src_start = max(0, src_end - rev_n)
                    rev_src = buf[src_start:src_end].copy()
                    if len(rev_src) < rev_n:
                        pad = np.zeros((rev_n - len(rev_src), 2), dtype=np.float32)
                        rev_src = np.concatenate([pad, rev_src], axis=0)

                    # Phase 1: Deep vinyl slow-down + dark low-pass reverb decay so the freeze stays weighty & uncluttered.
                    if frz_n > 128:
                        f0 = n - rw_n - frz_n
                        frz_seg = buf[f0:n - rw_n].copy()
                        wash_seed = buf[max(0, f0 - int(0.42 * rate)):f0]
                        frz_wash = (
                            reverb_freeze(wash_seed, seconds=max(0.6, frz_dur), damping=620, rate=rate) * np.float32(0.18)
                            if len(wash_seed) > 64 else None
                        )
                        stop_n = min(frz_n, int(round(0.36 * rate)))
                        if stop_n > 64:
                            u_s = np.linspace(0.0, 1.0, stop_n, dtype=np.float64)
                            pos = (u_s - 0.88 * (u_s ** 1.9) / 1.9) * (stop_n - 1)
                            pos = np.clip(pos, 0.0, stop_n - 1.001)
                            ix = pos.astype(np.int64)
                            fr = (pos - ix).astype(np.float32)[:, None]
                            frz_seg[:stop_n] = frz_seg[ix] * (1.0 - fr) + frz_seg[ix + 1] * fr
                        fc_frz = np.geomspace(12000.0, 180.0, frz_n)
                        frz_seg = biquad_lowpass(frz_seg, fc_frz, q=0.707, rate=rate)
                        u_f = np.linspace(0.0, 1.0, frz_n, dtype=np.float32)
                        stop_frac = max(0.22, min(0.65, stop_n / float(frz_n)))
                        env_frz = np.where(
                            u_f < stop_frac,
                            np.maximum(0.0, np.cos((u_f / stop_frac) * (np.pi / 2.0))) ** 1.4,
                            0.0,
                        )
                        shaped_frz = (frz_seg * env_frz[:, None]).astype(np.float32)
                        if frz_wash is not None:
                            m_w = min(frz_n, len(frz_wash))
                            fo_w = min(m_w // 3, int(0.18 * rate))
                            if fo_w > 2:
                                frz_wash[m_w - fo_w:m_w] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo_w, dtype=np.float32))[:, None]
                            shaped_frz[:m_w] += frz_wash[:m_w]
                        buf[f0:n - rw_n] = shaped_frz

                    # Phase 2: Subtle mid-band reversed BGM texture (420-2400 Hz) fading cleanly to 0 before Day 1.
                    rev_bed = rev_src[::-1].copy()
                    rev_hi = biquad_lowpass(rev_bed, 2400.0, q=0.707, rate=rate)
                    rev_lo = biquad_lowpass(rev_bed, 420.0, q=0.707, rate=rate)
                    rev_bed = (rev_hi - rev_lo).astype(np.float32)
                    u_r = np.linspace(0.0, 1.0, rev_n, dtype=np.float32)
                    env_rev = 0.06 + 0.18 * (np.maximum(0.0, np.sin(np.pi * u_r)) ** 0.90)
                    fo_r = min(rev_n // 3, int(0.14 * rate))
                    if fo_r > 2:
                        env_rev[-fo_r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo_r, dtype=np.float32))
                    fi_r = min(rev_n // 4, int(0.09 * rate))
                    if fi_r > 2:
                        env_rev[:fi_r] *= np.sin(np.linspace(0.0, np.pi / 2.0, fi_r, dtype=np.float32))
                    buf[n - rw_n:n - vac_n] = (rev_bed * env_rev[:, None]).astype(np.float32)
                    if vac_n > 0:
                        buf[n - vac_n:] = 0.0
                    freeze_tail = None

        out[start_n:end_n] += buf
        if freeze_tail is not None and end_n < total_n:
            f_end = min(total_n, end_n + len(freeze_tail))
            out[end_n:f_end] += freeze_tail[:f_end - end_n]

    return out, clip_report
