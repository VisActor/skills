#!/usr/bin/env python3
"""Deterministic frame-by-frame HTML-to-MP4 renderer using Playwright + ffmpeg image2pipe."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path


def _ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if Path(cand).is_file():
            return cand
    return "ffmpeg"


def render_with_playwright(project_dir: Path, out_mp4: Path, fps: int | None = None) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        import glob

        for py in sorted(glob.glob(str(Path.cwd() / ".cache/*/bin/python"))):
            if (
                subprocess.run(
                    [py, "-c", "import playwright"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ).returncode
                == 0
            ):
                code = (
                    f"import sys; sys.path.insert(0, {str(Path(__file__).parent)!r}); "
                    f"from pathlib import Path; from playwright_render import render_with_playwright; "
                    f"render_with_playwright(Path({str(project_dir)!r}), Path({str(out_mp4)!r}), fps={fps!r})"
                )
                subprocess.run([py, "-c", code], check=True)
                return out_mp4
        raise

    html_path = (project_dir / "index.html").resolve()
    html_text = html_path.read_text(encoding="utf-8")
    dur_m = re.search(r'data-duration="([\d.]+)"', html_text)
    w_m = re.search(r'data-width="(\d+)"', html_text)
    h_m = re.search(r'data-height="(\d+)"', html_text)
    fps_m = re.search(r'data-fps="(\d+)"', html_text)

    duration = float(dur_m.group(1)) if dur_m else 30.0
    width = int(w_m.group(1)) if w_m else 1080
    height = int(h_m.group(1)) if h_m else 1440
    actual_fps = fps or (int(fps_m.group(1)) if fps_m else 30)
    total_frames = max(1, int(round(duration * actual_fps)))

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    audio_wav = project_dir / "assets/audio.wav"
    cmd = [
        _ffmpeg_bin(),
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(actual_fps),
        "-i",
        "-",
    ]
    if audio_wav.is_file():
        cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]

    ff_proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    chrome_candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    exe_path = next((c for c in chrome_candidates if Path(c).is_file()), None)
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                if not exe_path:
                    raise
                browser = p.chromium.launch(
                    headless=True,
                    executable_path=exe_path,
                    args=[
                        "--disable-gpu-sandbox",
                        "--use-gl=angle",
                        "--use-angle=metal",
                        "--enable-webgl",
                    ],
                )
            page = browser.new_page(
                viewport={"width": width, "height": height}, device_scale_factor=1
            )
            page.goto(html_path.as_uri(), wait_until="load")
            page.evaluate("() => window.__mediaReady ? window.__mediaReady : Promise.resolve()")
            page.wait_for_timeout(150)
            for frame_idx in range(total_frames):
                t = frame_idx / actual_fps
                page.evaluate(
                    "async (t) => { if (window.__seekAsync) await window.__seekAsync(t); else if (window.__seek) window.__seek(t); }",
                    t,
                )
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
