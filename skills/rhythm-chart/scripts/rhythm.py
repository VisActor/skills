#!/usr/bin/env python3
"""CLI entrypoint for 节奏K线图 (Hype Canvas2D auto-director engine and local workbench)."""

import argparse
import csv
import subprocess
from pathlib import Path

from rhythm_env import bootstrap_runtime_path


def main():
    bootstrap_runtime_path()
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)

    server = commands.add_parser("serve", help="启动本地上传、生成和预览工作台")
    server.add_argument("--port", type=int, default=8494)

    video = commands.add_parser("video-build", help="从 Hype Video.json 还原离线 HTML")
    video.add_argument("json", type=Path)
    video.add_argument("output", type=Path)

    vdata = commands.add_parser("validate-data", help="校验 2 文件行情数据（CSV + 证据 JSON）并检查水文、剧透与盘后错位")
    vdata.add_argument("--csv", type=Path, required=True)
    vdata.add_argument("--evidence", type=Path)
    vdata.add_argument("--json", action="store_true")

    from hype.cli import add_moods_parser, add_utility_parsers
    from hype.cli import add_parser as add_hype_parser
    add_hype_parser(commands)
    add_moods_parser(commands)
    add_utility_parsers(commands)

    a = p.parse_args()
    try:
        if a.command == "hype":
            from hype.cli import run as run_hype
            run_hype(a)
        elif a.command == "moods":
            from hype.cli import run_moods
            run_moods(a)
        elif a.command == "features":
            from hype.cli import run_features
            run_features(a)
        elif a.command == "sounds":
            from hype.cli import run_sounds
            run_sounds(a)
        elif a.command == "serve":
            from rhythm_server import serve
            serve(a.port)
        elif a.command == "video-build":
            from rhythm_video import render_video_json
            render_video_json(a.json, a.output)
            print(a.output)
        elif a.command == "validate-data":
            from rhythm_validate import run_validate_data
            run_validate_data(a)
    except (OSError, ValueError, TypeError, KeyError, ImportError, csv.Error, subprocess.CalledProcessError) as exc:
        info = getattr(exc, "stderr", None)
        if isinstance(info, bytes):
            info = info.decode(errors="replace")
        p.exit(1, f"无法生成节奏 K 线图。{info or exc}\n")


if __name__ == "__main__":
    main()
