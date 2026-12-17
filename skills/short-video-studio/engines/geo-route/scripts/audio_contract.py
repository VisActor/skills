"""Keep required music and speech explicit; missing audio is not a silent opt-out."""

import math
import re
import subprocess
from html.parser import HTMLParser


def requirements(data):
    mode = data.get("sound_mode", "narrated")
    if mode not in ("narrated", "music_only", "silent"):
        raise ValueError("sound_mode must be narrated, music_only or silent")
    if mode != "silent" and data.get("audio_required") is False:
        raise ValueError(
            "audio_required=false cannot replace required BGM/voice; prepare audio or record the user's explicit sound-mode choice"
        )
    if mode == "silent" and not str(data.get("silent_reason", "")).strip():
        raise ValueError(
            "silent mode needs the user's actual request recorded in silent_reason; unavailable audio is not a request for silence"
        )
    return {"music": mode != "silent", "voice": mode == "narrated"}


def check_tracks(data):
    required = requirements(data)
    observed = set()
    for track in data.get("audio", []):
        try:
            gain = float(track.get("gain", 1))
            active = (
                math.isfinite(gain) and gain > 0 and float(track["end"]) > float(track["start"])
            )
        except (TypeError, ValueError, KeyError):
            active = False
        if active:
            observed.add("voice" if track.get("role") == "narration" else track.get("role"))
    missing = [role for role, needed in required.items() if needed and role not in observed]
    if missing:
        raise ValueError(
            "required audio is not ready: "
            + ", ".join(missing)
            + "; run prepare_audio.py or supply actual audio files; do not change audio_required to false"
        )
    return required


def level(path, start=None, length=None, gain=1):
    command = ["ffmpeg", "-hide_banner", "-v", "info"]
    if start is not None:
        command += ["-ss", str(start)]
    command += ["-i", str(path)]
    if length is not None:
        command += ["-t", str(length)]
    command += ["-vn", "-af", f"volume={gain},volumedetect", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    match = re.search(r"max_volume:\s*([-\d.]+|\-inf)\s*dB", result.stderr)
    if result.returncode or not match:
        raise ValueError(f"cannot measure an actual audio signal: {path}")
    return float(match.group(1)), result.stderr


def audit_sources(data, project):
    required = requirements(data)
    if any(e.get("type") == "sfx" and e.get("gain", 1) > 0 for e in data.get("events", [])):
        required["sfx"] = True
    asset_map = {a["id"]: a for a in data.get("assets", [])}

    class AudioTags(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "audio" and attrs.get("id"):
                self.tags[attrs["id"]] = attrs

    parser = AudioTags()
    parser.feed((project / "index.html").read_text(encoding="utf-8"))
    report = []
    for role, needed in required.items():
        if not needed:
            continue
        tracks = [e for e in data.get("events", []) if e.get("type") == role]
        if not tracks:
            raise ValueError(f"required {role} has no actual source event")
        for track in tracks:
            aid = track.get("asset_id")
            if aid not in asset_map:
                raise ValueError(f"required {role} has no actual audio asset")
            tag = parser.tags.get(track["id"])
            if not tag:
                raise ValueError(f"required {role} HTML audio clip is missing: {track['id']}")
            if "muted" in tag or "data-hidden" in tag or float(tag.get("data-volume", 1)) <= 0:
                raise ValueError(f"required {role} HTML audio clip is muted/hidden: {track['id']}")
            if (project / tag.get("src", "")).resolve() != (
                project / asset_map[aid]["path"]
            ).resolve():
                raise ValueError(
                    f"required {role} HTML source differs from timeline: {track['id']}"
                )
            for attr, expected in (
                ("data-start", track["start"]),
                ("data-duration", track["end"] - track["start"]),
                ("data-media-start", track.get("source_start", 0)),
                ("data-volume", track.get("gain", 1)),
            ):
                default = 1 if attr == "data-volume" else 0
                if abs(float(tag.get(attr, default)) - expected) > 0.001:
                    raise ValueError(
                        f"required {role} HTML {attr} differs from timeline: {track['id']}"
                    )
            peak, _ = level(
                project / asset_map[aid]["path"],
                track.get("source_start", 0),
                track["end"] - track["start"],
                track.get("gain", 1),
            )
            if peak < -70:
                raise ValueError(
                    f"required {role} source is silent or effectively inaudible: {track['id']}"
                )
            report.append(
                {"role": role, "event": track["id"], "peak_dbfs": peak, "signal_present": True}
            )
    return report
