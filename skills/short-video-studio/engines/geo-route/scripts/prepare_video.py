#!/usr/bin/env python3
"""Compile a travel v2 plan into an editable HyperFrames HTML video project."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from travel_html import prepare_travel_html


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--font-config",
        type=Path,
        help="Work-environment font configuration; or SHORT_VIDEO_FONT_CONFIG",
    )
    ap.add_argument(
        "--voice-model",
        type=Path,
        help="Optional cached Qwen Base model for Apple Silicon narration",
    )
    ap.add_argument("--voice-lines", type=Path, help="Approved finalized per-line recordings")
    ap.add_argument(
        "--tts",
        choices=("auto", "edge", "qwen-mlx", "remote"),
        default="auto",
        help="Narration backend: auto (free edge-tts official 2-voice system: female AvaMultilingualNeural +10% / male YunxiNeural +8%), edge, qwen-mlx, or remote",
    )
    ap.add_argument(
        "--install", action="store_true", help="Install pinned HTML renderer dependencies"
    )
    args = ap.parse_args()
    try:
        prepare_travel_html(
            args.plan.resolve(),
            args.out.resolve(),
            font_config=args.font_config,
            voice_model=args.voice_model,
            voice_lines=args.voice_lines,
            install=args.install,
            tts=args.tts,
        )
    except (ValueError, KeyError, FileNotFoundError) as exc:
        ap.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
