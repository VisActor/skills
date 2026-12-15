#!/usr/bin/env python3
# ruff: noqa: E402
"""Verify a real render and export playback plus editable sources without caches."""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
import html
from urllib.parse import quote

from audio_contract import audit_sources, level, requirements
from check_project import inspect
from make_preview import PAGE


def deliver(project, movie="film.mp4"):
    project = Path(project).resolve()
    video = (project / movie).resolve()
    if video.parent != project or video.suffix.lower() != ".mp4":
        raise ValueError("delivery MP4 must be directly inside its project directory")
    timeline = project / "timeline.json"
    data = json.loads(timeline.read_text(encoding="utf-8"))
    candidate = {
        **data,
        "status": "delivered",
        "output": {"mp4": video.name, "preview": "preview.html"},
    }
    candidate["audio_requirements"] = requirements(data)
    errors, warnings = inspect(candidate, project, delivery=True, local=True)
    if errors:
        raise ValueError("delivery inspection failed: " + "; ".join(errors))
    role_report = audit_sources(candidate, project)
    audio_log = "No audio required: explicit silent mode."
    final_peak = None
    if any(candidate["audio_requirements"].values()):
        final_peak, audio_log = level(video)
        if final_peak < -70:
            raise ValueError("MP4 contains an audio stream but no usable audible signal")
    title = str(candidate.get("title", "视频预览"))
    preview = project / "preview.html"
    if preview.exists() and 'name="video-storytelling-preview"' not in preview.read_text(
        encoding="utf-8"
    ):
        raise ValueError(
            "preview.html already exists and is not an owned generated preview; preserve or rename it"
        )
    # Commit only once output, local inputs and the playback destination pass.
    timeline.write_text(
        json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    page = PAGE.replace("__TITLE__", html.escape(title, quote=True)).replace(
        "__VIDEO__", quote(video.name, safe="")
    )
    page = page.replace(
        '<meta charset="utf-8">',
        '<meta charset="utf-8"><meta name="video-storytelling-preview" content="generated">',
    )
    preview.write_text(page, encoding="utf-8")
    report = {
        "ok": True,
        "mp4": video.name,
        "duration": data["duration"],
        "canvas": data["canvas"],
        "audio_required": data.get("audio_required", True),
        "sound_mode": data.get("sound_mode", "narrated"),
        "required_audio_roles": candidate["audio_requirements"],
        "verified_audio_sources": role_report,
        "final_peak_dbfs": final_peak,
        "warnings": warnings,
        "audio_review": "sources and output signal verified, not listened",
        "route": "HTML/CSS/seekable animation -> browser frames -> MP4",
    }
    # Preserve diagnostic levels without changing the user's chosen mix automatically.
    (project / "audio-levels.txt").write_text(audio_log, encoding="utf-8")
    (project / "delivery.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    archive = project.parent / (project.name + "-editable.zip")
    files = []
    for path in sorted(project.rglob("*")):
        rel = path.relative_to(project)
        if not path.is_file() or any(
            part.startswith(".") or part in {"node_modules", "__pycache__"} for part in rel.parts
        ):
            continue
        if path.is_symlink():
            raise ValueError(f"package inputs must be real project files, not symlinks: {rel}")
        files.append(path)
    temp = archive.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(path, project.name + "/" + path.relative_to(project).as_posix())
    with zipfile.ZipFile(temp) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("editable archive integrity check failed")
    temp.replace(archive)
    return {
        **report,
        "mp4": str(video),
        "preview": str(preview),
        "archive": str(archive),
        "files": len(files),
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    }
