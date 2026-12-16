"""Prepare a song with one-pass native-rate decode, beat grid, click track, and structural analysis."""

import csv
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from rhythm_clicks import CLICK_TIMBRES, DEFAULT_CLICK_TIMBRE, click_wave
from rhythm_music import RATE, analyze_audio, build_beat_events

CEILING_DB = -0.3
BEAT_COLUMNS = ["time_sec", "sample", "beat_index", "kind", "accent", "section", "bpm", "downbeat"]
ANALYSIS_ENGINE = "音乐节拍器 · 结构解析"


def _gain(db):
    return 10.0 ** (db / 20.0)


def _media_command(*args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"{args[0]} failed ({result.returncode})")
    return result.stdout


def decode_native(source):
    """Decode ``source`` at its native sample rate (up to stereo float32), migrated from music-metronome."""
    from rhythm_env import find_ffmpeg, find_ffprobe

    streams = json.loads(_media_command(
        find_ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=channels,sample_rate", "-of", "json", str(source),
    )).get("streams", [])
    if not streams or int(streams[0].get("channels") or 0) < 1:
        raise ValueError("找不到音轨")
    channels = int(streams[0]["channels"])
    out_channels = min(channels, 2)
    rate = int(streams[0].get("sample_rate") or RATE)
    proc = subprocess.run(
        [
            find_ffmpeg(), "-v", "error", "-nostdin", "-i", str(source), "-map", "0:a:0",
            "-ac", str(out_channels), "-ar", str(rate), "-f", "f32le", "-",
        ],
        capture_output=True,
    )
    if proc.returncode:
        detail = proc.stderr.decode(errors="replace").strip()
        raise ValueError(detail or "音频解码失败")
    audio = np.frombuffer(proc.stdout, dtype="<f4").reshape(-1, out_channels).astype(np.float32)
    if not len(audio) or not np.isfinite(audio).all():
        raise ValueError("音轨为空或包含损坏的采样")
    return audio, rate, channels


def _encode_flac(audio, rate, output):
    from rhythm_env import find_ffmpeg

    pcm = np.ascontiguousarray(audio, dtype="<f4")
    channels = 1 if pcm.ndim == 1 else pcm.shape[1]
    command = [
        find_ffmpeg(), "-nostdin", "-v", "error", "-y",
        "-f", "f32le", "-ar", str(rate), "-ac", str(channels), "-i", "-",
        "-c:a", "flac", "-sample_fmt", "s32", str(output),
    ]
    subprocess.run(command, input=pcm.tobytes(), check=True, capture_output=True)


def prepare_song(source, beatmap, scratch, *, timbre=DEFAULT_CLICK_TIMBRE, grid=None):
    """Return a matched soundtrack and structured beat analysis, generating both in one pass."""
    if timbre not in CLICK_TIMBRES:
        raise ValueError("请选择有效的节拍器音色。")
    if beatmap is not None:
        if timbre != DEFAULT_CLICK_TIMBRE:
            raise ValueError("已混入节拍声的音轨需要原始歌曲才能更换音色。")
        return source, beatmap

    output = Path(scratch) / "metronome"
    render_song(
        Path(source).resolve(),
        output.resolve(),
        timbre,
        Path(grid).resolve() if grid is not None else None,
    )

    analysis_path = output / "analysis.json"
    if analysis_path.is_file():
        return output / "music-with-click.flac", json.loads(analysis_path.read_text(encoding="utf-8"))
    return output / "music-with-click.flac", (output / "beats.csv").read_text(encoding="utf-8-sig")


def song_events(audio, rate):
    """Generate segmented beat grid with loudness accents and harmonic downbeats."""
    events, _ = build_beat_events(audio, rate)
    return events


def analyze_song(audio, rate):
    """Run one-pass beat grid + downbeats + structural/emotional/rhythmic analysis."""
    events, tempo_meta = build_beat_events(audio, rate)
    analysis = analyze_audio(audio, rate, events=events, tempo_sections_meta=tempo_meta)
    analysis["engine"] = ANALYSIS_ENGINE
    return events, analysis


