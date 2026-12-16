"""Read soundtrack duration, validate clip ranges, and normalize volume envelopes."""

import json
import subprocess

from rhythm_env import find_ffprobe
from story import finite, require


def media_duration(audio):
    result = json.loads(subprocess.check_output(
        [find_ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration:format=duration",
         "-of", "json", str(audio)], text=True))
    streams = result.get("streams", [])
    require(streams, "音乐文件缺少音轨。")
    value = streams[0].get("duration")
    seconds = float(value if value not in (None, "N/A") else result.get("format", {}).get("duration", "nan"))
    require(finite(seconds) and seconds > 0, "无法读取音乐时长。")
    return seconds


def valid_clip(clip, source_duration):
    start, length = clip["start"], clip["duration"]
    return (finite(start) and finite(length) and start >= 0 and length >= 2
            and start + length <= source_duration + 0.001)


def volume_envelope(value, duration, *, tail_fade=None):
    """Validate clip-relative time and linear gain for each volume node."""
    if value == "auto":
        if isinstance(tail_fade, dict) and duration > 0:
            start = max(0., min(duration, float(tail_fade.get("from", 0.))))
            end = max(0., min(duration, float(tail_fade.get("to", duration))))
            if end - start >= 0.4 and end > 0.5:
                points = [[0., 1.]]
                if start > 1e-4:
                    points.append([round(start / duration, 9), 1.])
                if end < duration - 0.05:
                    points.append([round(end / duration, 9), 0.])
                points.append([1., 0.])
                return points
        return [[0., 1.], [1. - min(2.5, duration * 0.35) / duration, 1.], [1., 0.]]
    require(isinstance(value, list), "音量曲线需要节点列表。")
    if not value:
        return []
    require(2 <= len(value) <= 16 and all(isinstance(point, list) and len(point) == 2
            and all(type(number) in (int, float) and 0 <= number <= 1 for number in point) for point in value),
            "音量曲线需要 2–16 个有效节点，时间和音量均在 0–100% 之间。")
    require(value[0][0] == 0 and value[-1][0] == 1 and all(b[0] - a[0] >= 1e-6 for a, b in zip(value, value[1:])),
            "音量节点须覆盖选段两端，时间须严格递增。")
    return value
