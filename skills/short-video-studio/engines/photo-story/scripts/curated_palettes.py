"""Curated high-contrast editorial palettes for scrapbook / travel-journal HTML templates."""

from __future__ import annotations

import random
import re

PALETTE_KEYS = ("paper", "pink", "green", "highlight", "ink", "caption-bg")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

CURATED_PALETTES = [
    {
        "id": "matcha-blush",
        "name": "抹茶蜜桃",
        "mood": "经典手账、柔和复古",
        "colors": {
            "paper": "#F9EDE5",
            "pink": "#ECC9D1",
            "green": "#9AA77A",
            "highlight": "#EFF39B",
            "ink": "#24281E",
            "caption-bg": "#FFF6D9",
        },
    },
    {
        "id": "sea-salt-apricot",
        "name": "海盐杏橘",
        "mood": "晴日海岸、清爽通透",
        "colors": {
            "paper": "#F8F4EC",
            "pink": "#F1C7AE",
            "green": "#86B3C2",
            "highlight": "#F9EA9A",
            "ink": "#1D2730",
            "caption-bg": "#FFF8E4",
        },
    },
    {
        "id": "butter-sage",
        "name": "黄油鼠尾草",
        "mood": "奶油森系、治愈温柔",
        "colors": {
            "paper": "#FAF6EA",
            "pink": "#F3E0A8",
            "green": "#8BA88E",
            "highlight": "#E7F29E",
            "ink": "#212922",
            "caption-bg": "#FFFBE8",
        },
    },
    {
        "id": "taro-mint",
        "name": "香芋薄荷",
        "mood": "轻盈多巴胺、甜酷日常",
        "colors": {
            "paper": "#F6F2FA",
            "pink": "#D5C4E8",
            "green": "#9AD0BE",
            "highlight": "#F7F19E",
            "ink": "#231F2E",
            "caption-bg": "#FFF9E6",
        },
    },
    {
        "id": "terracotta-linen",
        "name": "陶土亚麻",
        "mood": "暖秋复古、大地质感",
        "colors": {
            "paper": "#F8F1E7",
            "pink": "#E4AE96",
            "green": "#C8B698",
            "highlight": "#F5E599",
            "ink": "#2B211B",
            "caption-bg": "#FFF6E3",
        },
    },
    {
        "id": "sky-lemon",
        "name": "晴空柠檬",
        "mood": "盛夏汽水、明快活力",
        "colors": {
            "paper": "#F5F8FA",
            "pink": "#B6D5EB",
            "green": "#F2DF95",
            "highlight": "#FFF29C",
            "ink": "#1B2632",
            "caption-bg": "#FFFBE6",
        },
    },
    {
        "id": "berry-cream",
        "name": "树莓奶霜",
        "mood": "法式胶片、温柔甜美",
        "colors": {
            "paper": "#FAF1F0",
            "pink": "#E7B2BC",
            "green": "#B6C7A3",
            "highlight": "#F8EE9E",
            "ink": "#2A1F24",
            "caption-bg": "#FFF6E5",
        },
    },
    {
        "id": "olive-sand",
        "name": "橄榄沙丘",
        "mood": "胶片旷野、松弛自然",
        "colors": {
            "paper": "#F7F4EB",
            "pink": "#DEC9A4",
            "green": "#919E76",
            "highlight": "#ECEF98",
            "ink": "#23261D",
            "caption-bg": "#FFF8E1",
        },
    },
    {
        "id": "denim-oat",
        "name": "丹宁燕麦",
        "mood": "城市漫游、通勤极简",
        "colors": {
            "paper": "#F5F4F0",
            "pink": "#A9BFD6",
            "green": "#DECBB3",
            "highlight": "#F6EC9B",
            "ink": "#1E252E",
            "caption-bg": "#FFF9E8",
        },
    },
    {
        "id": "coral-pistachio",
        "name": "珊瑚开心果",
        "mood": "假日明信片、元气明亮",
        "colors": {
            "paper": "#FBF3EC",
            "pink": "#F2B9A8",
            "green": "#A8C99E",
            "highlight": "#F7F096",
            "ink": "#26211E",
            "caption-bg": "#FFF7DF",
        },
    },
]

PALETTE_BY_ID = {p["id"]: p for p in CURATED_PALETTES}


def resolve_palette(visual: dict | None) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve global.visual palette: supports omitted/'random'/'auto', named preset, or explicit 6-hex dict."""
    visual = visual or {}
    raw = visual.get("palette")
    preset = visual.get("palettePreset")
    seed = visual.get("paletteSeed")

    if isinstance(raw, dict) and raw:
        for k, v in raw.items():
            if k not in PALETTE_KEYS or not isinstance(v, str) or not HEX_RE.fullmatch(v):
                raise ValueError(
                    f"unsupported theme color {k}: use a documented role and six-digit hex"
                )
        base = dict(CURATED_PALETTES[0]["colors"])
        base.update(raw)
        return base, {"id": "custom", "name": "自定义配色", "mode": "custom"}

    if isinstance(raw, str) and raw not in ("", "random", "auto"):
        preset = raw

    if preset and preset not in ("random", "auto"):
        if preset not in PALETTE_BY_ID:
            valid = ", ".join(PALETTE_BY_ID.keys())
            raise ValueError(
                f"unknown palettePreset {preset!r}; choose random/auto or one of: {valid}"
            )
        picked = PALETTE_BY_ID[preset]
        return dict(picked["colors"]), {
            "id": picked["id"],
            "name": picked["name"],
            "mode": "preset",
        }

    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    picked = rng.choice(CURATED_PALETTES)
    return dict(picked["colors"]), {"id": picked["id"], "name": picked["name"], "mode": "random"}
