"""Publish the standalone note preview after a successful render."""

import base64
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

TEMPLATE = Path(__file__).resolve().parents[1] / "assets/note-preview.html"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_caption(file):
    draft = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(draft, dict) or any(
        not isinstance(draft.get(key), str) or not draft[key].strip() for key in ("title", "body")
    ):
        raise ValueError("发布定稿需要标题和正文")
    return draft


def render_preview(data):
    """Build an offline device preview; resizing the iframe preserves note state."""

    def safe_json(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    template = TEMPLATE.read_text(encoding="utf-8")
    inner = TEMPLATE.with_name("note-content.html").read_text(encoding="utf-8")
    # Replace template tokens in one pass so user text cannot introduce a replacement token.
    parts = {"__NOTE_DATA__": safe_json(data), "__NOTE_DOCUMENT__": safe_json(inner)}
    return re.sub(r"__NOTE_DATA__|__NOTE_DOCUMENT__", lambda match: parts[match[0]], template)


def write_preview(file, scene, caption, images):
    title = caption.get("title", "")
    body = caption.get("body", "")
    tags = caption.get("hashtags", caption.get("tags", []))
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError("图文预览需要文本格式的标题和正文")
    if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError("话题应为字符串数组")
    data = {
        "label": scene,
        "title": title,
        "body": body,
        "tags": [tag for raw in tags if (tag := raw.strip().lstrip("#").strip())],
        "images": images,
    }
    file.write_text(render_preview(data), encoding="utf-8")


def publish(workdir, html_file, images, *, scene=None, caption=None):
    workdir = Path(workdir)
    target = workdir / "成品"
    if not images:
        raise ValueError("请先导出至少一页 PNG")
    if target.exists() and (
        not target.is_dir()
        or any(
            not p.is_file() or not re.fullmatch(r"图文\.html|\d+\.png", p.name)
            for p in target.iterdir()
        )
    ):
        raise ValueError(f"成品目录包含其他文件，请使用新的制作目录：{target}")
    with TemporaryDirectory(dir=workdir) as tmp:
        stage = Path(tmp) / "next"
        stage.mkdir()
        embedded = []
        for i, src in enumerate(images, 1):
            raw = src.read_bytes()
            if not raw.startswith(PNG_SIGNATURE):
                raise ValueError(f"第 {i} 页缺少导出的 PNG")
            if scene:
                embedded.append(base64.b64encode(raw).decode("ascii"))
            else:
                (stage / f"{i:02}.png").write_bytes(raw)
        if scene:
            write_preview(stage / "图文.html", scene, caption or {}, embedded)
        else:
            shutil.copyfile(html_file, stage / "图文.html")
        backup = Path(tmp) / "previous"
        if target.exists():
            os.replace(target, backup)
        try:
            os.replace(stage, target)
        except OSError:
            if backup.exists():
                os.replace(backup, target)
            raise
    return target