def quiet_tail(audio, rate):
    """Return a click-only fade for a sustained quiet suffix of the source."""
    block = max(1, round(rate / 8))
    starts = np.arange(0, len(audio), block)
    sizes = np.diff(np.r_[starts, len(audio)]) * audio.shape[1]
    power = np.einsum("ij,ij->i", audio, audio)
    levels = np.sqrt(np.add.reduceat(power, starts, dtype=np.float64) / sizes)
    present = levels[levels > 1e-5]
    if not len(present):
        return None
    reference = np.quantile(present, 0.80)
    floor = max(min(10 ** (-68 / 20), reference / 16), reference * 10 ** (-48 / 20))
    audible = np.flatnonzero(levels >= floor)
    quiet_from = (int(audible[-1]) + 1) * block
    if len(audio) - quiet_from < 0.75 * rate:
        return None
    lively = np.flatnonzero(levels >= 4 * floor)
    start = (int(lively[-1]) + 1) * block
    start = max(quiet_from - 8 * rate, min(start, quiet_from - round(0.25 * rate)))
    return max(0, start), quiet_from + round(0.25 * rate)


def mix_clicks(audio, rate, events, timbre):
    from hype.audio_dsp import soft_clip

    normal = click_wave(rate, False, timbre) * _gain(-18.0)
    accent = click_wave(rate, True, timbre) * _gain(-10.0)
    clicks = np.zeros(len(audio), dtype=np.float32)
    fade = quiet_tail(audio, rate)
    for event in events:
        sample = event["sample"]
        waveform = accent if event["accent"] or event.get("downbeat") else normal
        end = min(len(audio), sample + len(waveform))
        strike = waveform[:end - sample]
        if fade and end > fade[0]:
            start, stop = fade
            remaining = np.clip((stop - np.arange(sample, end)) / (stop - start), 0, 1)
            strike = strike * (0.25 + 0.75 * remaining ** 2 * (3 - 2 * remaining))
        if len(strike) < len(waveform):
            strike = strike * np.minimum(1.0, np.arange(len(strike) - 1, -1, -1) / max(1, 0.008 * rate))
        clicks[sample:end] += strike
    audio += clicks[:, None]
    # Soft-clip only local click+transient overs instead of crushing the whole song's loudness!
    audio[:] = soft_clip(audio, knee=0.88, headroom=0.09)


def _read_grid_events(grid_path):
    with grid_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return [
        {
            "time_sec": float(row["time_sec"]),
            "sample": int(row["sample"]),
            "beat_index": int(row["beat_index"]),
            "kind": row["kind"],
            "accent": row["accent"] == "True",
            "section": int(row["section"]) if row.get("section") else 1,
            "bpm": row.get("bpm", "120.0000"),
            "downbeat": row.get("downbeat", row["accent"]) == "True",
        }
        for row in rows
    ]


def _write_stage(stage, audio, rate, timbre, grid):
    beatmap = stage / "beats.csv"
    analysis_file = stage / "analysis.json"
    if grid is None:
        events, analysis = analyze_song(audio, rate)
        with beatmap.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=BEAT_COLUMNS)
            writer.writeheader()
            writer.writerows({**event, "time_sec": f"{event['time_sec']:.9f}"} for event in events)
        analysis_file.write_text(json.dumps(analysis, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    else:
        beatmap.write_bytes(grid.read_bytes())
        events = _read_grid_events(beatmap)
        sibling = grid.with_name("analysis.json")
        if sibling.is_file():
            analysis_file.write_bytes(sibling.read_bytes())
        else:
            analysis = analyze_audio(audio, rate, events=events)
            analysis["engine"] = ANALYSIS_ENGINE
            analysis_file.write_text(json.dumps(analysis, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    mix_clicks(audio, rate, events, timbre)
    _encode_flac(audio, rate, stage / "music-with-click.flac")


def render_song(source, output, timbre=DEFAULT_CLICK_TIMBRE, grid=None):
    """Unified in-process metronome renderer (native-rate decode + beat/mood analysis + click mix)."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "result"
        stage.mkdir()
        audio, rate, _ = decode_native(source)
        _write_stage(stage, audio, rate, timbre, grid)
        stage.rename(output)
