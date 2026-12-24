#!/usr/bin/env python3
"""Encode a complete frame sequence, optional timed audio, and editable delivery."""

import argparse
import html
import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from video_policy import validate_soundtrack


def encode(project, reuse_video=None):
    data = json.loads((project / "movie.json").read_text())
    duration, fps = data["duration"], data["fps"]
    if data.get("designMode") == "authored":
        validate_soundtrack(data, project)
    count = math.ceil(duration * fps - 1e-7)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ValueError("ffmpeg and ffprobe must be on PATH")
    if reuse_video is not None:
        reuse_video = Path(reuse_video).resolve()
        if reuse_video == project / "video.mp4":
            raise ValueError("Visual source and output must be different files")
        source_probe = json.loads(
            subprocess.check_output(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_streams",
                    "-show_format",
                    "-of",
                    "json",
                    str(reuse_video),
                ]
            )
        )
        source_v = next((v for v in source_probe["streams"] if v["codec_type"] == "video"), {})
        if (
            source_v.get("codec_name") != "h264"
            or (source_v.get("width"), source_v.get("height")) != (data["width"], data["height"])
            or abs(float(source_probe["format"]["duration"]) - duration) > 0.05
            or abs(float(Fraction(source_v.get("avg_frame_rate", "0/1"))) - fps) > 0.001
            or int(source_v.get("nb_frames", -1)) != count
        ):
            raise ValueError(
                "Reused visual stream must match the authored dimensions, fps, frame count and duration"
            )
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-y", "-i", str(reuse_video)]
    else:
        expected = {f"{i:05d}.jpg" for i in range(count)}
        actual = {p.name for p in (project / "frames").glob("*.jpg")}
        if expected != actual:
            raise ValueError(
                f"Incomplete frame sequence: expected {count}, missing {len(expected - actual)}, extra {len(actual - expected)}"
            )
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(project / "frames/%05d.jpg"),
        ]
    tracks = data.get("audio", [])
    credit_rows = [
        "\n".join(str(t[k]) for k in ["credit", "source", "licenseUrl", "changes"] if t.get(k))
        for t in tracks
        if t.get("role") == "bgm"
    ]
    music_credit = "\n\n".join(credit_rows)
    if music_credit:
        (project / "music-credits.txt").write_text(music_credit + "\n")
    for track in tracks:
        if track.get("loop") is True:
            cmd += ["-stream_loop", "-1"]
        cmd += ["-i", str(project / track["src"])]
    if tracks:
        filters = []
        for i, track in enumerate(tracks, 1):
            start = track.get("start", 0)
            remaining = min(track.get("duration", duration - start), duration - start)
            if remaining <= 0:
                raise ValueError("Audio track starts after film end")
            filters.append(
                f"[{i}:a]atrim=start={track.get('offset', 0)}:duration={remaining},asetpts=PTS-STARTPTS,"
                f"volume={track.get('volume', 0.15)},afade=t=in:d=0.1,"
                f"afade=t=out:st={max(0, remaining - 0.5)}:d=0.5,"
                f"adelay={round(start * 1000)}:all=1[a{i}]"
            )
        mix = data.get("soundtrack", {}).get("mix")
        bus = (
            "".join(f"[a{i}]" for i in range(1, len(tracks) + 1))
            + f"amix=inputs={len(tracks)}:normalize=0,apad,"
        )
        if mix:
            bus += f"atrim=0:{duration},loudnorm=I={mix['targetLUFS']}:TP={mix['truePeakDbTP']}:LRA={mix['loudnessRange']}"
        else:
            bus += f"alimiter=limit=0.89,atrim=0:{duration}"
        filters.append(bus + "[audio]")
        cmd += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v",
            "-map",
            "[audio]",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "192k",
        ]
    else:
        cmd += ["-an"]
    if reuse_video is not None:
        cmd += ["-map_metadata", "-1", "-c:v", "copy"]
    else:
        cmd += [
            "-vf",
            "scale=in_range=pc:out_range=tv,format=yuv420p,setsar=1",
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-crf",
            "19",
            "-preset",
            "fast",
        ]
    cmd += ["-t", str(duration), "-movflags", "+faststart", str(project / "video.mp4")]
    if music_credit:
        cmd[-1:-1] = ["-metadata", "comment=" + music_credit]
    subprocess.run(cmd, check=True)
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-y",
            "-ss",
            str(min(3, duration / 2)),
            "-i",
            str(project / "video.mp4"),
            "-frames:v",
            "1",
            str(project / "poster.jpg"),
        ],
        check=True,
    )
    # Read the real encoded media; source metadata alone doesn't establish success.
    probe = json.loads(
        subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(project / "video.mp4"),
            ]
        )
    )
    v = next(x for x in probe["streams"] if x["codec_type"] == "video")
    if v.get("sample_aspect_ratio") != "1:1" or v.get("display_aspect_ratio") != "9:16":
        raise ValueError(
            "Encoded outfit video must have square pixels and display aspect ratio 9:16"
        )
    if (v["width"], v["height"]) != (data["width"], data["height"]) or abs(
        float(probe["format"]["duration"]) - duration
    ) > 0.1:
        raise ValueError("Encoded dimensions or duration do not match the plan")
    audio_stream = any(s["codec_type"] == "audio" for s in probe["streams"])
    audio_report = {"present": audio_stream, "verified": False}
    if data.get("soundtrack", {}).get("mode") == "music":
        if not audio_stream:
            raise ValueError("BGM requested but final MP4 has no audio stream")
        analysis = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-i",
                str(project / "video.mp4"),
                "-vn",
                "-af",
                "astats=metadata=0:reset=0",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        levels = re.findall(r"RMS level dB: ([-+0-9.a-z]+)", analysis.stderr)
        rms = float(levels[-1]) if levels else float("-inf")
        if not math.isfinite(rms) or rms < -60:
            raise ValueError("Final MP4 audio is silent or effectively inaudible")
        audio_report.update(verified=True, rms_db=rms)
        mix = data.get("soundtrack", {}).get("mix")
        if mix:
            check = subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-i",
                    str(project / "video.mp4"),
                    "-vn",
                    "-af",
                    "loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json",
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            measurements = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', check.stderr, re.S)
            if not measurements:
                raise ValueError("No actual loudness measurement from encoded audio")
            measured = json.loads(measurements[-1])
            lufs = float(measured["input_i"])
            peak = float(measured["input_tp"])
            if (
                not math.isfinite(lufs)
                or abs(lufs - mix["targetLUFS"]) > 2.5
                or peak > mix["truePeakDbTP"] + 0.8
            ):
                raise ValueError("Encoded loudness or true peak does not meet the authored mix")
            audio_report.update(
                integrated_lufs=lufs,
                true_peak_dbtp=peak,
                loudness_range=float(measured["input_lra"]),
                mix=mix,
            )

    if reuse_video is not None:

        def stream_hash(file):
            value = subprocess.check_output(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-i",
                    str(file),
                    "-map",
                    "0:v:0",
                    "-c",
                    "copy",
                    "-f",
                    "hash",
                    "-hash",
                    "sha256",
                    "-",
                ],
                text=True,
            ).strip()
            return value.split("=", 1)[1]

        previous, current = stream_hash(reuse_video), stream_hash(project / "video.mp4")
        if previous != current:
            raise ValueError("Soundtrack replacement changed the visual stream")
        (project / "visual-reuse.json").write_text(
            json.dumps(
                {"video_sha256": current, "source_video_sha256": previous, "unchanged": True},
                indent=2,
            )
        )
    (project / "audio-verification.json").write_text(json.dumps(audio_report, indent=2))
    title = html.escape(data.get("title", "视频"))
    credits = "；".join(str(x.get("credit", "")) for x in tracks if x.get("role") == "bgm")
    status = ("配乐：" + credits) if audio_stream else "按要求静音"
    palette = data.get("visual", {}).get("palette", {})
    bg = palette.get("bg", "#171a1b")
    ink = palette.get("ink", "#f7f7f4")
    source_credit = (
        "<details><summary>素材来源</summary><p>"
        + html.escape(str(data.get("credit", "")))
        + "</p></details>"
        if data.get("credit")
        else ""
    )
    scene_rows = []
    for scene in data.get("scenes", []):
        label = html.escape(str(scene.get("credit", "")))
        url = str(scene.get("source", ""))
        if url.startswith(("https://", "http://")):
            label = '<a href="' + html.escape(url, quote=True) + '">' + label + "</a>"
        scene_rows.append(
            "<p>" + label + " · " + html.escape(str(scene.get("license", ""))) + "</p>"
        )
    if scene_rows:
        source_credit += (
            "<details><summary>合成场景来源</summary>" + "".join(scene_rows) + "</details>"
        )
    music_rows = []
    for track in tracks:
        if track.get("role") != "bgm":
            continue
        row = html.escape(str(track.get("credit", "")))
        for label, key in [("原曲", "source"), ("许可", "licenseUrl")]:
            url = str(track.get(key, ""))
            if url.startswith(("https://", "http://")):
                row += ' · <a href="' + html.escape(url, quote=True) + '">' + label + "</a>"
        if track.get("changes"):
            row += " · " + html.escape(str(track["changes"]))
        music_rows.append("<p>" + row + "</p>")
    if music_rows:
        source_credit += "<details><summary>配乐来源</summary>" + "".join(music_rows) + "</details>"
    # The result plays the encoded, audible MP4. Canvas remains an editable visual preview.
    result = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + title
        + "</title><style>*{box-sizing:border-box}body{margin:0;padding:20px;background:"
        + bg
        + ";color:"
        + ink
        + ";font:16px/1.6 system-ui}main{max-width:680px;margin:auto}h1{font-size:24px}video{display:block;width:100%;max-height:78svh;aspect-ratio:9/16;object-fit:contain;background:#000}nav{display:flex;gap:18px;flex-wrap:wrap;margin:16px 0}a{color:inherit}p{overflow-wrap:anywhere}</style><main><h1>"
        + title
        + '</h1><video controls playsinline preload="metadata" poster="poster.jpg" src="video.mp4"></video><p>'
        + html.escape(status)
        + "</p>"
        + source_credit
        + '<nav><a href="video.mp4" download>下载视频</a><a href="editable-source.zip" download>可编辑工程</a><a href="editor.html">编辑画面预览</a></nav></main></html>'
    )
    if music_credit:
        result = result.replace(
            "</nav>", '<a href="music-credits.txt" download>配乐署名</a></nav>', 1
        )
    (project / "index.html").write_text(result)
    with zipfile.ZipFile(project / "editable-source.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(project.rglob("*")):
            if (
                p.is_file()
                and p.name != "editable-source.zip"
                and "frames" not in p.relative_to(project).parts
            ):
                z.write(p, p.relative_to(project))
    print(
        json.dumps(
            dict(
                video=str(project / "video.mp4"),
                seconds=probe["format"]["duration"],
                frames=count,
                audio=any(s["codec_type"] == "audio" for s in probe["streams"]),
            )
        )
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument(
        "--reuse-video",
        type=Path,
        help="Replace soundtrack while copying a matching existing H264 visual stream",
    )
    a = ap.parse_args()
    try:
        encode(a.project.resolve(), a.reuse_video)
    except ValueError as exc:
        ap.exit(2, str(exc) + "\n")
