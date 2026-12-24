#!/usr/bin/env python3
"""Deterministic frame-by-frame HTML-to-MP4 renderer using Playwright + ffmpeg pipe (fallback when HyperFrames CLI is unavailable)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


def render_with_playwright(project_dir: Path, out_mp4: Path, fps: int = 24) -> Path:
    from playwright.sync_api import sync_playwright

    html_path = (project_dir / "index.html").resolve()
    html_text = html_path.read_text(encoding="utf-8")
    dur_m = re.search(r'data-duration="([\d.]+)"', html_text)
    w_m = re.search(r'data-width="(\d+)"', html_text)
    h_m = re.search(r'data-height="(\d+)"', html_text)
    duration = float(dur_m.group(1)) if dur_m else 20.0
    width = int(w_m.group(1)) if w_m else 1080
    height = int(h_m.group(1)) if h_m else 1920
    total_frames = max(1, int(round(duration * fps)))

    audio_wav = project_dir / "assets/audio.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(fps),
        "-i",
        "-",
    ]
    if audio_wav.is_file():
        cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]

    ff_proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                exe = next(
                    (
                        c
                        for c in (
                            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                            "/Applications/Chromium.app/Contents/MacOS/Chromium",
                            "/usr/bin/chromium",
                            "/usr/bin/google-chrome",
                        )
                        if Path(c).is_file()
                    ),
                    None,
                )
                if not exe:
                    raise
                browser = p.chromium.launch(headless=True, executable_path=exe)
            page = browser.new_page(
                viewport={"width": width, "height": height}, device_scale_factor=1
            )
            page.goto(html_path.as_uri(), wait_until="load")
            page.wait_for_timeout(150)
            for frame_idx in range(total_frames):
                t = frame_idx / fps
                page.evaluate("(t) => { if (window.__seek) window.__seek(t); }", t)
                jpg = page.screenshot(type="jpeg", quality=92)
                assert ff_proc.stdin is not None
                ff_proc.stdin.write(jpg)
            browser.close()
    finally:
        if ff_proc.stdin:
            ff_proc.stdin.close()
        rc = ff_proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg encoding exited with code {rc}")
    return out_mp4
