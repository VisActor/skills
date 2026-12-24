#!/usr/bin/env python3
"""Initialize, check, preview and render a local HyperFrames HTML project."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SEED = Path(__file__).resolve().parents[1] / "templates/html-project"


def run(command, cwd=None):
    return subprocess.run(command, cwd=cwd, check=True)


def doctor():
    found = {name: shutil.which(name) for name in ("node", "npm", "ffmpeg", "ffprobe")}
    major = None
    if found["node"]:
        proc = subprocess.run(
            [found["node"], "--version"], capture_output=True, text=True, timeout=15
        )
        match = re.match(r"v(\d+)", proc.stdout.strip())
        major = int(match.group(1)) if match else None
    result = {
        "ok": all(found.values()) and major is not None and major >= 22,
        "commands": found,
        "node_major": major,
        "browser": "checked by HyperFrames after install; use browser ensure if absent",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


def install(project):
    npm = shutil.which("npm")
    if not npm:
        raise ValueError("npm is unavailable; load an existing Node.js 22+ toolchain first")
    operation = "ci" if (project / "package-lock.json").is_file() else "install"
    run([npm, operation, "--no-audit", "--no-fund"], cwd=project)
    gsap = project / "node_modules/gsap/dist/gsap.min.js"
    if not gsap.is_file():
        raise ValueError("installed GSAP runtime is missing")
    (project / "lib").mkdir(exist_ok=True)
    shutil.copyfile(gsap, project / "lib/gsap.min.js")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "doctor",
            "init",
            "build",
            "install",
            "check",
            "snapshot",
            "preview",
            "render",
            "deliver",
        ),
    )
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--install", action="store_true", dest="install_dependencies")
    parser.add_argument("--quality", choices=("draft", "looks", "delivery"), default="delivery")
    parser.add_argument("--output", default="film.mp4")
    parser.add_argument("--at", default="0.5,2,5")
    parser.add_argument("--review", action="store_true")
    args = parser.parse_args()
    if args.command == "doctor":
        return doctor()
    if args.project is None:
        parser.error("project directory is required")
    project = args.project.resolve()
    try:
        if args.command == "build":
            from build_travel_html import build

            if args.config is None:
                raise ValueError("build requires --config /path/to/recipe.json")
            result = build(args.config, project)
            if args.install_dependencies:
                install(project)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.command == "init":
            if project.exists():
                raise ValueError(
                    "project already exists; choose a new directory to preserve its HTML"
                )
            shutil.copytree(SEED, project)
            (project / "assets").mkdir()
            if args.install_dependencies:
                install(project)
            print(
                json.dumps(
                    {
                        "project": str(project),
                        "next": "write this video's HTML, assets, audio and timing; starter is not a finished film",
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if not (project / "index.html").is_file() or not (project / "package.json").is_file():
            raise ValueError("project must contain index.html and package.json")
        if args.command == "install":
            install(project)
            return 0
        if args.command == "deliver":
            from deliver_project import deliver

            print(json.dumps(deliver(project, args.output), ensure_ascii=False))
            return 0
        node = shutil.which("node")
        manifest = project / "node_modules/hyperframes/package.json"
        binary = project / "node_modules/hyperframes/dist/cli.js"
        if manifest.is_file():
            package = json.loads(manifest.read_text(encoding="utf-8"))
            entry = package.get("bin", {})
            if isinstance(entry, dict):
                entry = entry.get("hyperframes")
            if isinstance(entry, str):
                binary = manifest.parent / entry
        if not node or not binary.is_file() or not (project / "lib/gsap.min.js").is_file():
            raise ValueError(
                "local rendering dependencies are missing; run html_pipeline.py install PROJECT"
            )
        command = [node, str(binary)]
        if args.command == "check":
            run(command + ["check", str(project), "--json"], cwd=project)
        elif args.command == "snapshot":
            flags = ["--review"] if args.review else ["--at", args.at]
            run(command + ["snapshot", str(project)] + flags, cwd=project)
        elif args.command == "preview":
            run(command + ["preview", str(project), "--background"], cwd=project)
        elif args.command == "render":
            output = (project / args.output).resolve()
            if output.parent != project or output.suffix.lower() != ".mp4" or output.exists():
                raise ValueError(
                    "choose a new MP4 filename directly in the project; existing files are preserved"
                )
            output.parent.mkdir(parents=True, exist_ok=True)
            run(command + ["check", str(project), "--json"], cwd=project)
            run(
                command
                + ["render", str(project), "--quality", args.quality, "--output", str(output)],
                cwd=project,
            )
            if not output.is_file() or output.stat().st_size == 0:
                raise ValueError("renderer returned without a usable output file")
            if (project / "timeline.json").is_file():
                from deliver_project import deliver

                print(json.dumps(deliver(project, args.output), ensure_ascii=False))
            else:
                print(
                    json.dumps(
                        {
                            "mp4": str(output),
                            "route": "HTML/browser frame rendering",
                            "note": "no timeline.json: output has not passed delivery inspection",
                        },
                        ensure_ascii=False,
                    )
                )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        subprocess.SubprocessError,
    ) as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": str(exc),
                    "route": "HTML; no automatic video-model fallback",
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
