#!/usr/bin/env python3
# ruff: noqa: E402
"""Generate finalized recipe captions with the unified 2-voice Edge TTS system (`AvaMultilingualNeural` / `YunxiNeural`)."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
STUDIO_SCRIPTS = ROOT.parents[1] / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))
from studio_voice import (
    DEFAULT_REMOTE_CONCURRENCY,
    DEFAULT_REMOTE_TIMEOUT,
    FEMALE_VOICE_ID,
    FEMALE_VOICE_PITCH,
    FEMALE_VOICE_RATE,
    resolve_edge_voice_params,
    resolve_studio_backend,
    synthesize_local_mlx_low_chat,
    synthesize_remote_low_chat,
    synthesize_studio_edge,
)
from studio_voice import (
    edge_available as _studio_edge_available,
)

DEFAULT_PROFILE = ROOT / "assets/voices/low-chat/profile.json"
DEFAULT_EDGE_VOICE = FEMALE_VOICE_ID
DEFAULT_EDGE_PITCH = FEMALE_VOICE_PITCH
DEFAULT_EDGE_RATE = FEMALE_VOICE_RATE


def edge_available():
    return _studio_edge_available(auto_install=False)


def resolve_tts_backend(requested="auto", api_url=None, voice_gender="female"):
    return resolve_studio_backend(requested, api_url=api_url, voice_gender=voice_gender)


def generate_remote_lines(
    lines,
    dest,
    api_url=None,
    speed=1.0,
    seed=53,
    timeout=DEFAULT_REMOTE_TIMEOUT,
    concurrency=DEFAULT_REMOTE_CONCURRENCY,
    allow_edge_fallback=True,
):
    return synthesize_remote_low_chat(
        lines,
        dest,
        api_url=api_url,
        speed=speed,
        seed=seed,
        timeout=timeout,
        concurrency=concurrency,
        allow_edge_fallback=allow_edge_fallback,
        filename_prefix="speech",
        sample_rate=24000,
        channels=1,
        codec="pcm_s24le",
        trim_silence=True,
        write_receipt=True,
    )


def _probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def generate_edge_lines(
    lines, dest, voice=None, rate=None, pitch=None, timeout=45, voice_gender="female"
):
    return synthesize_studio_edge(
        lines,
        dest,
        voice_gender=voice_gender,
        voice=voice,
        rate=rate,
        pitch=pitch,
        timeout=timeout,
        filename_prefix="speech",
        sample_rate=24000,
        channels=1,
        codec="pcm_s24le",
        trim_silence=True,
        write_receipt=True,
    )


def generate_lines(
    lines, dest, profile_path=DEFAULT_PROFILE, model_path=None, speed=1.0, seed=None
):
    return synthesize_local_mlx_low_chat(
        lines,
        dest,
        profile_path=profile_path,
        model_path=model_path,
        speed=speed,
        seed=seed,
        filename_prefix="speech",
        sample_rate=24000,
        channels=1,
        codec="pcm_s24le",
        trim_silence=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", choices=("auto", "edge", "qwen-mlx", "remote"), default="auto")
    parser.add_argument("--voice-gender", choices=("female", "male"), default="female")
    parser.add_argument("--voice-api-url", help="optional explicit remote synthesis server URL")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument(
        "--model", type=Path, help="local Base model directory (only for --backend qwen-mlx)"
    )
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--voice", default=None)
    parser.add_argument("--pitch", default=None)
    parser.add_argument("--rate", default=None)
    parser.add_argument("--timeout", type=float, default=45)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new directory")
    recipe = json.loads(args.recipe.read_text(encoding="utf-8"))
    captions = sorted(recipe.get("captions", []), key=lambda c: c["start"])
    if not captions:
        parser.error("recipe has no finalized captions")
    backend = resolve_tts_backend(
        args.backend, api_url=args.voice_api_url, voice_gender=args.voice_gender
    )
    if backend == "qwen-mlx":
        paths = generate_lines(
            [c["text"] for c in captions], args.out, args.profile, args.model, args.speed
        )
        preset_name = "low-chat"
    elif backend == "remote":
        paths = generate_remote_lines(
            [c["text"] for c in captions],
            args.out,
            api_url=args.voice_api_url,
            speed=args.speed,
            allow_edge_fallback=(args.backend == "auto"),
        )
        preset_name = "remote"
    else:
        paths = generate_edge_lines(
            [c["text"] for c in captions],
            args.out,
            args.voice,
            args.rate,
            args.pitch,
            args.timeout,
            voice_gender=args.voice_gender,
        )
        _, preset_name, _, _ = resolve_edge_voice_params(
            args.voice_gender, args.voice, args.rate, args.pitch
        )
    manifest = {
        "preset": preset_name,
        "backend": backend,
        "gender": args.voice_gender,
        "lines": [
            {"id": c["id"], "text": c["text"], "path": p.name} for c, p in zip(captions, paths)
        ],
    }
    (args.out / "voice-lines.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
