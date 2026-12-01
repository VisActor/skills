"""Editable contour-following annotations derived from the displayed cutout geometry."""

from __future__ import annotations

import base64
import hashlib
import io
import math
from html import escape

from PIL import Image


def subject_geometry(uri, box):
    x, y, w, h = box
    with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as im:
        alpha = im.convert("RGBA").getchannel("A")
        scale = min(w / im.width, h / im.height)
        return alpha, x + (w - im.width * scale) / 2, y + (h - im.height * scale) / 2, scale


def contour_points(uri, box, side):
    """Sample the real outer silhouette; reserve a 30px margin for readable glyphs."""
    mask, x, y, scale = subject_geometry(uri, box)
    points = []
    start, end = round(mask.height * 0.10), round(mask.height * 0.91)
    for row in range(start, end, max(1, round(mask.height / 42))):
        bounds = (
            mask.crop((0, row, mask.width, row + 1))
            .point(lambda p: 255 if p >= 32 else 0)
            .getbbox()
        )
        if not bounds:
            continue
        edge = bounds[0] if side == "left" else bounds[2]
        px = x + edge * scale + (-31 if side == "left" else 31)
        points.append([px, y + row * scale])
    if len(points) < 4:
        raise ValueError("Contour text needs a visible, continuous subject outline")
    # A local envelope keeps the curve clear of sleeves/bags near the sampled row.
    envelope = []
    for i, (px, py) in enumerate(points):
        nearby = [p[0] for p in points[max(0, i - 4) : i + 5]]
        envelope.append([min(nearby) if side == "left" else max(nearby), py])
    envelope = [
        [
            sum(p[0] for p in envelope[max(0, i - 3) : i + 4])
            / len(envelope[max(0, i - 3) : i + 4]),
            point[1],
        ]
        for i, point in enumerate(envelope)
    ]
    # The text baseline must stay within the poster, even with a wide sleeve.
    if any(not 62 <= p[0] <= 1018 or not 260 <= p[1] <= 1280 for p in envelope):
        raise ValueError(
            "Contour text has insufficient edge clearance; use fewer looks or another placement"
        )
    return envelope


def path_data(points):
    # Catmull–Rom converted to cubic Béziers; the offset envelope is deliberately broad.
    out = f"M{points[0][0]:.2f} {points[0][1]:.2f}"
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(i + 2, len(points) - 1)]
        c1 = [p1[j] + (p2[j] - p0[j]) / 6 for j in (0, 1)]
        c2 = [p2[j] - (p3[j] - p1[j]) / 6 for j in (0, 1)]
        out += f" C{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p2[0]:.2f} {p2[1]:.2f}"
    return out


def render(page, images, layout):
    tracks = []
    for i, (look, box) in enumerate(zip(page["looks"], layout)):
        text = look.get("text", "")
        if not text:
            continue
        side = look.get("text_side", "left" if i == 0 else "right")
        points = contour_points(images[look["image"]], box, side)
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        size = min(21.5, (length - 50) / (len(text) + 1))
        if size < 19:
            raise ValueError(
                "Contour note is too long for the visible subject; shorten it or continue on another page"
            )
        token = hashlib.sha256(f"{page['id']}:{i}".encode()).hexdigest()[:12]
        # Turn each CJK glyph upright while the baseline follows the silhouette.
        rotations = " ".join("-90" for _ in text)
        tracks.append(
            f'<defs><path id="contour-{token}" d="{path_data(points)}"/></defs>'
            f'<text class="contour-copy" style="font-size:{size:.2f}px" data-source-id="{escape(look["image"], quote=True)}" data-path-length="{length:.2f}">'
            f'<textPath href="#contour-{token}" startOffset="6%"><tspan rotate="{rotations}">{escape(text)}</tspan></textPath></text>'
        )
    return (
        '<svg class="contour-annotations" viewBox="0 0 1080 1440" data-image-policy="decorative" '
        'data-image-reason="依实际人物alpha轮廓定位的原生可编辑环绕文字">'
        + "".join(tracks)
        + "</svg>"
    )
