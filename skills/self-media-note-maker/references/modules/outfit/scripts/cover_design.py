"""Choose and freeze coordinated cover colors for a portable outfit project."""

from __future__ import annotations

import copy
import random
import secrets

# Quiet paper fields, a strong title, and one restrained accent. Photographs
# already contribute their own colors; the page need not add a second rainbow.
PALETTES = {
    "ivory": {"paper": "#F2EFE7", "ink": "#273C49", "accent": "#536C76"},
    "oat": {"paper": "#E9DFD0", "ink": "#3B3029", "accent": "#795840"},
    "sage": {"paper": "#E5E9DD", "ink": "#303C32", "accent": "#5A6A4E"},
    "mist": {"paper": "#DFE7EA", "ink": "#2D3B47", "accent": "#506674"},
    "blush": {"paper": "#EAE1DE", "ink": "#443338", "accent": "#775253"},
    "charcoal": {"paper": "#343A3D", "ink": "#F5F0E5", "accent": "#D8C5A7"},
}
PALETTE_NAMES = {
    "ivory": "纸白墨蓝",
    "oat": "燕麦可可",
    "sage": "鼠尾草灰",
    "mist": "雾蓝泥灰",
    "blush": "藕灰酒红",
    "charcoal": "炭灰奶油",
}
STYLE_POOLS = {"style_one": tuple(PALETTES), "style_two": ("ivory", "oat", "sage", "mist", "blush")}
# Old saved projects retain their explicit cover colors. An old name without
# saved colors now resolves to the closest maintained palette.
ALIASES = {
    "mint": "sage",
    "butter": "oat",
    "rose": "blush",
    "sky": "mist",
    "forest": "charcoal",
    "cobalt": "charcoal",
}


def luminance(color):
    values = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_colors(colors):
    result = dict(colors)
    fallback = max(("#17201E", "#FFFFFF"), key=lambda ink: contrast(result["paper"], ink))
    if contrast(result["paper"], result["ink"]) < 7:
        result["ink"] = fallback
    if contrast(result["paper"], result["accent"]) < 4.5:
        result["accent"] = result["ink"]
    return result


def mix(a, b, amount):
    """Mix related paper tints; never sample decoration colors independently."""
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - amount) + int(b[i : i + 2], 16) * amount):02X}"
        for i in (1, 3, 5)
    )


def decoration_colors(colors):
    """Generate a matching paper family, including text on each letter tile."""
    paper, ink, accent = (colors[key] for key in ("paper", "ink", "accent"))
    light_paper = paper if luminance(paper) > 0.45 else mix("#F2EFE7", paper, 0.12)
    strong_tile = mix(accent, "#222526", 0.24) if luminance(paper) > 0.45 else accent
    tiles = (
        mix(light_paper, accent, 0.19),
        mix(light_paper, "#FFFDF6", 0.6),
        strong_tile,
        mix(light_paper, accent, 0.34),
    )
    result = {}
    for index, tile in enumerate(tiles, 1):
        result[f"tile-{index}"] = tile
        result[f"tile-ink-{index}"] = max(
            (ink, "#222526", "#FFFDF6"), key=lambda c: contrast(tile, c)
        )
    for index, amount in enumerate((0.22, 0.34, 0.16, 0.28), 1):
        result[f"backing-{index}"] = mix(light_paper, accent, amount)
    result.update(
        {
            "leaf-edge": mix(light_paper, accent, 0.12),
            "leaf-middle": mix(light_paper, "#FFFDF6", 0.25),
            "paper-rule": mix(paper, ink, 0.16),
            "paper-margin": mix(paper, accent, 0.38),
        }
    )
    return result


def resolve(design, fallback, *, randomize=False):
    """Persist the chosen pair; rebuilding the saved post never rolls again."""
    selected = design.get("cover_palette")
    selected = ALIASES.get(selected, selected)
    if selected not in (None, "random", *PALETTES):
        raise ValueError("design.cover_palette must be random or a supported palette name")
    seed = design.get("cover_seed")
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 4294967295):
        raise ValueError("design.cover_seed must be a uint32")
    explicit = design.get("cover", {})
    if not isinstance(explicit, dict) or set(explicit) - {"paper", "ink", "accent"}:
        raise ValueError("design.cover supports paper, ink and accent")
    if (selected == "random" and not explicit) or (randomize and selected is None and not explicit):
        names = STYLE_POOLS.get(design.get("style"), STYLE_POOLS["style_one"])
        selected = random.Random(seed).choice(names) if seed is not None else secrets.choice(names)
    colors = copy.deepcopy(PALETTES[selected] if selected in PALETTES else fallback)
    colors.update(explicit)
    from build import color

    for value in colors.values():
        color(value)
    colors = readable_colors(colors)
    design["cover"] = colors
    if selected is not None:
        design["cover_palette"] = selected
    return colors
