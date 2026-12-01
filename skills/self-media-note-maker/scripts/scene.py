#!/usr/bin/env python3
"""Locate a bundled scene; the author, not this tool, selects the scene."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def locate(scene, root=ROOT):
    catalog = json.loads((root / "references/scenes.json").read_text(encoding="utf-8"))
    for key, item in catalog["available"].items():
        if scene in {key, item["name"], item["source_skill"]}:
            folder = root / "references/modules" / key
            guide = folder / "GUIDE.md"
            if not guide.is_file():
                raise ValueError("本包缺少场景指南：" + item["name"])
            return {**item, "scene": key, "instructions": str(guide), "cwd": str(folder)}
    raise ValueError("请选择outfit、travel、food或emotion场景")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("scene", nargs="?")
    choice.add_argument("--list", action="store_true")
    args = parser.parse_args()
    try:
        result = (
            json.loads((ROOT / "references/scenes.json").read_text(encoding="utf-8"))
            if args.list
            else locate(args.scene)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except ValueError as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
