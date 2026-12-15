#!/usr/bin/env python3
"""Unified 2-voice Edge TTS synthesis for all short-video-studio engines.

Strict 2-voice policy across the entire skill (zero private server dependency):
  - Official female (`female`): `edge-tts` `en-US-AvaMultilingualNeural` (`rate=+12%`, `pitch=+0Hz`, static linear RMS normalize)
  - Official male   (`male`):   `edge-tts` `zh-CN-YunxiNeural` (`rate=+10%`, `pitch=+0Hz`, static linear RMS normalize)

Priority for `--tts auto`:
  - Directly uses cross-platform free `edge-tts` (auto-installs `edge-tts` if missing in a clean cloud container),
    selecting the official female or male voice according to `voice_gender`.
  - No hardcoded dev-machine IP or external private server is contacted by default.
  - Explicit `--tts qwen-mlx` or `--tts remote` (with explicit `STUDIO_VOICE_API_URL` / `--voice-api-url`)
    remains available for advanced/local workflows.
  - Explicit `--tts none` generates silent timing placeholders (only when the user explicitly requests silent video).
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

STUDIO_ROOT = Path(__file__).resolve().parents[1]
STUDIO_VOICE_PRESET = "ava-edge"
DEFAULT_LOW_CHAT_PROFILE = STUDIO_ROOT / "engines/photo-story/assets/voices/low-chat/profile.json"
DEFAULT_REMOTE_VOICE_URL = (
    (
        os.environ.get("STUDIO_VOICE_API_URL")
        or os.environ.get("OUTFIT_VOICE_API_URL")
        or os.environ.get("TRAVEL_VOICE_API_URL")
        or os.environ.get("GROWTH_VOICE_API_URL")
        or os.environ.get("DIET_VOICE_API_URL")
        or ""
    )
    .strip()
    .rstrip("/")
)

DEFAULT_REMOTE_CONCURRENCY = 1
DEFAULT_REMOTE_TIMEOUT = 75
DEFAULT_REMOTE_RETRIES = 2
RETRY_BACKOFFS = (2.0, 4.0)
DEFAULT_MAX_CHUNK_CHARS = 22
DEFAULT_CHUNK_PAUSE_SEC = 0.18
SENTENCE_BREATH_PAUSE_SEC = 0.20
CLAUSE_BREATH_PAUSE_SEC = 0.14

FEMALE_VOICE_ID = "en-US-AvaMultilingualNeural"
FEMALE_VOICE_RATE = "+12%"
FEMALE_VOICE_PITCH = "+0Hz"
FEMALE_VOICE_PRESET = FEMALE_VOICE_ID

MALE_VOICE_ID = "zh-CN-YunxiNeural"
MALE_VOICE_RATE = "+10%"
MALE_VOICE_PITCH = "+0Hz"

ALLOWED_EDGE_VOICES = {FEMALE_VOICE_ID, MALE_VOICE_ID}

# Legacy default constants kept for callers importing them directly
DEFAULT_EDGE_VOICE = FEMALE_VOICE_ID
DEFAULT_EDGE_PITCH = FEMALE_VOICE_PITCH
DEFAULT_EDGE_RATE = FEMALE_VOICE_RATE

_EDGE_INSTALL_ATTEMPTED = False


def normalize_gender(voice_gender: str | None = "female") -> str:
    g = str(voice_gender or "female").strip().lower()
    if g in ("male", "m", "man", "boy", "yunxi"):
        return "male"
    return "female"


def resolve_edge_voice_params(
    voice_gender: str | None = "female",
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
) -> tuple[str, str, str, str]:
    """Return strictly validated `(gender, voice_id, rate, pitch)` under the 2-voice policy."""
    gender = normalize_gender(voice_gender)
    # Respect explicit allowed voice choice if caller passed one of the 2 approved IDs
    if voice in ALLOWED_EDGE_VOICES:
        chosen_voice = voice
        gender = "male" if chosen_voice == MALE_VOICE_ID else "female"
    else:
        chosen_voice = MALE_VOICE_ID if gender == "male" else FEMALE_VOICE_ID

    default_rate = MALE_VOICE_RATE if gender == "male" else FEMALE_VOICE_RATE
    clean_rate = str(rate or "").strip()
    if not clean_rate or clean_rate in ("+0%", "0%", "auto", "default"):
        chosen_rate = default_rate
    else:
        chosen_rate = clean_rate

    # Policy: never pitch-shift the official voices away from natural +0Hz
    chosen_pitch = MALE_VOICE_PITCH if gender == "male" else FEMALE_VOICE_PITCH
    return gender, chosen_voice, chosen_rate, chosen_pitch


def resolve_remote_url(api_url: str | None = None) -> str:
    return (
        (
            api_url
            or os.environ.get("STUDIO_VOICE_API_URL")
            or os.environ.get("OUTFIT_VOICE_API_URL")
            or os.environ.get("TRAVEL_VOICE_API_URL")
            or os.environ.get("GROWTH_VOICE_API_URL")
            or os.environ.get("DIET_VOICE_API_URL")
            or DEFAULT_REMOTE_VOICE_URL
            or ""
        )
        .strip()
        .rstrip("/")
    )


def mlx_available() -> bool:
    return (
        platform.system() == "Darwin"
        and platform.machine() == "arm64"
        and importlib.util.find_spec("mlx_audio") is not None
        and importlib.util.find_spec("parselmouth") is not None
    )


def find_edge_cli() -> list[str] | None:
    found = shutil.which("edge-tts")
    if found:
        return [found]
    for candidate in (
        Path.cwd() / ".cache/video-storytelling-audio-venv/bin/edge-tts",
        STUDIO_ROOT / ".cache/video-storytelling-audio-venv/bin/edge-tts",
        STUDIO_ROOT.parents[1] / ".cache/video-storytelling-audio-venv/bin/edge-tts",
    ):
        if candidate.is_file():
            return [str(candidate)]
    if importlib.util.find_spec("edge_tts") is not None:
        return [sys.executable, "-m", "edge_tts"]
    return None


def edge_available(auto_install: bool = False) -> bool:
    global _EDGE_INSTALL_ATTEMPTED
    if importlib.util.find_spec("edge_tts") is not None:
        return True
    if find_edge_cli() is not None:
        return True
    if auto_install and not _EDGE_INSTALL_ATTEMPTED:
        _EDGE_INSTALL_ATTEMPTED = True
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", "edge-tts"],
                check=True,
                timeout=45,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            importlib.invalidate_caches()
            if importlib.util.find_spec("edge_tts") is not None or find_edge_cli() is not None:
                return True
        except Exception:
            pass
    return False


def remote_available(api_url: str | None = None, timeout: float = 8.0, retries: int = 2) -> bool:
    url = resolve_remote_url(api_url)
    if not url:
        return False
    for attempt in range(max(1, int(retries))):
        try:
            req = urllib.request.Request(f"{url}/health", method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    if bool(data.get("ok")):
                        return True
        except Exception:
            pass
        if attempt + 1 < retries:
            time.sleep(1.5 * (attempt + 1))
    return False


def resolve_studio_backend(
    requested: str = "auto", api_url: str | None = None, voice_gender: str = "female"
) -> str:
    req = str(requested or "auto").strip().lower()
    if req == "none":
        return "none"
    if req in ("auto", "edge", "female", "male"):
        if edge_available(auto_install=True):
            return "edge"
        raise ValueError(
            f"官方双音色（女声 {FEMALE_VOICE_ID} / 男声 {MALE_VOICE_ID}）需要 edge-tts；"
            "自动安装 edge-tts 失败，请执行 `python3 -m pip install edge-tts` 或通过 `--voice-lines` 导入宿主配音。"
        )
    if req in ("qwen-mlx", "remote"):
        return req
    raise ValueError(f"unsupported TTS backend: {requested}")


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def split_tts_chunks(text: str, max_chars: int = DEFAULT_MAX_CHUNK_CHARS) -> list[str]:
    """Split a long Chinese/mixed narration line into natural <= max_chars chunks at punctuation."""
    clean = re.sub(r"\s+", " ", text.replace("\n", "")).strip()
    if not clean:
        return []
    limit = max(8, int(max_chars))
    if len(clean) <= limit:
        return [clean]

    def _split_keep(segment: str, pattern: str) -> list[str]:
        parts = re.split(pattern, segment)
        out: list[str] = []
        i = 0
        while i < len(parts):
            head = parts[i]
            punct = parts[i + 1] if i + 1 < len(parts) else ""
            piece = (head + punct).strip()
            if piece:
                out.append(piece)
            i += 2
        return out or [segment]

    clauses: list[str] = []
    for sent in _split_keep(clean, r"([。！？!?；;]+)"):
        if len(sent) <= limit:
            clauses.append(sent)
        else:
            for sub in _split_keep(sent, r"([，,、：:]+|——|……|…)"):
                if len(sub) <= limit + 4:
                    clauses.append(sub)
                else:
                    for pos in range(0, len(sub), limit):
                        piece = sub[pos : pos + limit].strip()
                        if piece:
                            clauses.append(piece)

    merged: list[str] = []
    for clause in clauses:
        if not merged:
            merged.append(clause)
            continue
        if len(merged[-1]) + len(clause) <= limit:
            merged[-1] = merged[-1] + clause
        else:
            merged.append(clause)

    if len(merged) >= 2 and len(merged[-1]) <= 4 and len(merged[-2]) + len(merged[-1]) <= limit + 4:
        merged[-2] = merged[-2] + merged[-1]
        merged.pop()
    return merged


def _trim_and_convert(
    raw_path: Path,
    target: Path,
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
    trim_silence: bool = True,
) -> None:
    if trim_silence:
        tmp_trimmed = target.with_name(f".trim-{target.name}")
        # Trim ONLY pure leading & trailing digital dead air (-50dB) so soft final syllables are NEVER clipped!
        af = (
            "silenceremove=start_periods=1:start_duration=0.01:start_threshold=-50dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0.01:start_threshold=-50dB,"
            "areverse"
        )
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(raw_path),
                    "-af",
                    af,
                    "-ar",
                    str(sample_rate),
                    "-ac",
                    str(channels),
                    "-c:a",
                    codec,
                    str(tmp_trimmed),
                ],
                check=True,
                timeout=60,
            )
            if (
                tmp_trimmed.is_file()
                and tmp_trimmed.stat().st_size > 1024
                and probe_duration(tmp_trimmed) > 0.15
            ):
                tmp_trimmed.replace(target)
                return
        except Exception:
            pass
        finally:
            tmp_trimmed.unlink(missing_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(raw_path),
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-c:a",
            codec,
            str(target),
        ],
        check=True,
        timeout=60,
    )


def _stitch_wav_chunks(
    chunk_paths: list[Path],
    target: Path,
    *,
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
    pause_sec: float = DEFAULT_CHUNK_PAUSE_SEC,
) -> None:
    if len(chunk_paths) == 1:
        shutil.copyfile(chunk_paths[0], target)
        return
    ch_layout = "stereo" if channels == 2 else "mono"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for cp in chunk_paths:
        cmd += ["-i", str(cp)]
    filters: list[str] = []
    concat_inputs: list[str] = []
    for idx in range(len(chunk_paths)):
        filters.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates={sample_rate}:channel_layouts={ch_layout}[c{idx}]"
        )
        concat_inputs.append(f"[c{idx}]")
        if idx + 1 < len(chunk_paths) and pause_sec > 0:
            filters.append(
                f"anullsrc=r={sample_rate}:cl={ch_layout},atrim=0:{pause_sec:.3f},"
                f"aformat=sample_fmts=fltp:sample_rates={sample_rate}:channel_layouts={ch_layout}[g{idx}]"
            )
            concat_inputs.append(f"[g{idx}]")
    filters.append("".join(concat_inputs) + f"concat=n={len(concat_inputs)}:v=0:a=1[out]")
    subprocess.run(
        cmd
        + [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-c:a",
            codec,
            str(target),
        ],
        check=True,
        timeout=90,
    )


def _normalize_static_wav(
    src_path: Path,
    target: Path,
    *,
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
    target_mean_db: float = -19.5,
    max_peak_db: float = -2.0,
) -> None:
    """Apply ONE constant linear static gain across the entire line (zero dynamic AGC pumping).

    Unlike single-pass FFmpeg `loudnorm` (which dynamically slams short <3s clips by -10..-15 dB mid-word
    and creates jarring loud/quiet jumps), static linear gain preserves 100% uniform studio mic level.
    """
    gain_db = 0.0
    try:
        res = subprocess.run(
            ["ffmpeg", "-v", "info", "-i", str(src_path), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        m_mean = re.search(r"mean_volume:\s*([-\d.]+)", res.stderr)
        m_peak = re.search(r"max_volume:\s*([-\d.]+)", res.stderr)
        if m_mean and m_peak:
            mean_v = float(m_mean.group(1))
            peak_v = float(m_peak.group(1))
            gain_db = max(-6.0, min(6.0, target_mean_db - mean_v))
            if peak_v + gain_db > max_peak_db:
                gain_db = max(-6.0, max_peak_db - peak_v)
    except Exception:
        gain_db = 0.0

    af = f"volume={gain_db:.2f}dB"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(src_path),
            "-af",
            af,
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-c:a",
            codec,
            str(target),
        ],
        check=True,
        timeout=60,
    )


def split_tts_breath_chunks(
    text: str, max_clause_chars: int = DEFAULT_MAX_CHUNK_CHARS
) -> list[tuple[str, float]]:
    """Split multi-sentence narration ONLY on full sentence boundaries (`。！？!?；;`).

    CRITICAL: Never split inside a single sentence on commas (`，`), which breaks Neural TTS prosody
    and causes abrupt pitch/volume restarts mid-sentence. Full sentences stay intact so Edge TTS
    renders natural intra-sentence phrasing, while multi-sentence blocks get a clean 0.28s breath gap.
    """
    clean = re.sub(r"\s+", " ", text.replace("\n", "")).strip()
    if not clean:
        return []

    parts = re.split(r"([。！？!?；;]+)", clean)
    sentences: list[str] = []
    i = 0
    while i < len(parts):
        head = parts[i]
        punct = parts[i + 1] if i + 1 < len(parts) else ""
        piece = (head + punct).strip()
        if piece:
            sentences.append(piece)
        i += 2

    if len(sentences) <= 1:
        return [(clean, 0.0)]

    # Merge very short trailing/leading fragments (<= 6 chars) so prosody stays smooth
    merged: list[str] = []
    for sent in sentences:
        if merged and len(sent) <= 6:
            merged[-1] = merged[-1] + sent
        else:
            merged.append(sent)
    if len(merged) >= 2 and len(merged[0]) <= 6:
        merged[1] = merged[0] + merged[1]
        merged.pop(0)

    out = [
        (s, SENTENCE_BREATH_PAUSE_SEC if idx < len(merged) - 1 else 0.0)
        for idx, s in enumerate(merged)
    ]
    return out


def _stitch_wav_chunks_weighted(
    chunk_items: list[tuple[Path, float]],
    target: Path,
    *,
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
) -> None:
    if len(chunk_items) == 1:
        shutil.copyfile(chunk_items[0][0], target)
        return
    ch_layout = "stereo" if channels == 2 else "mono"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for cp, _ in chunk_items:
        cmd += ["-i", str(cp)]
    filters: list[str] = []
    concat_inputs: list[str] = []
    for idx, (_cp, pause_sec) in enumerate(chunk_items):
        filters.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates={sample_rate}:channel_layouts={ch_layout}[c{idx}]"
        )
        concat_inputs.append(f"[c{idx}]")
        if idx + 1 < len(chunk_items) and pause_sec > 0.01:
            filters.append(
                f"anullsrc=r={sample_rate}:cl={ch_layout},atrim=0:{pause_sec:.3f},"
                f"aformat=sample_fmts=fltp:sample_rates={sample_rate}:channel_layouts={ch_layout}[g{idx}]"
            )
            concat_inputs.append(f"[g{idx}]")
    filters.append("".join(concat_inputs) + f"concat=n={len(concat_inputs)}:v=0:a=1[out]")
    subprocess.run(
        cmd
        + [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-c:a",
            codec,
            str(target),
        ],
        check=True,
        timeout=90,
    )


def _is_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, urllib.error.URLError) and isinstance(
        exc.reason, (TimeoutError, socket.timeout)
    ):
        return True
    return "timed out" in str(exc).lower()


async def _edge_synthesize_async(
    lines: list[str],
    dest: Path,
    *,
    voice: str,
    rate: str,
    pitch: str,
    gender: str,
    timeout: float,
    filename_prefix: str,
    sample_rate: int,
    channels: int,
    codec: str,
    trim_silence: bool,
) -> tuple[list[Path], list[dict]]:
    import edge_tts

    semaphore = asyncio.Semaphore(3)
    paths: list[Path | None] = [None] * len(lines)
    receipt: list[dict | None] = [None] * len(lines)

    async def _one(i: int, text: str) -> None:
        clean_text = text.replace("\n", "").strip()
        if not clean_text:
            raise ValueError(f"speech line {i} must contain nonempty spoken text")
        target = dest / f"{filename_prefix}-{i:03d}.wav"
        cache_key = hashlib.sha256(
            f"edge-v2.8.2-static|{voice}|{rate}|{pitch}|{sample_rate}|{channels}|{codec}|{clean_text}".encode(
                "utf-8"
            )
        ).hexdigest()[:16]
        meta_path = dest / f".{filename_prefix}-{i:03d}.meta"
        if (
            target.is_file()
            and target.stat().st_size > 2048
            and meta_path.is_file()
            and meta_path.read_text(encoding="utf-8").strip() == cache_key
        ):
            dur = probe_duration(target)
            if dur > 0.05:
                paths[i] = target
                receipt[i] = {
                    "index": i,
                    "text": text,
                    "path": target.name,
                    "duration": round(dur, 4),
                    "processing": {
                        "backend": "edge-tts",
                        "gender": gender,
                        "voice": voice,
                        "rate": rate,
                        "pitch": pitch,
                        "cached": True,
                    },
                    "wav_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                }
                return

        breath_chunks = split_tts_breath_chunks(clean_text)
        with tempfile.TemporaryDirectory(prefix=".edge-", dir=dest) as tmp:
            tmp_dir = Path(tmp)
            stitched_inputs: list[tuple[Path, float]] = []
            for ci, (chunk_text, pause_after) in enumerate(breath_chunks):
                raw_mp3 = tmp_dir / f"{filename_prefix}-{i:03d}-c{ci:02d}.mp3"
                last_exc: Exception | None = None
                for attempt in range(3):
                    try:
                        async with semaphore:
                            comm = edge_tts.Communicate(chunk_text, voice, rate=rate, pitch=pitch)
                            await asyncio.wait_for(comm.save(str(raw_mp3)), timeout=timeout)
                        if raw_mp3.is_file() and raw_mp3.stat().st_size > 0:
                            last_exc = None
                            break
                        last_exc = ValueError(f"edge-tts returned no audio for line {i} chunk {ci}")
                    except Exception as exc:
                        last_exc = exc
                    if attempt < 2:
                        await asyncio.sleep(1.5 * (attempt + 1))
                if last_exc is not None:
                    raise ValueError(
                        f"edge-tts synthesis failed on line {i} ({last_exc}). "
                        "If outbound network is blocked in this container, generate per-line audio with your host speech tool "
                        "and pass --voice-lines voice-lines.json."
                    ) from last_exc

                trim_wav = tmp_dir / f"{filename_prefix}-{i:03d}-c{ci:02d}-trim.wav"
                _trim_and_convert(
                    raw_mp3,
                    trim_wav,
                    sample_rate=sample_rate,
                    channels=channels,
                    codec=codec,
                    trim_silence=trim_silence,
                )
                stitched_inputs.append((trim_wav, pause_after))
            stitched_wav = tmp_dir / f"{filename_prefix}-{i:03d}-stitched.wav"
            _stitch_wav_chunks_weighted(
                stitched_inputs,
                stitched_wav,
                sample_rate=sample_rate,
                channels=channels,
                codec=codec,
            )
            # Apply ONE single static linear gain across the entire line (zero dynamic loudnorm pumping!)
            _normalize_static_wav(
                stitched_wav, target, sample_rate=sample_rate, channels=channels, codec=codec
            )
        dur = probe_duration(target)
        if dur <= 0.05:
            raise ValueError(f"edge-tts line {i} is empty or silent")
        meta_path.write_text(cache_key, encoding="utf-8")
        paths[i] = target
        receipt[i] = {
            "index": i,
            "text": text,
            "path": target.name,
            "duration": round(dur, 4),
            "processing": {
                "backend": "edge-tts",
                "gender": gender,
                "voice": voice,
                "rate": rate,
                "pitch": pitch,
            },
            "wav_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        }
        print(
            json.dumps(
                {
                    "speech_line": i,
                    "status": "generated",
                    "backend": "edge-tts",
                    "gender": gender,
                    "voice": voice,
                    "rate": rate,
                }
            ),
            flush=True,
        )

    await asyncio.gather(*(_one(i, t) for i, t in enumerate(lines)))
    return [p for p in paths if p is not None], [r for r in receipt if r is not None]


def synthesize_studio_edge(
    lines: list[str],
    dest: Path,
    *,
    voice_gender: str = "female",
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
    timeout: float = 45.0,
    filename_prefix: str = "speech",
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
    trim_silence: bool = True,
    write_receipt: bool = True,
    fallback_reason: str = "",
) -> list[Path]:
    """Synthesize narration with the official 2-voice Edge TTS system (`AvaMultilingualNeural` / `YunxiNeural`)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if not edge_available(auto_install=True):
        raise ValueError(
            "edge-tts is not installed in this Python; run 'python3 -m pip install edge-tts', "
            "or pass --voice-lines voice-lines.json"
        )
    gender, chosen_voice, chosen_rate, chosen_pitch = resolve_edge_voice_params(
        voice_gender=voice_gender, voice=voice, rate=rate, pitch=pitch
    )

    if importlib.util.find_spec("edge_tts") is not None:
        paths, receipt = asyncio.run(
            _edge_synthesize_async(
                lines,
                dest,
                voice=chosen_voice,
                rate=chosen_rate,
                pitch=chosen_pitch,
                gender=gender,
                timeout=timeout,
                filename_prefix=filename_prefix,
                sample_rate=sample_rate,
                channels=channels,
                codec=codec,
                trim_silence=trim_silence,
            )
        )
    else:
        edge_cmd = find_edge_cli()
        if not edge_cmd:
            raise ValueError(
                "edge-tts requested but neither edge_tts module nor edge-tts CLI is installed"
            )
        paths = []
        receipt = []
        for i, text in enumerate(lines):
            clean_text = text.replace("\n", "").strip()
            if not clean_text:
                raise ValueError(f"speech line {i} must contain nonempty spoken text")
            target = dest / f"{filename_prefix}-{i:03d}.wav"
            cache_key = hashlib.sha256(
                f"edge-v2.8.2-static|{chosen_voice}|{chosen_rate}|{chosen_pitch}|{sample_rate}|{channels}|{codec}|{clean_text}".encode(
                    "utf-8"
                )
            ).hexdigest()[:16]
            meta_path = dest / f".{filename_prefix}-{i:03d}.meta"
            if (
                target.is_file()
                and target.stat().st_size > 2048
                and meta_path.is_file()
                and meta_path.read_text(encoding="utf-8").strip() == cache_key
            ):
                dur = probe_duration(target)
                if dur > 0.05:
                    paths.append(target)
                    receipt.append(
                        {
                            "index": i,
                            "text": text,
                            "path": target.name,
                            "duration": round(dur, 4),
                            "processing": {
                                "backend": "edge-tts",
                                "gender": gender,
                                "voice": chosen_voice,
                                "rate": chosen_rate,
                                "pitch": chosen_pitch,
                                "cached": True,
                            },
                            "wav_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                        }
                    )
                    continue
            breath_chunks = split_tts_breath_chunks(clean_text)
            with tempfile.TemporaryDirectory(prefix=".edge-cli-", dir=dest) as tmp:
                tmp_dir = Path(tmp)
                stitched_inputs: list[tuple[Path, float]] = []
                for ci, (chunk_text, pause_after) in enumerate(breath_chunks):
                    raw_mp3 = tmp_dir / f"{filename_prefix}-{i:03d}-c{ci:02d}.mp3"
                    last_exc: Exception | None = None
                    for attempt in range(3):
                        try:
                            subprocess.run(
                                [
                                    *edge_cmd,
                                    "--voice",
                                    chosen_voice,
                                    f"--rate={chosen_rate}",
                                    f"--pitch={chosen_pitch}",
                                    "--text",
                                    chunk_text,
                                    "--write-media",
                                    str(raw_mp3),
                                ],
                                check=True,
                                timeout=int(timeout),
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            )
                            if raw_mp3.is_file() and raw_mp3.stat().st_size > 0:
                                last_exc = None
                                break
                            last_exc = ValueError(
                                f"edge-tts CLI returned no audio for line {i} chunk {ci}"
                            )
                        except Exception as exc:
                            last_exc = exc
                        if attempt < 2:
                            time.sleep(1.5 * (attempt + 1))
                    if last_exc is not None:
                        raise ValueError(
                            f"edge-tts CLI failed on line {i}: {last_exc}"
                        ) from last_exc

                    trim_wav = tmp_dir / f"{filename_prefix}-{i:03d}-c{ci:02d}-trim.wav"
                    _trim_and_convert(
                        raw_mp3,
                        trim_wav,
                        sample_rate=sample_rate,
                        channels=channels,
                        codec=codec,
                        trim_silence=trim_silence,
                    )
                    stitched_inputs.append((trim_wav, pause_after))
                stitched_wav = tmp_dir / f"{filename_prefix}-{i:03d}-stitched.wav"
                _stitch_wav_chunks_weighted(
                    stitched_inputs,
                    stitched_wav,
                    sample_rate=sample_rate,
                    channels=channels,
                    codec=codec,
                )
                # Apply ONE single static linear gain across the entire line (zero dynamic loudnorm pumping!)
                _normalize_static_wav(
                    stitched_wav, target, sample_rate=sample_rate, channels=channels, codec=codec
                )
            dur = probe_duration(target)
            if dur <= 0.05:
                raise ValueError(f"edge-tts line {i} is empty or silent")
            meta_path.write_text(cache_key, encoding="utf-8")
            paths.append(target)
            receipt.append(
                {
                    "index": i,
                    "text": text,
                    "path": target.name,
                    "duration": round(dur, 4),
                    "processing": {
                        "backend": "edge-tts",
                        "gender": gender,
                        "voice": chosen_voice,
                        "rate": chosen_rate,
                        "pitch": chosen_pitch,
                    },
                    "wav_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                }
            )
            print(
                json.dumps(
                    {
                        "speech_line": i,
                        "status": "generated",
                        "backend": "edge-tts",
                        "gender": gender,
                        "voice": chosen_voice,
                        "rate": chosen_rate,
                    }
                ),
                flush=True,
            )

    if write_receipt:
        receipt_obj = {
            "backend": "edge-tts",
            "gender": gender,
            "voice": chosen_voice,
            "rate": chosen_rate,
            "pitch": chosen_pitch,
            "segments": receipt,
        }
        if fallback_reason:
            receipt_obj["note"] = fallback_reason
        (dest / "voice-generation.json").write_text(
            json.dumps(receipt_obj, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return paths


# Backwards-compatible alias for engines importing `synthesize_edge_fallback`
synthesize_edge_fallback = synthesize_studio_edge


def synthesize_remote_low_chat(
    lines: list[str],
    dest: Path,
    *,
    api_url: str | None = None,
    speed: float = 1.0,
    seed: int = 53,
    timeout: int = DEFAULT_REMOTE_TIMEOUT,
    concurrency: int = DEFAULT_REMOTE_CONCURRENCY,
    max_retries: int = DEFAULT_REMOTE_RETRIES,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    allow_edge_fallback: bool = True,
    filename_prefix: str = "speech",
    sample_rate: int = 24000,
    channels: int = 1,
    codec: str = "pcm_s24le",
    trim_silence: bool = True,
    write_receipt: bool = True,
) -> list[Path]:
    url = resolve_remote_url(api_url)
    if not url:
        raise ValueError(
            "explicit --tts remote requires STUDIO_VOICE_API_URL or --voice-api-url (default --tts auto uses edge-tts)"
        )
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    paths: list[Path | None] = [None] * len(lines)
    receipt: list[dict | None] = [None] * len(lines)

    def _request_chunk(chunk_text: str, line_idx: int, chunk_idx: int) -> bytes:
        payload = json.dumps({"text": chunk_text, "speed": float(speed), "seed": int(seed)}).encode(
            "utf-8"
        )
        last_exc: Exception | None = None
        for attempt in range(max(1, int(max_retries))):
            req = urllib.request.Request(
                f"{url}/synthesize",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    wav_bytes = resp.read()
                if len(wav_bytes) >= 1024:
                    return wav_bytes
                last_exc = ValueError(f"empty audio payload ({len(wav_bytes)} bytes)")
            except Exception as exc:
                last_exc = exc
                if _is_timeout_error(exc):
                    break
            if attempt + 1 < max_retries:
                wait_s = RETRY_BACKOFFS[min(attempt, len(RETRY_BACKOFFS) - 1)]
                time.sleep(wait_s)
        raise ValueError(
            f"remote TTS failed on line {line_idx} chunk {chunk_idx} ({url}/synthesize: {last_exc})"
        ) from last_exc

    def _one(i: int, text: str):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"speech line {i} must contain nonempty spoken text")
        clean_text = text.replace("\n", "").strip()
        chunks = split_tts_chunks(clean_text, max_chars=max_chunk_chars)
        target = dest / f"{filename_prefix}-{i:03d}.wav"
        with tempfile.TemporaryDirectory(prefix=".remote-tts-", dir=dest) as tmp:
            tmp_dir = Path(tmp)
            trimmed_chunks: list[Path] = []
            for c_idx, chunk_text in enumerate(chunks):
                wav_bytes = _request_chunk(chunk_text, i, c_idx)
                raw = tmp_dir / f"raw-{i:03d}-{c_idx:02d}.wav"
                proc = tmp_dir / f"proc-{i:03d}-{c_idx:02d}.wav"
                raw.write_bytes(wav_bytes)
                _trim_and_convert(
                    raw,
                    proc,
                    sample_rate=sample_rate,
                    channels=channels,
                    codec=codec,
                    trim_silence=trim_silence,
                )
                trimmed_chunks.append(proc)
            _stitch_wav_chunks(
                trimmed_chunks,
                target,
                sample_rate=sample_rate,
                channels=channels,
                codec=codec,
                pause_sec=DEFAULT_CHUNK_PAUSE_SEC,
            )
        dur = probe_duration(target)
        if dur <= 0.05:
            raise ValueError(f"remote TTS line {i} is silent or invalid")
        entry = {
            "index": i,
            "text": text,
            "chunks": chunks,
            "path": target.name,
            "duration": round(dur, 4),
            "processing": {
                "backend": "remote",
                "api_url": url,
                "speed": speed,
                "seed": seed,
                "chunk_count": len(chunks),
            },
            "wav_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        }
        return i, target, entry

    workers = max(1, min(int(concurrency), len(lines) or 1))
    try:
        if workers == 1:
            for i, text in enumerate(lines):
                idx, target, entry = _one(i, text)
                paths[idx] = target
                receipt[idx] = entry
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [pool.submit(_one, i, text) for i, text in enumerate(lines)]
                for fut in futs:
                    i, target, entry = fut.result()
                    paths[i] = target
                    receipt[i] = entry
    except Exception as exc:
        if allow_edge_fallback and edge_available(auto_install=True):
            return synthesize_studio_edge(
                lines,
                dest,
                voice_gender="female",
                filename_prefix=filename_prefix,
                sample_rate=sample_rate,
                channels=channels,
                codec=codec,
                trim_silence=trim_silence,
                write_receipt=write_receipt,
                fallback_reason=f"remote fallback: {exc}",
            )
        raise

    if write_receipt:
        (dest / "voice-generation.json").write_text(
            json.dumps(
                {
                    "backend": "remote",
                    "api_url": url,
                    "speed": speed,
                    "seed": seed,
                    "segments": receipt,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return [p for p in paths if p is not None]


def synthesize_local_mlx_low_chat(
    lines: list[str],
    dest: Path,
    *,
    profile_path: Path | None = None,
    model_path: Path | None = None,
    speed: float = 1.0,
    seed: int | None = None,
    filename_prefix: str = "speech",
    sample_rate: int | None = None,
    channels: int | None = None,
    codec: str = "pcm_s24le",
    trim_silence: bool = True,
) -> list[Path]:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("qwen-mlx needs Apple Silicon; use default --tts auto (edge-tts)")
    import mlx.core as mx
    import numpy as np
    import soundfile as sf
    from mlx_audio.tts.utils import load_model

    photo_scripts = str(STUDIO_ROOT / "engines/photo-story/scripts")
    if photo_scripts not in sys.path:
        sys.path.insert(0, photo_scripts)
    from voice_profile import process_voice, read_profile

    profile = read_profile(profile_path or DEFAULT_LOW_CHAT_PROFILE)
    if model_path is None:
        from huggingface_hub import snapshot_download

        model_path = snapshot_download(profile["model"], revision=profile["model_revision"])
    model = load_model(str(model_path))
    if getattr(model.config, "tts_model_type", None) != "base":
        raise ValueError("selected voice needs Qwen3-TTS Base, not VoiceDesign or CustomVoice")
    actual_seed = profile["seed"] if seed is None else seed
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    reference_text = Path(profile["reference_text"]).read_text(encoding="utf-8").strip()
    paths: list[Path] = []
    receipt: list[dict] = []
    for i, text in enumerate(lines):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"speech line {i} must contain nonempty spoken text")
        target = dest / f"{filename_prefix}-{i:03d}.wav"
        mx.random.seed(int(actual_seed))
        results = list(
            model.generate(
                text=text.replace("\n", ""),
                speed=1.0,
                lang_code="chinese",
                ref_audio=profile["reference_audio"],
                ref_text=reference_text,
            )
        )
        if not results:
            raise ValueError(f"no generated speech for line {i}")
        rates = {r.sample_rate for r in results}
        if len(rates) != 1:
            raise ValueError("unexpected mixed sample rates in one speech take")
        raw = dest / f"{filename_prefix}-{i:03d}-raw.wav"
        data = np.concatenate([np.asarray(r.audio).reshape(-1) for r in results])
        if data.size == 0 or float(np.max(np.abs(data))) < 0.0001:
            raise ValueError(f"generated line {i} is empty or silent")
        sf.write(raw, data, rates.pop(), subtype="PCM_24")
        proc_target = dest / f".proc-{filename_prefix}-{i:03d}.wav"
        processing = process_voice(raw, proc_target, profile, speed)
        if sample_rate is not None or channels is not None or trim_silence:
            _trim_and_convert(
                proc_target,
                target,
                sample_rate=sample_rate or 24000,
                channels=channels or 1,
                codec=codec,
                trim_silence=trim_silence,
            )
            proc_target.unlink(missing_ok=True)
        else:
            proc_target.replace(target)
        paths.append(target)
        receipt.append(
            {
                "index": i,
                "text": text,
                "path": target.name,
                "duration": round(probe_duration(target), 4),
                "processing": processing,
                "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
            }
        )
        raw.unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "speech_line": i,
                    "status": "generated",
                    "backend": "qwen-mlx",
                    "preset": profile["id"],
                }
            ),
            flush=True,
        )

    (dest / "voice-generation.json").write_text(
        json.dumps(
            {
                "backend": "qwen-mlx",
                "preset": profile["id"],
                "speed": speed,
                "model": str(model_path or profile["model"]),
                "seed": actual_seed,
                "reference_sha256": profile["reference_sha256"],
                "segments": receipt,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return paths
