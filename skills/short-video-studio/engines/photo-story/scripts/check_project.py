#!/usr/bin/env python3
"""Check a production timeline; no generation, download or automatic editing."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlparse


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def remote(value):
    return isinstance(value, str) and urlparse(value).scheme in {"https", "http"}


def inspect(data, base, local=False, delivery=False):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["project must be an object"], warnings
    if data.get("version") != 1:
        errors.append("version must be 1")
    if data.get("status") not in ("planning", "production", "delivered"):
        errors.append("status must be planning, production or delivered")
    duration = data.get("duration")
    if not number(duration) or duration <= 0:
        errors.append("duration must be a finite positive number")
        duration = 0
    canvas = data.get("canvas")
    if not isinstance(canvas, dict):
        errors.append("canvas must be an object")
        canvas = {}
    for key in ("width", "height"):
        value = canvas.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            errors.append(f"canvas.{key} must be a positive integer")
    if not number(canvas.get("fps")) or canvas["fps"] <= 0:
        errors.append("canvas.fps must be positive")
    if "audio_required" in data and not isinstance(data["audio_required"], bool):
        errors.append("audio_required must be boolean")

    def rows(key, required=True):
        value = data.get(key, [])
        if not isinstance(value, list) or (required and not value):
            errors.append(f"{key} must be {'a nonempty' if required else 'an'} array")
            return []
        result, ids = [], set()
        for i, row in enumerate(value):
            if not isinstance(row, dict):
                errors.append(f"{key}[{i}] must be an object")
                continue
            ident = row.get("id")
            if not isinstance(ident, str) or not ident or ident in ids:
                errors.append(f"{key}[{i}] has missing or duplicate id")
                continue
            ids.add(ident)
            result.append(row)
        return result

    def interval(row):
        start, end = row.get("start"), row.get("end")
        if not number(start) or not number(end) or not 0 <= start < end <= duration + 1e-6:
            errors.append(f"{row['id']}: invalid or out-of-range interval")
            return False
        return True

    asset_rows = rows("assets", required=False)
    assets = {row["id"]: row for row in asset_rows}
    for asset in asset_rows:
        if asset.get("kind") not in ("image", "video", "audio", "font"):
            errors.append(f"{asset['id']}: invalid asset kind")
        if not isinstance(asset.get("path"), str) or not asset["path"].strip():
            errors.append(f"{asset['id']}: asset path is required")

    scenes = rows("scenes")
    scene_map = {}
    cursor = 0
    for scene in scenes:
        if interval(scene):
            scene_map[scene["id"]] = scene
            if abs(scene["start"] - cursor) > 1e-6:
                errors.append(
                    f"{scene['id']}: scenes must be ordered, contiguous and nonoverlapping"
                )
            cursor = scene["end"]
    if abs(cursor - duration) > 1e-6:
        errors.append("scenes must cover the full duration")

    used, voices = set(), {}
    events = rows("events")
    kinds = {"image": "image", "video": "video", "voice": "audio", "music": "audio", "sfx": "audio"}
    for event in events:
        valid = interval(event)
        kind = event.get("type")
        if not isinstance(kind, str) or kind not in {*kinds, "text", "transition"}:
            errors.append(f"{event['id']}: invalid event type")
            continue
        if kind == "text" and (not isinstance(event.get("text"), str) or not event["text"].strip()):
            errors.append(f"{event['id']}: text content is required")
        aid = event.get("asset_id")
        if kind in kinds or aid is not None:
            if not isinstance(aid, str) or aid not in assets:
                errors.append(f"{event['id']}: unknown asset_id")
            else:
                used.add(aid)
                if kind in kinds and assets[aid].get("kind") != kinds[kind]:
                    errors.append(f"{event['id']}: incompatible asset kind")
                if kind == "voice" and assets[aid].get("role") == "voice-reference":
                    errors.append(f"{event['id']}: voice reference is not a final narration track")
        if "source_start" in event and (
            not number(event["source_start"]) or event["source_start"] < 0
        ):
            errors.append(f"{event['id']}: source_start must be finite and nonnegative")
        if "timing_basis" in event and event["timing_basis"] not in ("estimated", "measured"):
            errors.append(f"{event['id']}: timing_basis must be estimated or measured")
        links = event.get("scene_ids", [])
        if not isinstance(links, list):
            errors.append(f"{event['id']}: scene_ids must be an array")
            links = []
        bounds = []
        for sid in links:
            if not isinstance(sid, str) or sid not in scene_map:
                errors.append(f"{event['id']}: unknown scene_id")
                continue
            scene = scene_map[sid]
            bounds.append(scene)
            if valid and (event["start"] >= scene["end"] or event["end"] <= scene["start"]):
                errors.append(f"{event['id']}: does not intersect scene {sid}")
        if (
            valid
            and bounds
            and (
                event["start"] < min(s["start"] for s in bounds) - 1e-6
                or event["end"] > max(s["end"] for s in bounds) + 1e-6
            )
        ):
            errors.append(f"{event['id']}: extends beyond linked scenes")
        if kind == "voice" and valid:
            speaker = event.get("speaker", "narrator")
            if not isinstance(speaker, str) or not speaker:
                errors.append(f"{event['id']}: speaker must be a nonempty string")
            else:
                voices.setdefault(speaker, []).append(event)
        if event.get("timing_basis") == "estimated":
            warnings.append(f"{event['id']}: timing is estimated, not media-aligned")
    for speaker, spans in voices.items():
        spans.sort(key=lambda e: e["start"])
        latest = None
        for span in spans:
            if latest and span["start"] < latest["end"] - 1e-6:
                errors.append(f"{speaker}: overlapping voice events {latest['id']} / {span['id']}")
            if latest is None or span["end"] > latest["end"]:
                latest = span

    required = data.get("audio_requirements", {})
    if not isinstance(required, dict):
        errors.append("audio_requirements must be an object")
    else:
        for role, needed in required.items():
            if not isinstance(needed, bool):
                errors.append(f"audio_requirements.{role} must be boolean")
                continue
            if needed and not any(
                e.get("type") == role
                and isinstance(e.get("asset_id"), str)
                and e["asset_id"] in assets
                and assets[e["asset_id"]].get("kind") == "audio"
                and number(e.get("gain", 1))
                and e.get("gain", 1) > 0
                for e in events
            ):
                errors.append(f"required audio role is missing or muted: {role}")

    for marker in rows("markers", required=False):
        t = marker.get("time")
        if not number(t) or not 0 <= t <= duration:
            errors.append(f"{marker['id']}: marker time out of range")
        basis = marker.get("timing_basis")
        if basis not in ("estimated", "measured"):
            errors.append(f"{marker['id']}: timing_basis must be estimated or measured")
        aid = marker.get("source_asset_id")
        if marker.get("kind") == "beat" or aid is not None:
            if (
                not isinstance(aid, str)
                or aid not in assets
                or assets[aid].get("kind") not in ("audio", "video")
            ):
                errors.append(f"{marker['id']}: marker requires a real audio/video source asset")
            else:
                used.add(aid)
        if basis == "estimated":
            warnings.append(f"{marker['id']}: marker has not been measured")

    if local:
        for aid in sorted(used):
            path = assets[aid].get("path")
            if not isinstance(path, str) or not path.strip():
                continue
            if remote(path):
                errors.append(
                    f"{aid}: remote asset is not local media; materialize through an allowed path"
                )
            elif not (base / path).is_file() or (base / path).stat().st_size == 0:
                errors.append(f"{aid}: local asset is missing or empty: {path}")

    if delivery:
        if data.get("status") != "delivered":
            errors.append("delivery requires status=delivered")
        output = data.get("output", {})
        if not isinstance(output, dict):
            output = {}
        name = output.get("mp4")
        if not isinstance(name, str) or not name or remote(name):
            errors.append("delivery requires a local output.mp4 path")
        elif not (base / name).is_file() or (base / name).stat().st_size == 0:
            errors.append("output.mp4 is missing or empty")
        elif not shutil.which("ffprobe"):
            errors.append("ffprobe is unavailable; output encoding and duration are not verified")
        else:
            try:
                proc = subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_format",
                        "-show_streams",
                        "-of",
                        "json",
                        str((base / name).resolve()),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=True,
                )
                info = json.loads(proc.stdout)
                if "mp4" not in info.get("format", {}).get("format_name", "").split(","):
                    errors.append("output container is not MP4")
                streams = info.get("streams", [])
                video = next((s for s in streams if s.get("codec_type") == "video"), None)
                if not video:
                    errors.append("output has no video stream")
                else:
                    for key in ("width", "height"):
                        if video.get(key) != canvas.get(key):
                            errors.append(f"output {key} differs from canvas")
                    fps = float(Fraction(video.get("avg_frame_rate", "0")))
                    if number(canvas.get("fps")) and abs(fps - canvas["fps"]) > 0.02:
                        errors.append("output frame rate differs from canvas")
                if data.get("audio_required", True) and not any(
                    s.get("codec_type") == "audio" for s in streams
                ):
                    errors.append("output is missing required audio")
                actual = float(info["format"]["duration"])
                tolerance = (
                    max(0.1, 2 / canvas["fps"])
                    if number(canvas.get("fps")) and canvas["fps"] > 0
                    else 0.1
                )
                if not math.isfinite(actual) or abs(actual - duration) > tolerance:
                    errors.append(
                        f"output duration differs from timeline: {actual:g}s vs {duration:g}s"
                    )
            except (
                subprocess.SubprocessError,
                OSError,
                ValueError,
                KeyError,
                ZeroDivisionError,
            ) as exc:
                errors.append(f"output inspection failed: {exc}")
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path)
    parser.add_argument("--require-local-media", action="store_true")
    parser.add_argument("--delivery", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.timeline.read_text(encoding="utf-8"))
        errors, warnings = inspect(
            data, args.timeline.resolve().parent, args.require_local_media, args.delivery
        )
    except (OSError, ValueError) as exc:
        errors, warnings = [str(exc)], []
    print(
        json.dumps(
            {"ok": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2
        )
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
