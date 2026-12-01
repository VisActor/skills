"""Native collage geometry: silhouette paper backing and fine woven SVG texture."""

from __future__ import annotations

import base64
import hashlib
import io
import math
from html import escape

from PIL import Image, ImageChops, ImageDraw, ImageFilter


def simplify(points, tolerance=4):
    """Keep scissor-cut straight segments instead of a smooth sticker stroke."""
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    distances = [
        abs(dy * (p[0] - a[0]) - dx * (p[1] - a[1])) / length if length else math.dist(p, a)
        for p in points
    ]
    index = max(range(len(points)), key=distances.__getitem__)
    if distances[index] <= tolerance:
        return [a, b]
    return simplify(points[: index + 1], tolerance)[:-1] + simplify(points[index:], tolerance)


def paper_shape(mask):
    """Trace the outside contour, retaining the valleys between heads/arms."""
    mask = mask.point(lambda p: 255 if p >= 128 else 0).filter(ImageFilter.MaxFilter(17))
    box = mask.getbbox()
    if box is None:
        raise ValueError("Collage image has no visible pixels")
    # Interior gaps stay paper, while the exterior still follows the actual silhouette.
    ImageDraw.floodfill(mask, (0, 0), 128)
    mask = mask.point(lambda p: 0 if p == 128 else 255)
    px = mask.load()
    edges = {}
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            if not px[x, y]:
                continue
            if not px[x, y - 1]:
                edges[(x, y)] = (x + 1, y)
            if not px[x + 1, y]:
                edges[(x + 1, y)] = (x + 1, y + 1)
            if not px[x, y + 1]:
                edges[(x + 1, y + 1)] = (x, y + 1)
            if not px[x - 1, y]:
                edges[(x, y + 1)] = (x, y)
    contours = []
    while edges:
        start = min(edges, key=lambda p: (p[1], p[0]))
        contour, current = [], start
        while current in edges:
            contour.append((current[0] * 2, current[1] * 2))
            current = edges.pop(current)
            if current == start:
                break
        if current == start:
            contours.append(contour)
    paths = []
    for contour in contours:
        if len(contour) < 4:
            continue
        outline = simplify(contour + [contour[0]], 5)
        paths.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in outline) + " Z")
    return " ".join(paths)


