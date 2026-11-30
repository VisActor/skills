#!/usr/bin/env python3
"""Build one of the four current food templates from grounded local content."""

import argparse
import json
from pathlib import Path

STYLES = ("photo-recipe", "photo-collage", "illustrated-recipe", "cream-soft")
# Existing saved inputs resolve to current templates; no legacy renderer remains.
ALIASES = {
    "comic": "illustrated-recipe",
    "cream-line": "photo-recipe",
    "retro-diner": "photo-collage",
    "photo-grid": "photo-collage",
}


def normalize_style(value):
    return ALIASES.get(value, value)


def build(inp, out, style=None, *, new_post=False):
    data = json.loads(inp.read_text())
    if new_post and style is None and not data.get("style"):
        raise ValueError(
            "New food posts require an explicit style chosen from the content and assets: "
            + ", ".join(STYLES)
        )
    selected = normalize_style(style if style is not None else data.get("style", "photo-recipe"))
    if selected not in STYLES:
        raise ValueError("style must be " + ", ".join(STYLES))
    if selected == "cream-soft":
        from build_cream_soft import build as render

        return render(inp, out)
    from build_recipe import build as render

    return render(inp, out, selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--style", type=normalize_style, choices=STYLES)
    parser.add_argument(
        "--new-post",
        action="store_true",
        help="Require an explicit style for a new work; omitted style is only for legacy replays.",
    )
    args = parser.parse_args()
    result = build(args.input.resolve(), args.out.resolve(), args.style, new_post=args.new_post)
    print(
        json.dumps(
            {"pages": len(result["pages"]), "style": result["style"], "out": str(args.out)},
            ensure_ascii=False,
        )
    )
