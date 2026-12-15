#!/usr/bin/env python3
"""Topic-neutral field helpers shared by the list/ranking templates.

The ranking engine renders presentation forms (countdown, tier list, red/black
list, equal-budget PK). Copy that belongs to a specific topic must come from the
spec, so every label here has a neutral default and every topic-flavoured field
has a neutral alias:

- numeric value: ``value`` (alias ``kcal``)
- value unit: ``unit`` / ``unitLabel`` (alias ``kcal`` text)
- short meta line: ``meta`` (alias ``kcal`` + ``gi``)
- equivalence pill: ``equivalent`` (alias ``riceEq``)
- description: ``desc`` (alias ``benefit``)
- image: required for concrete objects (local path or http/https URL); missing images raise ValueError unless allowTextCards=True is explicitly enabled for purely abstract concepts.
"""

from __future__ import annotations

import hashlib
import html
import io
import re
import urllib.request
from pathlib import Path

CARD_PALETTE = [
    "#1f2937",
    "#7c2d12",
    "#1e3a8a",
    "#14532d",
    "#581c87",
    "#7f1d1d",
    "#134e4a",
    "#3f3f46",
]
_IMG_UA = "VisActorShortVideoStudio/2.4"


def item_value(it: dict, default: float = 0.0) -> float:
    for key in ("value", "kcal", "score"):
        v = it.get(key)
        if isinstance(v, (int, float)):
            return float(v)
    return default


