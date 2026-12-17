#!/usr/bin/env python3
"""Make an offline playback page beside an existing MP4; does not render video."""

from __future__ import annotations

import argparse
import html
from pathlib import Path
from urllib.parse import quote

PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#171916;color:#f9f6ed;font-family:system-ui,sans-serif}
main{max-width:960px;margin:auto;padding:24px 16px}h1{font-size:24px;margin:0 0 18px}
video{display:block;max-width:100%;width:auto;max-height:78vh;margin:auto;background:#080908;border-radius:8px}
nav{display:flex;gap:12px;justify-content:center;margin:20px 0}a{color:#e8e8b1;padding:10px;border:1px solid #6f7469;border-radius:8px;text-decoration:none}
p{color:#bec3b6;text-align:center;font-size:14px;line-height:1.6}
</style><main><h1>__TITLE__</h1>
<video controls playsinline preload="metadata" aria-label="__TITLE__"><source src="__VIDEO__" type="video/mp4">当前环境无法内嵌播放，请打开视频文件。</video>
<nav><a href="__VIDEO__" download>下载 MP4</a><a href="__VIDEO__">打开视频</a></nav>
<p>播放页与 MP4 请保存在同一文件夹。此页面用于观看，不是动画编辑器。</p>
</main></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--title", default="视频预览")
    args = parser.parse_args()
    video, output = args.video.resolve(), args.output.resolve()
    if video.suffix.lower() != ".mp4" or not video.is_file() or video.stat().st_size == 0:
        parser.error("video must be an existing, nonempty MP4")
    if output.suffix.lower() != ".html" or output.parent != video.parent:
        parser.error("output must be an HTML file beside the MP4")
    if output.exists():
        parser.error("output already exists; choose another filename")
    text = PAGE.replace("__TITLE__", html.escape(args.title, quote=True)).replace(
        "__VIDEO__", quote(video.name, safe="")
    )
    output.write_text(text, encoding="utf-8")
    print(str(output))


if __name__ == "__main__":
    main()