def cluster_svg(looks, images, width, height):
    """Embed unchanged source pixels over an alpha-derived polygon, not a photo card."""
    mask = Image.new("L", (width // 2, height // 2))
    raster = ""
    count = len(looks)
    slot_width = (width - 56) / count
    for index, look in enumerate(looks):
        uri = images[look["image"]]
        with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as im:
            im = im.convert("RGBA")
            scale = min(slot_width / im.width, (height - 62) / im.height)
            w, h = im.width * scale, im.height * scale
            stride = slot_width * 0.78
            x = width / 2 + (index - (count - 1) / 2) * stride - w / 2
            y = 25 + (height - 62 - h) / 2 + (5 if index else 0)
            alpha = im.getchannel("A").point(lambda p: 255 if p >= 24 else 0)
            alpha = alpha.resize(
                (max(1, round(w / 2)), max(1, round(h / 2))), Image.Resampling.LANCZOS
            )
            # Pixel arithmetic only determines the backing; original raster is untouched.
            layer = Image.new("L", mask.size)
            layer.paste(alpha, (round(x / 2), round(y / 2)))
            mask = ImageChops.lighter(mask, layer)
        raster += (
            f'<image href="{uri}" x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'preserveAspectRatio="xMidYMid meet" data-image-policy="raster" '
            f'data-source-id="{escape(look["image"], quote=True)}"><title>{escape(look["name"])}</title></image>'
        )
    path = paper_shape(mask)
    return (
        f'<svg class="paper-cut" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'data-image-policy="decorative" data-image-reason="独立原图之下的轮廓剪纸白边与偏移纸影">'
        f'<path class="paper-shadow" d="{path}" transform="translate(9 12)" fill="#152d42" opacity=".55"/>'
        f'<path class="paper-backing" d="{path}" fill="#f6f5ef" stroke="#f6f5ef" stroke-width="3" stroke-linejoin="miter"/>'
        + raster
        + "</svg>"
    )


def woven_texture(page_id):
    """Hairline warp with irregular phase/weight plus faint weft, no broad stripe bands."""
    token = hashlib.sha256(page_id.encode()).hexdigest()[:10]
    paths = ""
    for i in range(80):
        noise = int(hashlib.sha256(f"warp-{i}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        x = 0.75 + i * 1.2 + (noise - 0.5) * 0.35
        phase = (i * 2.39996) % (2 * math.pi)
        points = [
            (
                x
                + 0.58 * math.sin(y / 384 * math.tau * 3 + phase)
                + 0.20 * math.sin(y / 384 * math.tau * 19 + phase),
                y,
            )
            for y in range(0, 385, 4)
        ]
        d = "M" + " L".join(f"{px:.2f},{py}" for px, py in points)
        color, opacity = ("#34526f", 0.24 + noise * 0.22) if noise > 0.38 else ("#cbdde6", 0.28)
        paths += f'<path d="{d}" fill="none" stroke="{color}" opacity="{opacity:.2f}" stroke-width="{0.35 + noise * 0.35:.2f}"/>'
    for y in range(2, 384, 3):
        paths += f'<path d="M0 {y} H96" stroke="#d5e3e9" opacity=".12" stroke-width=".5" stroke-dasharray="1 2 3 1"/>'
    return (
        f'<svg class="woven-texture" viewBox="0 0 1080 1440" data-image-policy="decorative" '
        'data-image-reason="原生SVG细密起伏经线与低对比纬线构成织物纹理">'
        f'<defs><pattern id="weave-{token}" width="96" height="384" patternUnits="userSpaceOnUse">{paths}</pattern></defs>'
        f'<rect width="1080" height="1440" fill="url(#weave-{token})"/></svg>'
    )


def render_collage(page, images, background, *, header_space=0):
    looks = page["looks"]
    # Up to three paper clusters; each accepts a pair without shrinking six people into columns.
    groups = (
        [looks[:1], looks[1:2], looks[2:]]
        if len(looks) <= 3
        else [
            looks[:2],
            looks[2:4] if len(looks) > 4 else looks[2:3],
            looks[4:] if len(looks) > 4 else looks[3:],
        ]
    )
    groups = [g for g in groups if g]
    if len(groups) == 1:
        frames, labels, copies = [(360, 200, 620, 1080)], [(60, 260, 320)], [(60, 440, 250)]
    elif len(groups) == 2:
        frames = [(535, 175, 490, 1020), (70, 530, 450, 800)]
        labels, copies = [(60, 330, 380), (60, 440, 440)], [(60, 150, 415), (560, 1200, 435)]
    else:
        frames = [(520, 145, 500, 610), (60, 475, 455, 700), (565, 820, 455, 515)]
        labels = [(565, 113, 460), (65, 396, 420), (600, 760, 420)]
        copies = [(65, 150, 415), (65, 1180, 240), (330, 1180, 240)]
        if len(looks) > 4:
            frames[1] = (60, 475, 455, 610)
            copies[1:] = [(65, 1110, 240), (330, 1110, 240)]
    scale = (1315 - header_space) / (1330 - 113) if header_space else 1

    def shift(y):
        return header_space + (y - 113) * scale if header_space else y

    if header_space:
        frames = [(x, shift(y), w, round(h * scale)) for x, y, w, h in frames]
        labels = [(x, shift(y), w) for x, y, w in labels]
        copies = [(x, shift(y), w) for x, y, w in copies]
    out = woven_texture(page["id"]) if background == "stripe" else ""
    count = 0
    for i, (group, frame, label, copy) in enumerate(zip(groups, frames, labels, copies)):
        x, y, w, h = frame
        out += (
            f'<figure class="collage-cluster" data-look-count="{len(group)}" '
            f'style="left:{x}px;top:{y}px;width:{w}px;height:{h}px">'
            + cluster_svg(group, images, w, h)
            + "</figure>"
        )
        titles = page.get("cluster_titles", [])
        title = (
            titles[i]
            if i < len(titles)
            else (
                group[0]["name"] if len(group) == 1 else f"LOOKS {count + 1:02d} / {count + 2:02d}"
            )
        )
        lx, ly, lw = label
        if not header_space or i < len(titles):
            out += f'<h2 class="collage-label" style="left:{lx}px;top:{ly}px;width:{lw}px">{escape(title)}</h2>'
        cx, cy, cw = copy
        columns = " paired" if len(group) == 2 else ""
        bottom = shift(330 if len(groups) > 1 and i == 0 else 1330)
        dense = (
            " dense" if len(looks) > 4 and i > 0 else (" low" if len(groups) == 3 and i > 0 else "")
        )
        out += f'<div class="collage-copy{columns}{dense}" data-copy-bottom="{bottom}" style="left:{cx}px;top:{cy}px;width:{cw}px">'
        for look in group:
            count += 1
            out += (
                f"<section><h3><span>{count:02d}</span> {escape(look['name'])}</h3>"
                f"<p>{escape(look.get('text', ''))}</p>"
                + (f'<p class="detail">{escape(look["detail"])}</p>' if look.get("detail") else "")
                + "</section>"
            )
        out += "</div>"
    if len(groups) == 3:
        out += f'<div class="collage-stamp" style="top:{shift(330)}px" aria-hidden="true"><i></i><i></i><em>Good!</em></div>'
    if page.get("takeaway"):
        out += f'<p class="takeaway">{escape(page["takeaway"])}</p>'
    return out