def fmt_value(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def item_meta(it: dict) -> str:
    if it.get("meta"):
        return str(it["meta"])
    parts = [str(it[k]) for k in ("kcal", "gi") if it.get(k) not in (None, "")]
    return " · ".join(parts)


def item_equivalent(it: dict) -> str:
    return str(it.get("equivalent") or it.get("riceEq") or "")


def item_desc(it: dict) -> str:
    return str(it.get("desc") or it.get("benefit") or "")


def labels(spec: dict, defaults: dict) -> dict:
    """Merge spec['labels'] (and legacy top-level keys) over neutral defaults."""
    merged = dict(defaults)
    for key in defaults:
        if spec.get(key) not in (None, ""):
            merged[key] = spec[key]
    for key, val in (spec.get("labels") or {}).items():
        if val not in (None, ""):
            merged[key] = val
    return merged


def text_card(
    project_dir: Path,
    name: str,
    idx: int,
    color: str | None = None,
    w: int = 600,
    h: int = 600,
    sub: str = "",
) -> str:
    """Write a typographic SVG card for items without photos and return its project-relative path."""
    seed = int(hashlib.md5(name.encode("utf-8")).hexdigest()[:6], 16)
    bg = color or CARD_PALETTE[(seed + idx) % len(CARD_PALETTE)]
    raw = str(name or "?").strip()
    if len(raw) > 6:
        mid = (len(raw) + 1) // 2
        lines = [raw[:mid], raw[mid:]]
    else:
        lines = [raw]
    max_len = max(1, max(len(ln) for ln in lines))
    font = max(42, min(132, int(w * 0.72 / max_len)))
    if len(lines) == 1:
        text_svg = f'<text x="50%" y="{int(h * 0.54)}" text-anchor="middle" font-size="{font}" fill="#ffffff" font-family="PingFang SC, Noto Sans CJK SC, Noto Sans SC, sans-serif" font-weight="900">{html.escape(lines[0])}</text>'
    else:
        y1 = int(h * 0.48)
        y2 = int(h * 0.48 + font * 1.24)
        text_svg = (
            f'<text x="50%" y="{y1}" text-anchor="middle" font-size="{font}" fill="#ffffff" font-family="PingFang SC, Noto Sans CJK SC, Noto Sans SC, sans-serif" font-weight="900">{html.escape(lines[0])}</text>'
            f'<text x="50%" y="{y2}" text-anchor="middle" font-size="{font}" fill="#ffffff" font-family="PingFang SC, Noto Sans CJK SC, Noto Sans SC, sans-serif" font-weight="900">{html.escape(lines[1])}</text>'
        )
    sub_svg = ""
    if sub:
        sub_svg = f'<text x="50%" y="{int(h * 0.74)}" text-anchor="middle" font-size="{max(24, int(font * 0.34))}" fill="rgba(255,255,255,0.78)" font-family="PingFang SC, Noto Sans CJK SC, Noto Sans SC, sans-serif" font-weight="700">{html.escape(sub)}</text>'
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{bg}"/>
      <stop offset="1" stop-color="#0b0b0f"/>
    </linearGradient>
    <pattern id="p" width="28" height="28" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.6" fill="rgba(255,255,255,0.10)"/></pattern>
  </defs>
  <rect width="{w}" height="{h}" fill="url(#g)"/>
  <rect width="{w}" height="{h}" fill="url(#p)"/>
  {text_svg}
  {sub_svg}
</svg>"""
    dest = project_dir / "assets" / f"card-{idx:02d}-{seed:06x}.svg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(svg, encoding="utf-8")
    return f"assets/{dest.name}"


def _download_remote_image(url: str, project_dir: Path, idx: int) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _IMG_UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
    if len(data) < 512:
        raise ValueError(f"remote image too small ({len(data)} bytes): {url}")
    ext = ".jpg"
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        im.verify()
        fmt = (im.format or "JPEG").upper()
        ext = ".png" if fmt == "PNG" else (".webp" if fmt == "WEBP" else ".jpg")
    except Exception as exc:
        raise ValueError(f"downloaded remote asset is not a valid image ({url}): {exc}") from exc
    h = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
    dest = project_dir / "assets" / f"remote-{idx:02d}-{h}{ext}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return f"assets/{dest.name}"


def resolve_image(
    copy_asset_fn,
    spec_dir: Path,
    project_dir: Path,
    it: dict,
    idx: int,
    key: str = "image",
    label_key: str = "name",
    w: int = 600,
    h: int = 600,
    allow_text_cards: bool = False,
) -> str:
    raw = str(it.get(key) or "").strip()
    label = str(it.get(label_key) or f"item-{idx + 1}")
    if raw:
        if raw.startswith(("http://", "https://")):
            return _download_remote_image(raw, project_dir, idx)
        src = Path(raw) if Path(raw).is_absolute() else spec_dir / raw
        if src.is_file() and src.stat().st_size > 0:
            return copy_asset_fn(spec_dir, raw, project_dir)
        raise ValueError(
            f"Image file not found for #{idx + 1} ({label!r}): {raw!r} (resolved: {src}). "
            "Provide an existing local image or valid http(s) image URL."
        )
    if allow_text_cards or bool(it.get("allowTextCard")):
        return text_card(
            project_dir,
            label,
            idx,
            it.get("cardColor") or it.get("color"),
            w,
            h,
            str(it.get("cardSub") or ""),
        )
    raise ValueError(
        f"Missing real image for #{idx + 1} ({label!r}, field {key!r}): silent text-card placeholders are disabled by default. "
        "Collect a real photo via user upload -> web search -> unified AI image generation and set 'image' (local path or http(s) URL), "
        "or explicitly set '\"allowTextCards\": true' ONLY for purely abstract non-visual concepts."
    )


def spoken_subtitle(spec: dict, spoken: str, explicit_sub: str | None = None) -> str:
    """Keep on-screen subtitles verbatim with spoken narration by default.

    Set ``syncSubtitlesWithSpoken: false`` in spec only when intentionally displaying
    summarized captions that differ from voiceover.
    """
    spoken_clean = re.sub(r"\s+", " ", str(spoken or "").replace("\n", "")).strip()
    sub_clean = re.sub(r"\s+", " ", str(explicit_sub or "").replace("\n", "")).strip()
    if spec.get("syncSubtitlesWithSpoken", True):
        return spoken_clean or sub_clean
    return sub_clean or spoken_clean


def _split_subtitle_beats(text: str, max_chars: int = 20) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "").replace("\n", "")).strip()
    if not clean:
        return []
    limit = max(10, int(max_chars))
    if len(clean) <= limit:
        return [clean]

    def _split_keep(segment: str, pattern: str) -> list[str]:
        parts = re.split(pattern, segment)
        out: list[str] = []
        i = 0
        while i < len(parts):
            piece = (parts[i] + (parts[i + 1] if i + 1 < len(parts) else "")).strip()
            if piece:
                out.append(piece)
            i += 2
        return out or [segment]

    clauses: list[str] = []
    for sent in _split_keep(clean, r"([。！？!?；;]+)"):
        if len(sent) <= limit:
            clauses.append(sent)
        else:
            for sub in _split_keep(sent, r"([，,、：:]+|——|……|…)"):
                if len(sub) <= limit + 3:
                    clauses.append(sub)
                else:
                    for pos in range(0, len(sub), limit):
                        piece = sub[pos : pos + limit].strip()
                        if piece:
                            clauses.append(piece)

    merged: list[str] = []
    for clause in clauses:
        if not merged:
            merged.append(clause)
        elif len(merged[-1]) + len(clause) <= limit:
            merged[-1] = merged[-1] + clause
        else:
            merged.append(clause)

    if len(merged) >= 2 and len(merged[-1]) <= 4 and len(merged[-2]) + len(merged[-1]) <= limit + 4:
        merged[-2] = merged[-2] + merged[-1]
        merged.pop()
    return merged


def build_subtitle_cues(
    segments: list[tuple[str, float, float, float]], max_chars: int = 20
) -> list[dict]:
    """Build timed verbatim subtitle cues ``[{start, end, text}]`` from ``(text, voice_start, voice_end, hold_until)``."""
    cues: list[dict] = []
    for seg_idx, (text, v_start, v_end, hold_until) in enumerate(segments):
        beats = _split_subtitle_beats(text, max_chars=max_chars)
        if not beats:
            continue
        display_start = 0.0 if seg_idx == 0 else float(v_start)
        voice_span = max(0.25, float(v_end) - float(v_start))
        weights = [max(1, len(re.sub(r"[，。！？!?；;、：:\s]+", "", b))) for b in beats]
        total_w = sum(weights)
        cursor = float(v_start)
        for b_idx, (beat, w) in enumerate(zip(beats, weights)):
            c_start = display_start if b_idx == 0 else cursor
            if b_idx == len(beats) - 1:
                c_end = max(c_start + 0.15, float(hold_until))
            else:
                c_end = cursor + voice_span * (w / total_w)
            cues.append({"start": round(c_start, 3), "end": round(c_end, 3), "text": beat})
            cursor = c_end
    return cues
