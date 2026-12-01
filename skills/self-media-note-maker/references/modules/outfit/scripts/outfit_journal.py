"""Cut-paper scrapbook layouts for the ten outfit page functions."""

import base64
import io
from html import escape

from PIL import Image, ImageDraw


def scrapbook_title(title):
    return "".join(f"<span>{escape(char)}</span>" for char in title)


def product_sticker(uri):
    """Extract a flat-lay garment against a uniform studio backdrop."""
    from PIL import ImageChops, ImageOps, ImageStat

    with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as original:
        subject = original.convert("RGBA")
    rgb = subject.convert("RGB")
    w, h = rgb.size
    edges = [rgb.getpixel((x, y)) for x in range(0, w, max(1, w // 48)) for y in (0, h - 1)]
    edges += [rgb.getpixel((x, y)) for y in range(0, h, max(1, h // 48)) for x in (0, w - 1)]
    bg = tuple(sorted(pixel[c] for pixel in edges)[len(edges) // 2] for c in range(3))
    if sum(max(abs(a - b) for a, b in zip(pixel, bg)) <= 8 for pixel in edges) < 0.96 * len(edges):
        return None
    bands = ImageChops.difference(rgb, Image.new("RGB", rgb.size, bg)).split()
    delta = ImageChops.lighter(bands[0], ImageChops.lighter(bands[1], bands[2]))
    # Flood only the exterior; a pale area enclosed by the garment keeps its pixels.
    border = ImageOps.expand(delta.point(lambda d: 0 if d <= 15 else 255), border=1)
    ImageDraw.floodfill(border, (0, 0), 128)
    alpha = border.crop((1, 1, w + 1, h + 1)).point(lambda d: 0 if d == 128 else 255)
    alpha = ImageChops.darker(alpha, subject.getchannel("A"))
    box = alpha.getbbox()
    if not box or not 0.07 < ImageStat.Stat(alpha).mean[0] / 255 < 0.85:
        return None
    x, y, right, bottom = box
    if min(x, y, w - right, h - bottom) == 0 or ImageStat.Stat(alpha.crop(box)).mean[0] > 246:
        return None
    subject.putalpha(alpha)
    stream = io.BytesIO()
    subject.crop(box).save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode(), (right - x) / (
        bottom - y
    )


def paper_image(entry, sources, images, width, height, image):
    """Keep original photo colors and use the observed outline as a paper mask."""
    from cut_paper import cluster_svg

    sid = entry["image"]
    if sources[sid]["presentation"] == "cutout":
        return cluster_svg([entry], images, width, height)
    points = entry.get("paper_outline", sources[sid].get("paper_outline"))
    if points is None and sources[sid].get("_product_sticker"):
        return cluster_svg([entry], {sid: sources[sid]["_product_sticker"][0]}, width, height)
    if points is None and sources[sid].get("_requires_sticker"):
        raise ValueError(f"{sid}: supply a cutout or measured paper_outline for this garment")
    if points is None:
        return f'<div class="scene-paper">{image(sid, entry["name"])}</div>'
    if (
        not isinstance(points, list)
        or len(points) < 3
        or any(
            not isinstance(point, list)
            or len(point) != 2
            or any(type(v) not in (float, int) or not 0 <= v <= 1 for v in point)
            for point in points
        )
    ):
        raise ValueError(f"{sid}: paper_outline needs normalized [x,y] pairs around the subject")
    with Image.open(io.BytesIO(base64.b64decode(images[sid].split(",", 1)[1]))) as original:
        paper = original.convert("RGBA")
    mask = Image.new("L", paper.size)
    xy = [(round(x * (paper.width - 1)), round(y * (paper.height - 1))) for x, y in points]
    ImageDraw.Draw(mask).polygon(xy, fill=255)
    from PIL import ImageChops

    paper.putalpha(ImageChops.darker(mask, paper.getchannel("A")))
    bounds = paper.getbbox()
    if not bounds or min(bounds[2] - bounds[0], bounds[3] - bounds[1]) < 2:
        raise ValueError(f"{sid}: empty paper outline")
    stream = io.BytesIO()
    paper.crop(bounds).save(stream, format="PNG")
    uri = "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()
    return cluster_svg([entry], {sid: uri}, width, height)


def scrapbook(page, role, index, count, sources, images, image, credit):

    cover = role == "overview"
    entries = page["looks"] if cover else page["items"]
    cards = []
    for entry in entries:
        art = paper_image(entry, sources, images, 430, 870 if cover else 400, image)
        relation = "" if cover or entry.get("match") == "same_item" else " · 搭配参考"
        caption = " ".join(filter(None, (entry.get("text"), entry.get("detail"))))
        cards.append(
            f"<figure>{art}<figcaption><b>{escape(entry['name'] + relation)}</b>"
            f"<p>{escape(caption)}</p></figcaption></figure>"
        )
    notes = [page.get("takeaway", "")]
    notes += [" ".join(filter(None, (n.get("heading"), n["text"]))) for n in page.get("notes", [])]
    memo = "".join(f"<p>{escape(n)}</p>" for n in notes if n)
    mode = "scrap-cover" if cover else "scrap-items"
    body = f'<div class="cutouts n{len(cards)}">{"".join(cards)}</div>'
    return paper_page(page, role, mode, body, memo, index, count, credit)


def paper_page(page, role, mode, body, memo, index, count, credit):
    title = page["title"]
    stamp = (
        f'<b class="stage-tab">{escape(page["time_label"])}</b>' if page.get("time_label") else ""
    )
    return (
        f'<article data-page data-page-id="{escape(page["id"])}" data-function="{role}" '
        f'class="scrap {role} {mode}"><div class="leaf" aria-hidden="true"></div>'
        f'<header>{stamp}<h1 class="headline tiles" aria-label="{escape(title)}" '
        f'style="--letters:{len(title)}">{scrapbook_title(title)}</h1><p>{escape(page["dek"])}</p></header>'
        f'{body}<aside class="memo">{memo}</aside><footer><span>{escape(credit)}</span>'
        f"<i>{index:02} / {count:02}</i></footer></article>"
    )


def render(page, role_name, index, count, sources, image, credit, images):
    role = page.get("function", page["type"])
    if role == "overview" or (
        role == "breakdown"
        and 2 <= len(page["items"]) <= 4
        and not page.get("focus_crop")
        and all(item.get("image") and not item.get("crop") for item in page["items"])
    ):
        return scrapbook(page, role, index, count, sources, images, image, credit)
    esc = escape

    def snapshot(sid, label="", crop=None):
        if not crop and (
            sources[sid]["presentation"] == "cutout"
            or sources[sid].get("_product_sticker")
            or sources[sid].get("paper_outline")
        ):
            # Match the sticker canvas to the visible subject so narrow figures can fill tall slots.
            x0, y0, x1, y1 = sources[sid]["_layout_geometry"]["box"]
            ratio = (x1 - x0) / (y1 - y0)
            if sources[sid].get("_product_sticker"):
                ratio = sources[sid]["_product_sticker"][1]
            width = round(min(920, 920 * ratio)) + 56
            height = round(min(920, 920 / ratio)) + 62
            art = paper_image(
                {"image": sid, "name": label or page["title"]},
                sources,
                images,
                width,
                height,
                image,
            )
            garment_class = (
                " garment"
                if sources[sid].get("_product_sticker")
                or sources[sid].get("asset_role") == "garment"
                else ""
            )
            return f'<figure class="snap sticker{garment_class}">{art}<figcaption>{esc(label)}</figcaption></figure>'
        if not crop and sources[sid].get("_requires_sticker"):
            raise ValueError(f"{sid}: supply a cutout or measured paper_outline for this garment")
        return (
            f'<figure class="snap">{image(sid, label, crop)}'
            f"<figcaption>{esc(label)}</figcaption></figure>"
        )

    def item(number, detail):
        sid = detail.get("image", page["hero"])
        crop = detail.get("crop")
        visual = image(sid, detail["name"], crop) if crop or detail.get("image") else ""
        if (
            detail.get("image")
            and not crop
            and (
                sources[sid].get("_product_sticker")
                or sources[sid].get("_requires_sticker")
                or detail.get("paper_outline")
            )
        ):
            visual = paper_image(detail, sources, images, 320, 320, image)
        relation = (
            "原图局部"
            if crop
            else ("搭配参考" if visual and detail.get("match") != "same_item" else "")
        )
        return (
            f'<section class="item"><b class="no">{number:02}</b>{visual}<div>'
            f"<h3>{esc(detail['name'])}</h3><p>{esc(detail['text'])}</p>"
            f"<small>{relation}</small></div></section>"
        )

    if page["type"] == "breakdown":
        hero = snapshot(page["hero"], crop=page.get("focus_crop"))
        hero_class = "hero focused" if page.get("focus_crop") else "hero"
        details = "".join(item(i, detail) for i, detail in enumerate(page["items"], 1))
        body = (
            f'<div class="layout count-{len(page["items"])}"><div class="{hero_class}">{hero}</div>'
            f'<div class="details">{details}</div></div>'
        )
    elif role == "annotation":
        sid = page["hero"]
        geo = sources[sid]["_layout_geometry"]
        x0, y0, x1, y1 = geo["box"]
        pins, legend = [], []
        for i, note in enumerate(page["annotations"], 1):
            x, y = note["target"]
            u = (x * geo["width"] - x0) / (x1 - x0)
            v = (y * geo["height"] - y0) / (y1 - y0)
            if not (0 <= u <= 1 and 0 <= v <= 1):
                raise ValueError("Annotation points outside the displayed photograph")
            pins.append(f'<b class="pin" style="left:{100 * u:.3f}%;top:{100 * v:.3f}%">{i}</b>')
            legend.append(
                f'<section><b class="no">{i:02}</b><h3>{esc(note["title"])}</h3>'
                f"<p>{esc(note['text'])}</p></section>"
            )
        body = (
            f'<div class="marked"><figure class="snap"><div class="pin-photo">'
            f"{image(sid, page['title'])}{''.join(pins)}</div></figure>"
            f'<div class="mark-legend">{"".join(legend)}</div></div>'
        )
    elif page["type"] == "comparison":
        sides = []
        for key in ("left", "right"):
            side = page[key]
            photo = snapshot(side["image"], side["label"])
            sides.append(f'<div class="side">{photo}<p>{esc(side.get("text", ""))}</p></div>')
        rows = []
        for row in page.get("criteria", []):
            cells = "".join(f"<span>{esc(row[key])}</span>" for key in ("left", "right"))
            rows.append(f'<div class="pair-row"><b>{esc(row["dimension"])}</b>{cells}</div>')
        body = '<div class="twoshots">' + "".join(sides) + "</div>"
        if rows:
            body += '<div class="pair-notes">' + "".join(rows) + "</div>"
    else:
        body = (
            f'<div class="closing">{snapshot(page["hero"])}'
            f"<blockquote><p>{esc(page['takeaway'])}</p></blockquote></div>"
        )

    memos = "".join(
        f"<section><b>{esc(note.get('heading', ''))}</b>　{esc(note['text'])}</section>"
        for note in page.get("notes", [])
    )
    if page.get("evidence_status") == "proposal":
        memos += "<section>调整建议 · 尚无调整后结果</section>"
    if page.get("takeaway") and page["type"] != "summary":
        memos += f"<section>{esc(page['takeaway'])}</section>"
    return paper_page(page, role, "scrap-items scrap-inner", body, memos, index, count, credit)
